"""Production resumable pipeline on Albert API (gemma-4-31b-it): extract & align book reviews & notices for any EcoMedia periodical."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prototype_biblio as pb

ALBERT_URL = "https://albert.api.etalab.gouv.fr/v1/chat/completions"
ALBERT_MODEL = "gemma-4-31b-it"

REVUE_CFG = {
    "Wechselwirkung": {
        "slug": "wechselwirkung",
        "label": "Wechselwirkung",
        "lang": "de",
        "match": lambda stem: ("wechselwirkung" in stem.lower()) or bool(re.fullmatch(r"\d{4}_\d+", stem)),
    },
    "WholeEarthCatalog": {
        "slug": "whole_earth_catalog",
        "label": "Whole Earth Catalog",
        "lang": "en",
        "match": lambda stem: "wholeearthcatalog" in stem.lower(),
    },
    "WholeEarthReview": {
        "slug": "whole_earth_review",
        "label": "Whole Earth Review",
        "lang": "en",
        "match": lambda stem: "wholeearthreview" in stem.lower(),
    },
    "LaGueuleOuverte": {
        "slug": "la_gueule_ouverte",
        "label": "La Gueule ouverte",
        "lang": "fr",
        "match": lambda stem: "lagueuleouverte" in stem.lower() or "gueule" in stem.lower(),
    },
}


class RateLimiter:
    def __init__(self, rpm=45):
        self.interval = 60.0 / rpm
        self.lock = threading.Lock()
        self.next_slot = 0.0

    def acquire(self):
        with self.lock:
            now = time.monotonic()
            wait = max(0.0, self.next_slot - now)
            self.next_slot = max(now, self.next_slot) + self.interval
        if wait > 0:
            time.sleep(wait)


def call_albert(secret: str, limiter: RateLimiter, revue_label: str, payload: dict) -> dict:
    prompt = pb.EXTRACT_PROMPT.replace("CoEvolution Quarterly", revue_label)
    body = {
        "model": ALBERT_MODEL,
        "temperature": 0,
        "max_tokens": 1200,
        "messages": [
            {"role": "user", "content": prompt + "\n\n" + json.dumps(payload, ensure_ascii=False)}
        ],
    }
    data_bytes = json.dumps(body).encode()
    headers = {"Authorization": "Bearer " + secret, "Content-Type": "application/json"}
    for attempt in range(5):
        limiter.acquire()
        req = Request(ALBERT_URL, data=data_bytes, headers=headers)
        try:
            with urlopen(req, timeout=90) as resp:
                data = json.load(resp)
            raw = (data["choices"][0]["message"].get("content") or "").strip()
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
            # Extract first JSON object if surrounded by extra prose
            m = re.search(r"\{.*\}", cleaned, flags=re.S)
            if m:
                cleaned = m.group(0)
            ans = json.loads(cleaned)
            if isinstance(ans, dict):
                return ans
        except HTTPError as e:
            if e.code == 429:
                time.sleep(8 * (attempt + 1))
                continue
            if attempt == 4:
                raise
            time.sleep(3 * (attempt + 1))
        except Exception:
            if attempt == 4:
                raise
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("Echec Albert apres 5 tentatives")


def publish(out_dir: Path, ckpt_dir: Path, slug: str):
    results = []
    for p in sorted(ckpt_dir.glob("*.json")):
        try:
            results.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            continue
    results.sort(key=lambda r: (r["source"]["document_id"], r["source"]["page_pdf"], r["source"].get("unit_id") or ""))

    tmp = out_dir / f"{slug}_biblio_extraits.jsonl.tmp"
    with tmp.open("w", encoding="utf-8") as fh:
        for r in results:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(out_dir / f"{slug}_biblio_extraits.jsonl")

    books = [r for r in results if r["extracted"].get("work_type") in ("book", "pamphlet")]

    grouped = {}
    for r in books:
        al = r["alignment"]
        ex = r["extracted"]
        title = al.get("canonical_title") or ex.get("title") or ""
        authors = al.get("canonical_authors") or ex.get("authors") or ex.get("editors") or []
        surnames = sorted(pb.extract_surnames(authors))
        work_key = al.get("ol_key") or al.get("authority_id") or (pb.norm(title) + "|" + (surnames[0] if surnames else ""))
        if not work_key.strip("|"):
            continue
        if work_key not in grouped:
            grouped[work_key] = {
                "work_key": work_key,
                "canonical_title": title,
                "canonical_authors": authors,
                "canonical_year": al.get("canonical_year") or ex.get("year"),
                "canonical_publisher": al.get("canonical_publisher") or ex.get("publisher"),
                "canonical_place": al.get("canonical_place") or ex.get("place"),
                "isbn": al.get("isbn") or ex.get("isbn"),
                "lccn": al.get("lccn"),
                "oclc": al.get("oclc"),
                "authority": al.get("authority"),
                "alignment_status": al.get("alignment_status"),
                "digitization_status": al.get("digitization_status"),
                "ia": al.get("ia"),
                "hathitrust": al.get("hathitrust"),
                "url": (al.get("ia") or {}).get("url") or (al.get("hathitrust") or {}).get("url") or al.get("url"),
                "cited_in": [],
            }
        grouped[work_key]["cited_in"].append(r["source"])

    dedup = sorted(grouped.values(), key=lambda x: (-len(x["cited_in"]), pb.norm(x["canonical_title"])))
    tmp_d = out_dir / f"{slug}_biblio_dedoublonne.jsonl.tmp"
    with tmp_d.open("w", encoding="utf-8") as fh:
        for row in dedup:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    tmp_d.replace(out_dir / f"{slug}_biblio_dedoublonne.jsonl")

    bib_lines = []
    for i, w in enumerate(dedup, 1):
        authors = w["canonical_authors"] or []
        toks = pb.norm(authors[0]).split() if authors else []
        first_sur = re.sub(r"[^a-z]", "", toks[-1] if toks else "anon") or "anon"
        yr = re.sub(r"[^0-9]", "", str(w["canonical_year"] or "")) or "nd"
        key = f"{first_sur}{yr}_{i:04d}"
        fields = []
        if authors:
            fields.append(("author", " and ".join(str(a) for a in authors)))
        fields.append(("title", w["canonical_title"] or "Untitled"))
        if w["canonical_publisher"]:
            fields.append(("publisher", str(w["canonical_publisher"])))
        if w["canonical_place"]:
            fields.append(("address", str(w["canonical_place"])))
        if w["canonical_year"]:
            fields.append(("year", str(w["canonical_year"])))
        if w["isbn"]:
            fields.append(("isbn", str(w["isbn"])))
        if w["lccn"]:
            fields.append(("lccn", str(w["lccn"])))
        if w["url"]:
            fields.append(("url", str(w["url"])))
        cites = "; ".join(f"{c['document_id']} p.{c['page_pdf']}" for c in w["cited_in"][:5])
        fields.append(("note", f"Recensé dans {cites} | alignement={w['alignment_status']} | num={w['digitization_status']}"))
        entry = [f"@book{{{key},"] + [f"  {k} = {{{pb.bib_escape(v)}}}," for k, v in fields] + ["}"]
        bib_lines.append("\n".join(entry))
    tmp_b = out_dir / f"{slug}_livres.bib.tmp"
    tmp_b.write_text("\n\n".join(bib_lines) + "\n", encoding="utf-8")
    tmp_b.replace(out_dir / f"{slug}_livres.bib")

    digs = [w for w in dedup if w["digitization_status"] in ("open_download", "ia_borrow", "hathi_search_only")]
    tmp_n = out_dir / f"{slug}_numerisations.jsonl.tmp"
    with tmp_n.open("w", encoding="utf-8") as fh:
        for w in digs:
            fh.write(json.dumps(w, ensure_ascii=False) + "\n")
    tmp_n.replace(out_dir / f"{slug}_numerisations.jsonl")

    stats = {
        "revue": slug,
        "model": ALBERT_MODEL,
        "total_units": len(results),
        "books_units": len(books),
        "unique_books": len(dedup),
        "alignment": dict(Counter(w["alignment_status"] for w in dedup)),
        "digitization": dict(Counter(w["digitization_status"] for w in dedup)),
    }
    (out_dir / f"{slug}_biblio_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    print(f"Publication [{slug}] :", json.dumps(stats, ensure_ascii=False), flush=True)


def run_revue(revue_name: str, workers: int, rpm: int, provider: str = "albert", reverse: bool = False):
    cfg = REVUE_CFG[revue_name]
    slug = cfg["slug"]
    lang = cfg["lang"]
    label = cfg["label"]
    matcher = cfg["match"]

    base = Path("/path/to/ecomedia")
    som = base / "EcoMedia - sommaires et plongements"
    out_dir = base / "EcoMedia - bibliographie recensee"
    ckpt_dir = out_dir / f"checkpoints_{slug}"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    ill_by_page = defaultdict(list)
    with (som / "illustrations-pages.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            ill_by_page[(r["document_id"], r["page_pdf"])].append(r["illustration_id"])

    candidates = []
    for d in sorted((som / "numeros").iterdir()):
        if not d.is_dir() or not matcher(d.name):
            continue
        f = d / "unites.jsonl"
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            u = json.loads(line)
            if u.get("genre") not in ("compte_rendu", "notice"):
                continue
            if not u.get("lines"):
                continue
            uid = u.get("unit_id") or hashlib.sha256(line.encode()).hexdigest()[:16]
            u["_ckpt_key"] = hashlib.sha256(f"{d.name}|{uid}".encode()).hexdigest()[:24]
            if (ckpt_dir / f"{u['_ckpt_key']}.json").exists():
                continue
            candidates.append(u)

    if reverse:
        candidates.reverse()
    model_label = pb.MODEL if provider == "ilaas" else ALBERT_MODEL
    print(f"=== [{label}] Unités (compte_rendu + notice) à traiter sur {provider.upper()} ({model_label}) : {len(candidates)} ===", flush=True)
    if not candidates:
        publish(out_dir, ckpt_dir, slug)
        return

    secret = subprocess.check_output(
        ["security", "find-generic-password", "-s", "recherche-shs", "-a", provider, "-w"],
        text=True,
    ).strip()

    page_ocr = {}
    needed_pages = {(u["document_id"], u["page_pdf"]) for u in candidates}
    for p in (base / "EcoMedia - OCR production/pages-ocr").glob("??????.json"):
        row = json.loads(p.read_text(encoding="utf-8"))
        pg = row["page"]
        key = (pg["document_id"], pg["page_pdf"])
        if key in needed_pages:
            page_ocr[key] = "\n".join(b.get("text_normalized") or "" for b in row["blocks"] if b.get("text_normalized"))[:6000]
            if len(page_ocr) == len(needed_pages):
                break
    print(f"[{label}] Pages OCR chargées : {len(page_ocr)}/{len(needed_pages)}", flush=True)

    limiter = RateLimiter(rpm=rpm) if provider == "albert" else None

    def process_one(u):
        target = ckpt_dir / f"{u['_ckpt_key']}.json"
        if target.exists():
            return None
        doc_id = u["document_id"]
        m_yr = re.search(r"(19\d\d)", doc_id)
        review_year = int(m_yr.group(1)) if m_yr else None
        payload = {
            "unit_title": u.get("title"),
            "reviewer_authors": u.get("authors"),
            "reviewed_work_authors_hint": u.get("reviewed_work_authors"),
            "unit_ocr_lines": [l["text"] for l in u.get("lines", [])[:35]],
            "page_ocr_context": page_ocr.get((doc_id, u["page_pdf"]), "")[:3500],
        }
        if provider == "ilaas":
            bib = pb.call_qwen(secret, payload)
        else:
            bib = call_albert(secret, limiter, label, payload)
        if bib.get("work_type") in ("book", "pamphlet"):
            al = pb.align_book(bib, review_year, lang=lang)
        else:
            al = {"alignment_status": "non_book", "authority": None, "digitization_status": "none"}
        rec = {
            "source": {
                "revue": label,
                "document_id": doc_id,
                "version_pdf": u.get("version_pdf"),
                "page_pdf": u.get("page_pdf"),
                "unit_id": u.get("unit_id"),
                "genre": u.get("genre"),
                "review_year": review_year,
                "reviewer": u.get("authors") or [],
                "page_illustrations": ill_by_page.get((doc_id, u["page_pdf"]), []),
            },
            "extracted": bib,
            "alignment": al,
        }
        target = ckpt_dir / f"{u['_ckpt_key']}.json"
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(target)
        return rec

    done = 0
    errors = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(process_one, u) for u in candidates]
        for fut in as_completed(futs):
            try:
                fut.result()
                done += 1
            except Exception as err:
                errors += 1
                print(f"ERREUR [{label}] ({errors}): {err}", file=sys.stderr, flush=True)
            if done % 100 == 0 and done > 0:
                print(f"Avancement [{label}] : {done}/{len(candidates)} (erreurs={errors})", flush=True)
                publish(out_dir, ckpt_dir, slug)

    publish(out_dir, ckpt_dir, slug)
    print(f"=== Terminé [{label}] : {done} traitées, {errors} erreurs ===", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--revues", nargs="+", choices=list(REVUE_CFG.keys()), required=True)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--rpm", type=int, default=45)
    ap.add_argument("--provider", choices=["albert", "ilaas"], default="albert")
    ap.add_argument("--reverse", action="store_true")
    args = ap.parse_args()
    for rev in args.revues:
        run_revue(rev, args.workers, args.rpm, provider=args.provider, reverse=args.reverse)


if __name__ == "__main__":
    main()
