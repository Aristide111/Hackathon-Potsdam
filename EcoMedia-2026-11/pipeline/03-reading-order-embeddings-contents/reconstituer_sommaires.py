"""Rebuild one unified table of contents per issue (printed contents + editorial units of the body) for the whole EcoMedia corpus."""
import json
from pathlib import Path
import re
from statistics import median

REVUE_MAP = {
    "CoevolutionQuarterly": "CoEvolution Quarterly",
    "Wechselwirkung": "Wechselwirkung",
    "WholeEarthCatalog": "Whole Earth Catalog",
    "WholeEarthReview": "Whole Earth Review",
    "LaGueuleOuverte": "La Gueule ouverte",
}


def detect_revue(stem: str) -> str:
    low = stem.lower()
    if "coevolutionquarterly" in low:
        return "CoEvolution Quarterly"
    if "wholeearthcatalog" in low:
        return "Whole Earth Catalog"
    if "wholeearthreview" in low:
        return "Whole Earth Review"
    if "lagueuleouverte" in low or "gueule" in low:
        return "La Gueule ouverte"
    if "wechselwirkung" in low or (stem[:4].isdigit() and stem.count("_") == 1):
        return "Wechselwirkung"
    return "Autre"


def load_jsonl(path: Path):
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def main():
    som = Path(__file__).resolve().parent
    num_dir = som / "numeros"
    out_global = som / "sommaires-reconstitues-corpus.jsonl"
    out_summary = som / "sommaires-reconstitues-bilan.json"

    stats = {}
    total_issues = 0
    total_entries = 0

    with out_global.open("w", encoding="utf-8") as gf:
        for d in sorted(num_dir.iterdir()):
            if not d.is_dir():
                continue
            ufile = d / "unites.jsonl"
            sfile = d / "sommaire-candidats.jsonl"
            mfile = d / "manifeste.json"
            if not ufile.exists() and not sfile.exists():
                continue

            revue = detect_revue(d.name)
            st = stats.setdefault(revue, {"issues_with_body": 0, "issues_complete": 0, "issues_toc_only": 0, "entries": 0})
            manifest = json.loads(mfile.read_text(encoding="utf-8")) if mfile.exists() else {}
            body_state = manifest.get("state", "none")

            folios = {}
            folio_to_pdf = {}
            offsets = []
            for frow in load_jsonl(d / "folios-candidats.jsonl"):
                pg = frow.get("page_pdf")
                fl = frow.get("folio")
                if pg is not None and fl is not None:
                    fl_s = str(fl).strip()
                    folios[pg] = fl_s
                    m_fl = re.match(r"(\d+)", fl_s)
                    if m_fl:
                        f_int = int(m_fl.group(1))
                        folio_to_pdf.setdefault(f_int, pg)
                        if 0 <= pg - f_int <= 20:
                            offsets.append(pg - f_int)
            med_offset = int(round(median(offsets))) if offsets else None

            toc_rows = load_jsonl(sfile)
            cand_freq = {}
            for r in toc_rows:
                for c in (r.get("page_candidates") or []):
                    if c.get("page_pdf"):
                        cand_freq[int(c["page_pdf"])] = cand_freq.get(int(c["page_pdf"]), 0) + 1
            noisy_pages = {pg for pg, cnt in cand_freq.items() if len(toc_rows) >= 6 and cnt > max(4, len(toc_rows) * 0.30)}

            resolved_toc = []
            for r in toc_rows:
                fl_s = str(r.get("folio") or "").strip()
                resolved = None
                m_fl = re.match(r"(\d+)", fl_s)
                if m_fl:
                    f_int = int(m_fl.group(1))
                    resolved = folio_to_pdf.get(f_int)
                    if resolved is None and med_offset is not None and f_int + med_offset >= 1:
                        resolved = f_int + med_offset
                clean_cands = [int(c["page_pdf"]) for c in (r.get("page_candidates") or []) if c.get("page_pdf") and int(c["page_pdf"]) not in noisy_pages]
                resolved_toc.append({
                    "section": (r.get("section") or "").strip() or None,
                    "folio": fl_s or None,
                    "page_pdf": resolved if resolved is not None else (clean_cands[0] if clean_cands else None),
                    "titles": r.get("titles") or [],
                    "authors_printed": r.get("authors_printed") or [],
                })
            units = load_jsonl(ufile)

            entries = []
            if units:
                st["issues_with_body"] += 1
                if body_state == "complete":
                    st["issues_complete"] += 1
                for u in units:
                    page_pdf = u.get("page_pdf")
                    title = (u.get("title") or "").strip()
                    genre = u.get("genre") or "autre"
                    # Keep substantive editorial entries (skip empty continuations without title/authors if pure filler)
                    if not title and not u.get("authors") and genre in ("publicite", "autre"):
                        continue
                    entry = {
                        "revue": revue,
                        "numero": d.name,
                        "document_id": u.get("document_id"),
                        "version_pdf": u.get("version_pdf"),
                        "page_pdf": page_pdf,
                        "folio_candidat": folios.get(page_pdf),
                        "source": "corps" if not toc_rows else "corps+sommaire",
                        "unit_id": u.get("unit_id"),
                        "genre": genre,
                        "title": title or None,
                        "authors": u.get("authors") or [],
                        "reviewed_work_authors": u.get("reviewed_work_authors") or [],
                        "continuation": bool(u.get("continuation")),
                    }
                    entries.append(entry)
            elif toc_rows:
                st["issues_toc_only"] += 1
                for r in toc_rows:
                    for t in (r.get("titles") or [None]):
                        entry = {
                            "revue": revue,
                            "numero": d.name,
                            "document_id": manifest.get("document_id"),
                            "version_pdf": manifest.get("version_pdf"),
                            "page_pdf": (r.get("page_candidates") or [{}])[0].get("page_pdf"),
                            "folio_candidat": r.get("folio"),
                            "source": "sommaire_seul",
                            "section": r.get("section"),
                            "title": t,
                            "authors": r.get("authors_printed") or [],
                        }
                        entries.append(entry)

            if entries:
                total_issues += 1
                total_entries += len(entries)
                st["entries"] += len(entries)
                (d / "sommaire-reconstitue.json").write_text(
                    json.dumps({
                        "revue": revue,
                        "numero": d.name,
                        "body_state": body_state,
                        "has_printed_toc": bool(toc_rows),
                        "printed_toc_rows": len(toc_rows),
                        "printed_toc_resolved": resolved_toc,
                        "entries_count": len(entries),
                        "entries": entries,
                    }, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                for e in entries:
                    gf.write(json.dumps(e, ensure_ascii=False) + "\n")

    bilan = {
        "total_issues": total_issues,
        "total_entries": total_entries,
        "by_revue": stats,
    }
    out_summary.write_text(json.dumps(bilan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
