"""End-to-end prototype: extraction of bibliographic records (Qwen / ILaaS)
+ alignment with Open Library / Internet Archive / HathiTrust / Library of Congress
+ BibTeX export and manifest of downloadable digitizations.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import re
import subprocess
import time
import unicodedata
import xml.etree.ElementTree as ET
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

MODEL = "qwen-3.8-27b"
UA = "EcoMedia-BiblioPrototype/0.1 (research; mailto:contact@example.org)"

EXTRACT_PROMPT = """Tu reçois une unité éditoriale classée comme compte rendu dans CoEvolution Quarterly, ainsi que son extrait OCR et le texte OCR de la page.
Extrais la fiche bibliographique de l'OBJET RECENSÉ principal (pas de la revue CoEvolution Quarterly ni du recenseur).
Détermine work_type parmi : book, periodical, pamphlet, film, record, tool, organization, other.
Ne devine aucune donnée absente de l'OCR (laisse null). Recopie les noms, titres, éditeur, lieu, année, pages, ISBN et prix tels qu'imprimés.
Réponds uniquement en JSON strict :
{"work_type":"book","title":null,"subtitle":null,"authors":[],"editors":[],"publisher":null,"place":null,"year":null,"pages":null,"isbn":null,"price":null,"raw_citation":null}."""


def norm(text):
    if not text:
        return ""
    if not isinstance(text, str):
        text = " ".join(str(v) for v in text.values() if v) if isinstance(text, dict) else str(text)
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def token_overlap(a, b):
    ta = {w for w in norm(a).split() if len(w) >= 3}
    tb = {w for w in norm(b).split() if len(w) >= 3}
    if not ta or not tb:
        return 0.0
    if len(ta) == 1:
        return len(ta & tb) / len(ta | tb)
    return len(ta & tb) / len(ta)


HONORIFICS_RE = re.compile(
    r"\b(?:m\.?d\.?|ph\.?d\.?|jr\.?|sr\.?|dr\.?|prof\.?|mme\.?|mr\.?|mrs\.?|ms\.?|sir|rev\.?|ed\.?|eds\.?)\b",
    re.I,
)


def clean_author(name):
    if not name:
        return ""
    s = re.sub(r"\([^)]*\)", " ", str(name))
    s = HONORIFICS_RE.sub(" ", s)
    s = re.sub(r"[,.]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_surnames(authors):
    surnames = set()
    for a in authors or []:
        # Handle "Katherine and Peter Montague" or "A & B"
        for part in re.split(r"\s+(?:and|et|und|&)\s+", clean_author(a), flags=re.I):
            toks = [t for t in norm(part).split() if len(t) >= 2]
            if toks:
                surnames.add(toks[-1])
        # Also keep parenthetical surname e.g. "(Jean Pasqualini)"
        for m in re.findall(r"\(([^)]+)\)", str(a)):
            toks = [t for t in norm(clean_author(m)).split() if len(t) >= 2]
            if toks:
                surnames.add(toks[-1])
    return surnames


def surname_match(extracted_authors, candidate_authors):
    ext = extract_surnames(extracted_authors)
    cand = extract_surnames(candidate_authors)
    if not ext or not cand:
        return 0.0
    return 1.0 if (ext & cand) else 0.0


def http_json(url, timeout=20, headers=None):
    hdrs = {"User-Agent": UA}
    if headers:
        hdrs.update(headers)
    req = Request(url, headers=hdrs)
    with urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def call_qwen(secret, payload):
    body = {
        "model": MODEL,
        "temperature": 0,
        "max_tokens": 1200,
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [
            {"role": "user", "content": EXTRACT_PROMPT + "\n\n" + json.dumps(payload, ensure_ascii=False)}
        ],
    }
    req = Request(
        "https://llm.ilaas.fr/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + secret, "Content-Type": "application/json"},
    )
    for attempt in range(3):
        try:
            with urlopen(req, timeout=90) as resp:
                data = json.load(resp)
            raw = data["choices"][0]["message"]["content"].strip()
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
            ans = json.loads(cleaned)
            if isinstance(ans, dict):
                return ans
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("Réponse Qwen invalide")


def check_ia_status(ia_ids):
    """Check up to 2 Internet Archive identifiers for public download vs lending."""
    best = None
    for ia_id in (ia_ids or [])[:2]:
        try:
            meta = http_json(f"https://archive.org/metadata/{quote(ia_id)}/metadata", timeout=12)
            md = meta.get("result") or meta.get("metadata") or {}
            restricted = str(md.get("access-restricted-item", "")).lower() == "true"
            collections = md.get("collection") or []
            if isinstance(collections, str):
                collections = [collections]
            in_lending = any("inlibrary" in c or "printdisabled" in c or "lending" in c for c in collections)
            status = "ia_borrow" if (restricted or in_lending) else "open_download"
            info = {
                "ia_id": ia_id,
                "url": f"https://archive.org/details/{ia_id}",
                "status": status,
                "pdf_url": f"https://archive.org/download/{ia_id}/{ia_id}.pdf" if status == "open_download" else None,
            }
            if status == "open_download":
                return info
            best = best or info
        except Exception:
            continue
    return best


def check_hathitrust(oclc=None, isbn=None, lccn=None):
    for kind, vals in (("oclc", oclc), ("isbn", isbn), ("lccn", lccn)):
        for v in (vals or [])[:2]:
            clean = re.sub(r"[^0-9Xx]", "", str(v))
            if not clean:
                continue
            try:
                data = http_json(f"https://catalog.hathitrust.org/api/volumes/brief/{kind}/{clean}.json", timeout=12)
                items = data.get("items") or []
                if not items:
                    continue
                full = [it for it in items if "full view" in (it.get("usRightsString") or "").lower()]
                chosen = full[0] if full else items[0]
                return {
                    "hathi_id": chosen.get("htid"),
                    "url": chosen.get("itemURL"),
                    "rights": chosen.get("usRightsString"),
                    "status": "open_download" if full else "hathi_search_only",
                }
            except Exception:
                continue
    return None


def http_text(url, timeout=20):
    req = Request(url, headers={"User-Agent": UA})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def search_sru_dc(base_url, query, extra_params=None, authority="sru"):
    params = {"version": "1.2", "operation": "searchRetrieve", "maximumRecords": "5", "query": query}
    if extra_params:
        params.update(extra_params)
    xml_text = http_text(base_url + "?" + urlencode(params), timeout=18)
    root = ET.fromstring(xml_text)
    ns = {"dc": "http://purl.org/dc/elements/1.1/"}
    records = []
    for rec in root.findall(".//{*}recordData"):
        titles = [el.text.strip() for el in rec.findall(".//dc:title", ns) if el.text and el.text.strip()]
        creators = [el.text.strip() for el in rec.findall(".//dc:creator", ns) if el.text and el.text.strip()]
        publishers = [el.text.strip() for el in rec.findall(".//dc:publisher", ns) if el.text and el.text.strip()]
        dates = [el.text.strip() for el in rec.findall(".//dc:date", ns) if el.text and el.text.strip()]
        ids = [el.text.strip() for el in rec.findall(".//dc:identifier", ns) if el.text and el.text.strip()]
        if titles:
            records.append({
                "authority": authority,
                "title": titles[0],
                "authors": creators,
                "publisher": publishers[0] if publishers else None,
                "date": dates[0] if dates else None,
                "identifiers": ids,
            })
    return records


def align_book(bib, review_year, lang="en"):
    title = bib.get("title") or ""
    authors = bib.get("authors") or bib.get("editors") or []
    if not title.strip():
        return {"alignment_status": "ocr_only", "authority": None, "digitization_status": "none"}

    cleaned_first_author = clean_author(authors[0]) if authors else ""
    best_cand = None
    best_score = 0.0

    # 1. Open Library: try title+cleaned_author first, then fallback to title-only
    queries = []
    if cleaned_first_author:
        queries.append({"title": title, "author": cleaned_first_author, "limit": 6})
    queries.append({"title": title, "limit": 8})

    for qparams in queries:
        try:
            ol = http_json("https://openlibrary.org/search.json?" + urlencode(qparams), timeout=20)
            for doc in ol.get("docs") or []:
                fpy = doc.get("first_publish_year")
                if isinstance(fpy, int) and review_year and fpy > review_year + 1:
                    continue
                t_sim = token_overlap(title, doc.get("title") or "")
                a_sim = surname_match(authors, doc.get("author_name") or [])
                pub_sim = token_overlap(bib.get("publisher") or "", " ".join((doc.get("publisher") or [])[:5]))
                score = (0.55 * t_sim + 0.35 * a_sim + 0.10 * pub_sim) if authors else (0.85 * t_sim + 0.15 * pub_sim)
                if score > best_score:
                    best_score = score
                    best_cand = doc
        except Exception:
            pass
        if best_cand and best_score >= 0.72:
            break

    if best_cand and best_score >= 0.48:
        status = "aligned_high" if best_score >= 0.72 else "aligned_ambiguous"
        ia_info = check_ia_status(best_cand.get("ia") or [])
        ht_info = check_hathitrust(
            oclc=best_cand.get("oclc"),
            isbn=best_cand.get("isbn"),
            lccn=best_cand.get("lccn"),
        )
        dig_status = "none"
        if (ia_info and ia_info["status"] == "open_download") or (ht_info and ht_info["status"] == "open_download"):
            dig_status = "open_download"
        elif ia_info and ia_info["status"] == "ia_borrow":
            dig_status = "ia_borrow"
        elif ht_info and ht_info["status"] == "hathi_search_only":
            dig_status = "hathi_search_only"

        pub_years = [y for y in (best_cand.get("publish_year") or []) if isinstance(y, int) and (not review_year or y <= review_year + 1)]
        chosen_year = best_cand.get("first_publish_year") or (min(pub_years) if pub_years else bib.get("year"))
        return {
            "alignment_status": status,
            "score": round(best_score, 3),
            "authority": "openlibrary",
            "ol_key": best_cand.get("key"),
            "canonical_title": best_cand.get("title"),
            "canonical_authors": (best_cand.get("author_name") or [])[:5],
            "canonical_year": chosen_year,
            "canonical_publisher": (best_cand.get("publisher") or [None])[0],
            "canonical_place": (best_cand.get("publish_place") or [None])[0],
            "isbn": (best_cand.get("isbn") or [None])[0],
            "lccn": (best_cand.get("lccn") or [None])[0],
            "oclc": (best_cand.get("oclc") or [None])[0],
            "ia": ia_info,
            "hathitrust": ht_info,
            "digitization_status": dig_status,
        }

    # 2. Fallback national authorities (LoC, BnF SRU, DNB SRU)
    surnames = sorted(extract_surnames(authors))
    first_sur = surnames[0] if surnames else ""
    try:
        q = f"{title} {first_sur}".strip()
        loc = http_json("https://www.loc.gov/books/?" + urlencode({"q": q, "fo": "json", "c": 4}), timeout=18)
        for item in loc.get("results") or []:
            t_sim = token_overlap(title, item.get("title") or "")
            a_sim = surname_match(authors, item.get("contributor") or [])
            score = (0.6 * t_sim + 0.4 * a_sim) if authors else t_sim
            if score >= 0.55:
                return {
                    "alignment_status": "aligned_high" if score >= 0.72 else "aligned_ambiguous",
                    "score": round(score, 3),
                    "authority": "loc",
                    "canonical_title": item.get("title"),
                    "canonical_authors": (item.get("contributor") or [])[:5],
                    "canonical_year": item.get("date"),
                    "url": item.get("url"),
                    "digitization_status": "none",
                }
    except Exception:
        pass

    # 3. BnF SRU (FR / fallback) & DNB SRU (DE / fallback)
    clean_q_title = re.sub(r'["()]', " ", title).strip()
    sru_targets = [
        ("https://catalogue.bnf.fr/api/SRU", f'bib.title all "{clean_q_title}"' + (f' and bib.author all "{first_sur}"' if first_sur else ""), {"recordSchema": "dublincore"}, "bnf"),
        ("https://services.dnb.de/sru/dnb", f'tit="{clean_q_title}"' + (f' and per="{first_sur}"' if first_sur else ""), {"recordSchema": "oai_dc", "version": "1.1"}, "dnb"),
    ]
    if lang == "de":
        sru_targets.reverse()
    for url_base, sru_q, extra, auth in sru_targets:
        try:
            recs = search_sru_dc(url_base, sru_q, extra_params=extra, authority=auth)
            for rec in recs:
                t_sim = token_overlap(title, rec["title"])
                a_sim = surname_match(authors, rec["authors"])
                score = (0.6 * t_sim + 0.4 * a_sim) if authors else t_sim
                if score >= 0.55:
                    gallica = next((i for i in rec["identifiers"] if "gallica.bnf.fr" in i), None)
                    return {
                        "alignment_status": "aligned_high" if score >= 0.72 else "aligned_ambiguous",
                        "score": round(score, 3),
                        "authority": auth,
                        "canonical_title": rec["title"],
                        "canonical_authors": rec["authors"][:5],
                        "canonical_year": rec["date"],
                        "canonical_publisher": rec["publisher"],
                        "url": gallica or (rec["identifiers"][0] if rec["identifiers"] else None),
                        "digitization_status": "open_download" if gallica else "none",
                    }
        except Exception:
            pass

    return {"alignment_status": "ocr_only", "score": round(best_score, 3), "authority": None, "digitization_status": "none"}


def bib_escape(s):
    if s is None:
        return ""
    return str(s).replace("{", "\\{").replace("}", "\\}").replace("&", "\\&").replace("%", "\\%")


def to_bibtex(rec, idx):
    bib = rec["extracted"]
    al = rec["alignment"]
    authors = al.get("canonical_authors") or bib.get("authors") or bib.get("editors") or []
    title = al.get("canonical_title") or bib.get("title") or "Untitled"
    year = al.get("canonical_year") or bib.get("year") or ""
    publisher = al.get("canonical_publisher") or bib.get("publisher") or ""
    place = al.get("canonical_place") or bib.get("place") or ""
    first_surname = re.sub(r"[^a-z]", "", (norm(authors[0]).split()[-1] if authors else "anon")) or "anon"
    key = f"{first_surname}{re.sub(r'[^0-9]', '', str(year)) or 'nd'}_{idx:02d}"
    entry_type = "book" if bib.get("work_type") == "book" else "misc"
    fields = []
    if authors:
        fields.append(("author", " and ".join(authors)))
    fields.append(("title", title))
    if publisher:
        fields.append(("publisher", publisher))
    if place:
        fields.append(("address", place))
    if year:
        fields.append(("year", str(year)))
    if al.get("isbn") or bib.get("isbn"):
        fields.append(("isbn", al.get("isbn") or bib.get("isbn")))
    if al.get("lccn"):
        fields.append(("lccn", al["lccn"]))
    url = (al.get("ia") or {}).get("url") or (al.get("hathitrust") or {}).get("url") or al.get("url")
    if url:
        fields.append(("url", url))
    fields.append(("note", f"Recensé dans {rec['source']['document_id']} p.{rec['source']['page_pdf']} | alignement={al.get('alignment_status')} | num={al.get('digitization_status')}"))
    lines = [f"@{entry_type}{{{key},"]
    for k, v in fields:
        lines.append(f"  {k} = {{{bib_escape(v)}}},")
    lines.append("}")
    return "\n".join(lines)


def write_outputs(out, results):
    results.sort(key=lambda r: (r["source"]["document_id"], r["source"]["page_pdf"]))

    with (out / "pilote50_extraits.jsonl").open("w", encoding="utf-8") as fh:
        for r in results:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    books = [r for r in results if r["extracted"].get("work_type") in ("book", "pamphlet")]
    bib_entries = [to_bibtex(r, i) for i, r in enumerate(books, 1)]
    (out / "pilote50.bib").write_text("\n\n".join(bib_entries) + "\n", encoding="utf-8")

    digs = [r for r in books if r["alignment"].get("digitization_status") in ("open_download", "ia_borrow", "hathi_search_only")]
    with (out / "pilote50_numerisations.jsonl").open("w", encoding="utf-8") as fh:
        for r in digs:
            fh.write(json.dumps({
                "title": r["alignment"].get("canonical_title") or r["extracted"].get("title"),
                "authors": r["alignment"].get("canonical_authors") or r["extracted"].get("authors"),
                "year": r["alignment"].get("canonical_year") or r["extracted"].get("year"),
                "digitization_status": r["alignment"].get("digitization_status"),
                "authority": r["alignment"].get("authority"),
                "ia": r["alignment"].get("ia"),
                "hathitrust": r["alignment"].get("hathitrust"),
                "source": r["source"],
            }, ensure_ascii=False) + "\n")

    print("\n=== BILAN PILOTE 50 COMPTES RENDUS ===")
    print("Total traités :", len(results))
    print("Types d'objets :", dict(Counter(r["extracted"].get("work_type") for r in results)))
    print("Alignement (livres/brochures) :", dict(Counter(r["alignment"].get("alignment_status") for r in books)))
    print("Autorités retenues :", dict(Counter(r["alignment"].get("authority") for r in books)))
    print("Numérisations (livres/brochures) :", dict(Counter(r["alignment"].get("digitization_status") for r in books)))
    print("Pages avec illustration/couverture liée :", sum(1 for r in books if r["source"]["page_illustrations"]), "/", len(books))
    for r in [x for x in books if x["alignment"].get("digitization_status") == "open_download"][:5]:
        print(" OPEN:", r["alignment"].get("canonical_title"), "|", (r["alignment"].get("ia") or {}).get("url") or (r["alignment"].get("hathitrust") or {}).get("url") or r["alignment"].get("url"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--realign-only", action="store_true")
    args = ap.parse_args()

    base = Path("/path/to/ecomedia")
    som = base / "EcoMedia - sommaires et plongements"
    out = base / "EcoMedia - bibliographie recensee"
    out.mkdir(exist_ok=True)

    if args.realign_only:
        results = [json.loads(l) for l in (out / "pilote50_extraits.jsonl").read_text().splitlines() if l.strip()]
        def realign_one(r):
            if r["extracted"].get("work_type") in ("book", "pamphlet"):
                r["alignment"] = align_book(r["extracted"], r["source"].get("review_year"))
            return r
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(realign_one, results))
        write_outputs(out, results)
        return

    # Index illustrations by (document_id, page_pdf)
    ill_by_page = defaultdict(list)
    with (som / "illustrations-pages.jsonl").open() as fh:
        for line in fh:
            r = json.loads(line)
            ill_by_page[(r["document_id"], r["page_pdf"])].append(r["illustration_id"])

    # Collect diverse compte_rendu across CoEvolution Quarterly issues
    candidates = []
    seen_titles = set()
    for f in sorted((som / "numeros").glob("*CoevolutionQuarterly*/unites.jsonl")):
        per_issue = 0
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            u = json.loads(line)
            if u.get("genre") != "compte_rendu":
                continue
            t = (u.get("title") or "").strip()
            if not t or len(t) < 4 or norm(t) in seen_titles:
                continue
            if not u.get("reviewed_work_authors") or not u.get("lines"):
                continue
            seen_titles.add(norm(t))
            candidates.append(u)
            per_issue += 1
            if per_issue >= 2:
                break
        if len(candidates) >= args.limit:
            break
    candidates = candidates[: args.limit]
    print(f"Échantillon sélectionné : {len(candidates)} comptes rendus", flush=True)

    secret = subprocess.check_output(
        ["security", "find-generic-password", "-s", "recherche-shs", "-a", "ilaas", "-w"],
        text=True,
    ).strip()

    # Load full OCR text for the selected pages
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
        bib = call_qwen(secret, payload)
        if bib.get("work_type") in ("book", "pamphlet"):
            al = align_book(bib, review_year)
        else:
            al = {"alignment_status": "non_book", "authority": None, "digitization_status": "none"}
        return {
            "source": {
                "document_id": doc_id,
                "version_pdf": u.get("version_pdf"),
                "page_pdf": u.get("page_pdf"),
                "unit_id": u.get("unit_id"),
                "review_year": review_year,
                "reviewer": u.get("authors") or [],
                "page_illustrations": ill_by_page.get((doc_id, u["page_pdf"]), []),
            },
            "extracted": bib,
            "alignment": al,
        }

    results = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(process_one, u) for u in candidates]
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                results.append(fut.result())
            except Exception as err:
                print(f"ERREUR #{i}: {err}", flush=True)
            if i % 10 == 0:
                print(f"Avancement : {i}/{len(candidates)}", flush=True)

    write_outputs(out, results)


if __name__ == "__main__":
    main()
