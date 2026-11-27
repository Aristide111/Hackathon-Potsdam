"""Rename the retrieved PDFs according to the Zotero file-naming scheme ("Author Year Short title.pdf")."""
import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path.home() / "Downloads/bibliographie-zotero/scripts"))
from nommage import nom_fichier  # noqa: E402

CORP_WORDS = {
    "museum", "bureau", "department", "library", "congress", "institute", "university",
    "press", "association", "committee", "council", "center", "centre", "foundation",
    "society", "service", "agency", "office", "united", "states", "california", "new",
    "metropolitan", "national", "whole", "earth", "point", "catalog", "catalogue",
}

MANUAL_META = {
    "wholeearthepilog00unse": {
        "canonical_authors": ["Brand, Stewart"],
        "canonical_year": 1974,
        "canonical_title": "Whole Earth Epilog",
    },
    "bookmakingeditin0000leem": {
        "canonical_authors": ["Lee, Marshall"],
        "canonical_year": 1979,
        "canonical_title": "Bookmaking: the illustrated guide to design, production, editing",
    },
}


def extract_surname(author: str) -> str:
    a = re.sub(r"\s*\([^)]*\)", "", (author or "").strip())
    a = re.sub(r",?\s*\d{4}-\d{0,4}\.?$", "", a).strip(" ,.")
    if not a:
        return ""
    tokens = a.split()
    low_tokens = {t.lower().strip(".,") for t in tokens}
    if len(tokens) >= 2 and (low_tokens & CORP_WORDS):
        return a
    # "Last, First"
    if "," in a:
        return a.split(",", 1)[0].strip()
    # Handle Jr./Sr./III suffixes
    while len(tokens) > 1 and tokens[-1].rstrip(".").lower() in {"jr", "sr", "ii", "iii", "iv", "ed", "eds"}:
        tokens.pop()
    # Handle particles like "de", "van", "von", "du", "la", "le"
    if len(tokens) >= 2 and tokens[-2].lower() in {"de", "van", "von", "du", "la", "le", "del", "della", "st", "saint"}:
        return f"{tokens[-2]} {tokens[-1]}"
    return tokens[-1]


def load_by_ia(bib_dir: Path):
    by_ia = dict(MANUAL_META)
    files = sorted(bib_dir.glob("*_numerisations.jsonl")) + sorted(bib_dir.glob("*_biblio_dedoublonne.jsonl"))
    for p in files:
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            ia = rec.get("ia") or {}
            ia_id = ia.get("ia_id") if isinstance(ia, dict) else None
            if ia_id:
                by_ia.setdefault(ia_id, rec)
            url = rec.get("url") or ""
            if "archive.org/details/" in url:
                uid = url.split("archive.org/details/")[1].split("/")[0].split("?")[0]
                by_ia.setdefault(uid, rec)
    return by_ia


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="Effectuer réellement les renommages (sinon simulation)")
    args = ap.parse_args()

    bib_dir = Path(__file__).resolve().parent
    num_dir = bib_dir / "Numerisations-recuperees"
    by_ia = load_by_ia(bib_dir)

    manifest = []
    for sub in ("PDF-publics", "PDF-prets", "PDF-a-verifier"):
        d = num_dir / sub
        if not d.exists():
            continue
        used_names = {p.name.lower() for p in d.glob("*.pdf")}
        for pdf in sorted(d.glob("*.pdf")):
            if pdf.name.endswith(".tmp.pdf"):
                continue
            ia_id = pdf.stem
            rec = by_ia.get(ia_id)
            if not rec:
                print(f"[INCONNU] {sub}/{pdf.name}")
                continue
            surnames = [extract_surname(a) for a in (rec.get("canonical_authors") or [])]
            surnames = [s for s in surnames if s]
            year = rec.get("canonical_year") or ""
            title = rec.get("canonical_title") or ia_id
            new_name = nom_fichier(surnames, year, title, ".pdf")
            # Disambiguate if collision
            if new_name.lower() in used_names and new_name != pdf.name:
                base = new_name[:-4]
                k = 2
                while f"{base} ({k}).pdf".lower() in used_names:
                    k += 1
                new_name = f"{base} ({k}).pdf"
            used_names.add(new_name.lower())
            target = d / new_name
            entry = {
                "folder": sub,
                "ia_id": ia_id,
                "old_name": pdf.name,
                "new_name": new_name,
                "canonical_authors": rec.get("canonical_authors"),
                "canonical_year": year,
                "canonical_title": title,
                "work_key": rec.get("work_key"),
            }
            manifest.append(entry)
            if args.apply and pdf != target:
                pdf.rename(target)
                print(f"[RENOMME] {sub}: {pdf.name} -> {new_name}")
            else:
                print(f"[PLAN]    {sub}: {pdf.name} -> {new_name}")

    if args.apply:
        mpath = num_dir / "renommage-livres-manifest.json"
        existing = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else []
        by_old = {e["ia_id"]: e for e in existing}
        for e in manifest:
            by_old[e["ia_id"]] = e
        mpath.write_text(json.dumps(list(by_old.values()), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Manifeste enregistré : {mpath} ({len(by_old)} livres)")
    else:
        print(f"Simulation terminée : {len(manifest)} livres prêts à renommer.")


if __name__ == "__main__":
    main()
