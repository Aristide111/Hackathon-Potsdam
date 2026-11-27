"""Unify and deduplicate reviewed books across all 5 EcoMedia periodicals by canonical (short_title, first_surname) / work_key / ia_id, merging periodicals and deduplicating cited_in by (document_id, page_pdf)."""
from collections import Counter
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prototype_biblio as pb
import renommer_livres_zotero as rlz

REVUE_FILES = [
    ("CoEvolution Quarterly", "coevolution_biblio_dedoublonne.jsonl"),
    ("Wechselwirkung", "wechselwirkung_biblio_dedoublonne.jsonl"),
    ("La Gueule ouverte", "la_gueule_ouverte_biblio_dedoublonne.jsonl"),
    ("Whole Earth Review", "whole_earth_review_biblio_dedoublonne.jsonl"),
    ("Whole Earth Catalog", "whole_earth_catalog_biblio_dedoublonne.jsonl"),
]

ALIGN_RANK = {"aligned_high": 3, "aligned_ambiguous": 2, "ocr_only": 1}
DIG_RANK = {"open_download": 4, "ia_borrow": 3, "hathi_search_only": 2, "none": 1}


def clean_title_key(title: str) -> str:
    t = (title or "").strip()
    # Strip BnF-style trailing ". Author..." or ": subtitle"
    t = re.split(r"\s*:\s+|\.\s+[A-Z]", t, maxsplit=1)[0]
    t = pb.norm(t)
    # Strip leading English/French/German articles for dedup key
    t = re.sub(r"^(?:the|a|an|le|la|les|l|un|une|der|die|das|ein|eine)\s+", "", t)
    return t.strip()


def first_author_surname(authors) -> str:
    if not authors:
        return ""
    a0 = str(authors[0])
    # Strip BnF role suffixes like ". Auteur du texte" or "(1903-1972)"
    a0 = re.sub(r"\.\s*Auteur.*$", "", a0, flags=re.I)
    sur = rlz.extract_surname(a0)
    return pb.norm(sur)


def main():
    bib_dir = Path("/path/to/ecomedia/EcoMedia - bibliographie recensee")

    # Index local PDFs from CATALOGUE-LIVRES.json by work_key, ia_id, AND (clean_title_key, surname)
    cat_path = bib_dir / "Livres-PDF/CATALOGUE-LIVRES.json"
    local_by_wk = {}
    local_by_ia = {}
    local_by_ts = {}
    if cat_path.exists():
        for row in json.loads(cat_path.read_text(encoding="utf-8")):
            fn = row.get("file")
            if not fn:
                continue
            if row.get("work_key"):
                local_by_wk[row["work_key"]] = fn
            if row.get("ia_id"):
                local_by_ia[row["ia_id"]] = fn
            tk = clean_title_key(row.get("canonical_title") or "")
            sk = first_author_surname(row.get("canonical_authors") or [])
            if tk and sk:
                local_by_ts[(tk, sk)] = fn

    # Group all records across all 5 periodicals
    groups = {}
    key_by_ia = {}
    key_by_wk = {}
    raw_count = 0

    for rev_label, fname in REVUE_FILES:
        fpath = bib_dir / fname
        if not fpath.exists():
            continue
        for line in fpath.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            raw_count += 1
            w = json.loads(line)
            title = w.get("canonical_title") or ""
            authors = w.get("canonical_authors") or []
            wk = w.get("work_key") or ""
            ia = w.get("ia") if isinstance(w.get("ia"), dict) else {}
            ia_id = ia.get("ia_id")

            tk = clean_title_key(title)
            sk = first_author_surname(authors)

            # Determine canonical merge key
            mkey = None
            if ia_id and ia_id in key_by_ia:
                mkey = key_by_ia[ia_id]
            elif wk and wk.startswith("/works/") and wk in key_by_wk:
                mkey = key_by_wk[wk]
            elif tk and sk and (tk, sk) in groups:
                mkey = (tk, sk)
            elif tk and sk:
                mkey = (tk, sk)
            elif wk:
                mkey = ("wk", wk)
            else:
                mkey = ("t", tk or title)

            if ia_id:
                key_by_ia.setdefault(ia_id, mkey)
            if wk and wk.startswith("/works/"):
                key_by_wk.setdefault(wk, mkey)

            if mkey not in groups:
                groups[mkey] = {
                    "canonical_title": title,
                    "canonical_authors": authors,
                    "canonical_year": w.get("canonical_year"),
                    "canonical_publisher": w.get("canonical_publisher"),
                    "canonical_place": w.get("canonical_place"),
                    "isbn": w.get("isbn"),
                    "lccn": w.get("lccn"),
                    "oclc": w.get("oclc"),
                    "work_keys": [wk] if wk else [],
                    "authority": w.get("authority"),
                    "alignment_status": w.get("alignment_status") or "ocr_only",
                    "digitization_status": w.get("digitization_status") or "none",
                    "ia": ia or None,
                    "hathitrust": w.get("hathitrust"),
                    "url": w.get("url"),
                    "local_pdf": None,
                    "periodicals": [],
                    "cited_in": [],
                    "_cited_seen": set(),
                }
            g = groups[mkey]
            if rev_label not in g["periodicals"]:
                g["periodicals"].append(rev_label)
            if wk and wk not in g["work_keys"]:
                g["work_keys"].append(wk)

            # Upgrade metadata if incoming record has higher alignment quality (or cleaner title)
            in_al = w.get("alignment_status") or "ocr_only"
            cur_al = g["alignment_status"]
            if ALIGN_RANK.get(in_al, 0) > ALIGN_RANK.get(cur_al, 0):
                g["alignment_status"] = in_al
                g["authority"] = w.get("authority") or g["authority"]
                if title:
                    g["canonical_title"] = title
                if authors:
                    g["canonical_authors"] = authors
                if w.get("canonical_year"):
                    g["canonical_year"] = w.get("canonical_year")
                if w.get("canonical_publisher"):
                    g["canonical_publisher"] = w.get("canonical_publisher")
            else:
                # Fill missing fields
                if not g["canonical_year"] and w.get("canonical_year"):
                    g["canonical_year"] = w.get("canonical_year")
                if not g["canonical_publisher"] and w.get("canonical_publisher"):
                    g["canonical_publisher"] = w.get("canonical_publisher")
                if not g["isbn"] and w.get("isbn"):
                    g["isbn"] = w.get("isbn")

            # Upgrade digitization if better
            in_dig = w.get("digitization_status") or "none"
            if DIG_RANK.get(in_dig, 0) > DIG_RANK.get(g["digitization_status"], 0):
                g["digitization_status"] = in_dig
                if ia:
                    g["ia"] = ia
                if w.get("hathitrust"):
                    g["hathitrust"] = w.get("hathitrust")
                if w.get("url"):
                    g["url"] = w.get("url")
            elif not g["url"] and w.get("url"):
                g["url"] = w.get("url")

            # Match local PDF
            if not g["local_pdf"]:
                g["local_pdf"] = (
                    local_by_wk.get(wk)
                    or (local_by_ia.get(ia_id) if ia_id else None)
                    or (local_by_ts.get((tk, sk)) if (tk and sk) else None)
                )

            # Merge cited_in, deduplicating by (document_id, page_pdf)
            for c in w.get("cited_in") or []:
                ck = (c.get("document_id"), c.get("page_pdf"))
                if ck in g["_cited_seen"]:
                    continue
                g["_cited_seen"].add(ck)
                c_copy = dict(c)
                c_copy.setdefault("revue", rev_label)
                g["cited_in"].append(c_copy)

    # Finalize list sorted by citation count desc
    unified = []
    for g in groups.values():
        g.pop("_cited_seen", None)
        g["cited_in"].sort(key=lambda c: (c.get("document_id") or "", c.get("page_pdf") or 0))
        unified.append(g)
    unified.sort(key=lambda x: (-len(x["cited_in"]), -len(x["periodicals"]), pb.norm(x["canonical_title"])))

    out_jsonl = bib_dir / "ecomedia_biblio_unifiee.jsonl"
    with out_jsonl.open("w", encoding="utf-8") as fh:
        for row in unified:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    # Export unified BibTeX
    bib_lines = []
    for i, w in enumerate(unified, 1):
        authors = w["canonical_authors"] or []
        sur = re.sub(r"[^a-z]", "", first_author_surname(authors) or "anon") or "anon"
        yr = re.sub(r"[^0-9]", "", str(w["canonical_year"] or "")) or "nd"
        key = f"{sur}{yr}_{i:05d}"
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
        if w["url"]:
            fields.append(("url", str(w["url"])))
        cites = "; ".join(f"{(c.get('document_id') or '').rsplit(':', 1)[-1]} p.{c.get('page_pdf')}" for c in w["cited_in"][:6])
        fields.append(("note", f"Reviewed in {', '.join(w['periodicals'])} ({cites})"))
        bib_lines.append("\n".join([f"@book{{{key},"] + [f"  {k} = {{{pb.bib_escape(v)}}}," for k, v in fields] + ["}"]))
    (bib_dir / "ecomedia_livres_unifies.bib").write_text("\n\n".join(bib_lines) + "\n", encoding="utf-8")

    stats = {
        "raw_per_periodical_books": raw_count,
        "unified_unique_books": len(unified),
        "duplicates_merged": raw_count - len(unified),
        "multi_periodical_books": sum(1 for w in unified if len(w["periodicals"]) >= 2),
        "local_pdfs_linked": sum(1 for w in unified if w["local_pdf"]),
        "alignment": dict(Counter(w["alignment_status"] for w in unified)),
        "digitization": dict(Counter(w["digitization_status"] for w in unified)),
    }
    (bib_dir / "ecomedia_biblio_unifiee_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
