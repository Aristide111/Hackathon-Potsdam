"""Production resumable pipeline: extract & align all CoEvolution Quarterly book reviews & notices.

Outputs (published incrementally every 100 units and at completion):
- coevolution_biblio_extraits.jsonl
- coevolution_biblio_dedoublonne.jsonl
- coevolution_livres.bib
- coevolution_numerisations.jsonl
"""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

# Reuse tested helpers from prototype_biblio.py in the same folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
import prototype_biblio as pb


def publish(out_dir, ckpt_dir):
    results = []
    for p in sorted(ckpt_dir.glob("*.json")):
        try:
            results.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            continue
    results.sort(key=lambda r: (r["source"]["document_id"], r["source"]["page_pdf"], r["source"].get("unit_id") or ""))

    tmp = out_dir / "coevolution_biblio_extraits.jsonl.tmp"
    with tmp.open("w", encoding="utf-8") as fh:
        for r in results:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(out_dir / "coevolution_biblio_extraits.jsonl")

    books = [r for r in results if r["extracted"].get("work_type") in ("book", "pamphlet")]

    # Deduplicate by canonical work key (ol_key / norm(title)+first_surname)
    grouped = {}
    for r in books:
        al = r["alignment"]
        ex = r["extracted"]
        title = al.get("canonical_title") or ex.get("title") or ""
        authors = al.get("canonical_authors") or ex.get("authors") or ex.get("editors") or []
        surnames = sorted(pb.extract_surnames(authors))
        work_key = al.get("ol_key") or (pb.norm(title) + "|" + (surnames[0] if surnames else ""))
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
    tmp_d = out_dir / "coevolution_biblio_dedoublonne.jsonl.tmp"
    with tmp_d.open("w", encoding="utf-8") as fh:
        for row in dedup:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    tmp_d.replace(out_dir / "coevolution_biblio_dedoublonne.jsonl")

    # Export deduplicated BibTeX
    bib_lines = []
    for i, w in enumerate(dedup, 1):
        authors = w["canonical_authors"] or []
        toks = pb.norm(authors[0]).split() if authors else []
        first_sur = re.sub(r"[^a-z]", "", toks[-1] if toks else "anon") or "anon"
        yr = re.sub(r"[^0-9]", "", str(w["canonical_year"] or "")) or "nd"
        key = f"{first_sur}{yr}_{i:04d}"
        fields = []
        if authors:
            fields.append(("author", " and ".join(authors)))
        fields.append(("title", w["canonical_title"] or "Untitled"))
        if w["canonical_publisher"]:
            fields.append(("publisher", w["canonical_publisher"]))
        if w["canonical_place"]:
            fields.append(("address", w["canonical_place"]))
        if w["canonical_year"]:
            fields.append(("year", str(w["canonical_year"])))
        if w["isbn"]:
            fields.append(("isbn", w["isbn"]))
        if w["lccn"]:
            fields.append(("lccn", w["lccn"]))
        if w["url"]:
            fields.append(("url", w["url"]))
        cites = "; ".join(f"{c['document_id']} p.{c['page_pdf']}" for c in w["cited_in"][:5])
        fields.append(("note", f"Recensé dans {cites} | alignement={w['alignment_status']} | num={w['digitization_status']}"))
        entry = [f"@book{{{key},"] + [f"  {k} = {{{pb.bib_escape(v)}}}," for k, v in fields] + ["}"]
        bib_lines.append("\n".join(entry))
    tmp_b = out_dir / "coevolution_livres.bib.tmp"
    tmp_b.write_text("\n\n".join(bib_lines) + "\n", encoding="utf-8")
    tmp_b.replace(out_dir / "coevolution_livres.bib")

    # Export digitizations manifest
    digs = [w for w in dedup if w["digitization_status"] in ("open_download", "ia_borrow", "hathi_search_only")]
    tmp_n = out_dir / "coevolution_numerisations.jsonl.tmp"
    with tmp_n.open("w", encoding="utf-8") as fh:
        for w in digs:
            fh.write(json.dumps(w, ensure_ascii=False) + "\n")
    tmp_n.replace(out_dir / "coevolution_numerisations.jsonl")

    stats = {
        "total_units": len(results),
        "books_units": len(books),
        "unique_books": len(dedup),
        "alignment": dict(Counter(w["alignment_status"] for w in dedup)),
        "digitization": dict(Counter(w["digitization_status"] for w in dedup)),
    }
    (out_dir / "coevolution_biblio_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    print("Publication :", json.dumps(stats, ensure_ascii=False), flush=True)


def main():
    base = Path("/path/to/ecomedia")
    som = base / "EcoMedia - sommaires et plongements"
    out_dir = base / "EcoMedia - bibliographie recensee"
    ckpt_dir = out_dir / "checkpoints_cq"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    # Index illustrations by (document_id, page_pdf)
    ill_by_page = defaultdict(list)
    with (som / "illustrations-pages.jsonl").open() as fh:
        for line in fh:
            r = json.loads(line)
            ill_by_page[(r["document_id"], r["page_pdf"])].append(r["illustration_id"])

    # Gather all compte_rendu + notice units from CoEvolution Quarterly
    candidates = []
    for f in sorted((som / "numeros").glob("*CoevolutionQuarterly*/unites.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            u = json.loads(line)
            if u.get("genre") not in ("compte_rendu", "notice"):
                continue
            if not u.get("lines"):
                continue
            uid = u.get("unit_id") or hashlib.sha256(line.encode()).hexdigest()[:16]
            u["_ckpt_key"] = hashlib.sha256(uid.encode()).hexdigest()[:24]
            if (ckpt_dir / f"{u['_ckpt_key']}.json").exists():
                continue
            candidates.append(u)

    print(f"Unités CoEvolution (compte_rendu + notice) à traiter : {len(candidates)}", flush=True)
    if not candidates:
        publish(out_dir, ckpt_dir)
        return

    secret = subprocess.check_output(
        ["security", "find-generic-password", "-s", "recherche-shs", "-a", "ilaas", "-w"],
        text=True,
    ).strip()

    # Load full OCR text for needed pages
    page_ocr = {}
    needed_pages = {(u["document_id"], u["page_pdf"]) for u in candidates}
    for p in (base / "EcoMedia - OCR production/pages-ocr").glob("??????.json"):
        row = json.loads(p.read_text())
        pg = row["page"]
        key = (pg["document_id"], pg["page_pdf"])
        if key in needed_pages:
            page_ocr[key] = "\n".join(b.get("text_normalized") or "" for b in row["blocks"] if b.get("text_normalized"))[:6000]
            if len(page_ocr) == len(needed_pages):
                break
    print(f"Pages OCR chargées : {len(page_ocr)}/{len(needed_pages)}", flush=True)

    def process_one(u):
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
        bib = pb.call_qwen(secret, payload)
        if bib.get("work_type") in ("book", "pamphlet"):
            al = pb.align_book(bib, review_year, lang="en")
        else:
            al = {"alignment_status": "non_book", "authority": None, "digitization_status": "none"}
        rec = {
            "source": {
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
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = [pool.submit(process_one, u) for u in candidates]
        for fut in as_completed(futs):
            try:
                fut.result()
                done += 1
            except Exception as err:
                errors += 1
                print(f"ERREUR ({errors}): {err}", file=sys.stderr, flush=True)
            if done % 100 == 0 and done > 0:
                print(f"Avancement : {done}/{len(candidates)} (erreurs={errors})", flush=True)
                publish(out_dir, ckpt_dir)

    publish(out_dir, ckpt_dir)
    print(f"Terminé : {done} traitées, {errors} erreurs.", flush=True)


if __name__ == "__main__":
    main()
