"""Export editorial units (unites.jsonl) of selected EcoMedia magazines for BGE-M3 embedding on CC-IN2P3."""
import argparse
import hashlib
import json
from pathlib import Path
import unicodedata

REVUE_LANG = {
    "CoevolutionQuarterly": "en",
    "Wechselwirkung": "de",
    "WholeEarthCatalog": "en",
    "WholeEarthReview": "en",
    "LaGueuleOuverte": "fr",
}


def detect_revue(stem: str) -> str:
    low = stem.lower()
    if "coevolutionquarterly" in low:
        return "CoevolutionQuarterly"
    if "wholeearthcatalog" in low:
        return "WholeEarthCatalog"
    if "wholeearthreview" in low:
        return "WholeEarthReview"
    if "lagueuleouverte" in low or "gueule" in low:
        return "LaGueuleOuverte"
    if "wechselwirkung" in low or (stem[:4].isdigit() and stem.count("_") == 1):
        return "Wechselwirkung"
    return "Other"


def split_text(text: str, limit: int = 1400):
    start = 0
    while start < len(text):
        end = min(len(text), start + limit)
        if end < len(text):
            boundary = text.rfind(" ", start + limit // 2, end)
            if boundary > start:
                end = boundary
        chunk = text[start:end]
        if chunk.strip():
            yield start, end, chunk
        start = end


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--revues", nargs="+", required=True,
                    help="Revues à exporter (ex: Wechselwirkung LaGueuleOuverte WholeEarthCatalog WholeEarthReview)")
    ap.add_argument("--lot", required=True, help="Nom du lot de sortie (ex: unites_lot1)")
    ap.add_argument("--max-per-shard", type=int, default=60000, help="Nombre max de passages par tranche")
    ap.add_argument("--only-complete", action="store_true", help="N'exporter que les numéros avec manifeste.json state==complete")
    ap.add_argument("--exclude-from", nargs="*", default=[], help="Fichiers *_full.jsonl déjà exportés dont les document_id sont exclus")
    args = ap.parse_args()

    wanted = set(args.revues)
    som = Path(__file__).resolve().parent
    out_dir = som / f"plongements-{args.lot}"
    shards_dir = out_dir / "shards"
    shards_dir.mkdir(parents=True, exist_ok=True)

    excluded_docs = set()
    for ef in args.exclude_from:
        ep = Path(ef)
        if ep.exists():
            with ep.open(encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        excluded_docs.add(json.loads(line).get("document_id"))
    if excluded_docs:
        print(f"Exclusion de {len(excluded_docs)} document_id déjà exportés", flush=True)

    full_path = out_dir / f"{args.lot}_full.jsonl"
    by_revue = {}
    issues = 0
    raw_units = 0
    exported_chunks = 0
    seen_ids = set()
    slim_records = []

    with full_path.open("w", encoding="utf-8") as full_f:
        for d in sorted((som / "numeros").iterdir()):
            if not d.is_dir():
                continue
            revue = detect_revue(d.name)
            if revue not in wanted:
                continue
            if args.only_complete:
                mf = d / "manifeste.json"
                if not mf.exists() or json.loads(mf.read_text(encoding="utf-8")).get("state") != "complete":
                    continue
            ufile = d / "unites.jsonl"
            if not ufile.exists() or ufile.stat().st_size == 0:
                continue
            first_line = next((l for l in ufile.read_text(encoding="utf-8").splitlines() if l.strip()), None)
            if not first_line:
                continue
            if json.loads(first_line).get("document_id") in excluded_docs:
                continue
            issues += 1
            lang = REVUE_LANG.get(revue, "und")
            by_revue.setdefault(revue, {"issues": 0, "units": 0, "chunks": 0})
            by_revue[revue]["issues"] += 1

            for line_idx, line in enumerate(ufile.read_text(encoding="utf-8").splitlines()):
                if not line.strip():
                    continue
                u = json.loads(line)
                lines_txt = [l.get("text", "").strip() for l in (u.get("lines") or []) if l.get("text", "").strip()]
                header_parts = []
                if u.get("title"):
                    header_parts.append(str(u["title"]).strip())
                if u.get("authors"):
                    header_parts.append("by " + ", ".join(str(a) for a in u["authors"]))
                if u.get("reviewed_work_authors"):
                    header_parts.append("reviewed: " + ", ".join(str(a) for a in u["reviewed_work_authors"]))
                body = " ".join(lines_txt)
                full_text = unicodedata.normalize("NFC", " | ".join(header_parts) + ("\n" + body if body else "")).strip()
                if not full_text:
                    continue
                raw_units += 1
                by_revue[revue]["units"] += 1
                base_uid = u.get("unit_id") or f"{d.name}:p{u.get('page_pdf', 0)}:u{line_idx:04d}"
                # Disambiguate if a duplicate unit_id occurs within the same issue/corpus
                uid = base_uid
                if f"{uid}:c00" in seen_ids:
                    h = hashlib.sha256(f"{d.name}|{u.get('page_pdf')}|{line_idx}|{full_text}".encode()).hexdigest()[:8]
                    uid = f"{base_uid}_{h}"
                for idx, (_, _, chunk) in enumerate(split_text(full_text)):
                    chunk_id = f"{uid}:c{idx:02d}"
                    seen_ids.add(chunk_id)
                    rec = {
                        "id": chunk_id,
                        "unit_id": uid,
                        "chunk_index": idx,
                        "revue": revue,
                        "language": lang,
                        "document_id": u.get("document_id"),
                        "version_pdf": u.get("version_pdf"),
                        "page_pdf": u.get("page_pdf"),
                        "genre": u.get("genre"),
                        "title": u.get("title"),
                        "authors": u.get("authors") or [],
                        "reviewed_work_authors": u.get("reviewed_work_authors") or [],
                        "texte": chunk,
                    }
                    full_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    slim_records.append({"id": chunk_id, "texte": chunk})
                    exported_chunks += 1
                    by_revue[revue]["chunks"] += 1

    n_shards = max(1, (len(slim_records) + args.max_per_shard - 1) // args.max_per_shard)
    per_shard = (len(slim_records) + n_shards - 1) // n_shards
    shard_files = []
    for i in range(n_shards):
        part = slim_records[i * per_shard : (i + 1) * per_shard]
        if not part:
            continue
        sp = shards_dir / f"{args.lot}_shard_{i:02d}.jsonl"
        with sp.open("w", encoding="utf-8") as sf:
            for r in part:
                sf.write(json.dumps(r, ensure_ascii=False) + "\n")
        shard_files.append({"file": sp.name, "count": len(part)})

    manifest = {
        "lot": args.lot,
        "revues": sorted(wanted),
        "issues": issues,
        "raw_units": raw_units,
        "exported_chunks": exported_chunks,
        "by_revue": by_revue,
        "shards": shard_files,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
