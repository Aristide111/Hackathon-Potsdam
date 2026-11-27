"""Export versioned OCR block units and slim BGE-M3 shards for selected magazines."""
import argparse
import hashlib
import json
from pathlib import Path
import unicodedata

ALLOWED_LABELS = {"title", "plain text", "figure_caption", "table_caption", "table_footnote"}


def split_text(text, limit=1400):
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
    ap.add_argument("checkpoints", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--revues", nargs="+", required=True)
    ap.add_argument("--shards", type=int, default=6)
    ap.add_argument("--prefix", default="lot1")
    args = ap.parse_args()

    revues = set(args.revues)
    args.output.mkdir(parents=True, exist_ok=True)
    shards_dir = args.output / "shards"
    shards_dir.mkdir(exist_ok=True)

    full_path = args.output / f"{args.prefix}_unites.jsonl"
    shard_paths = [shards_dir / f"{args.prefix}_shard_{i:02d}.jsonl" for i in range(args.shards)]
    shard_counts = [0] * args.shards
    per_revue = {}
    pages_seen = 0
    total_units = 0

    with full_path.open("w", encoding="utf-8") as full_out:
        shard_files = [p.open("w", encoding="utf-8") for p in shard_paths]
        try:
            for path in sorted(args.checkpoints.glob("??????.json")):
                if not (path.stem.isascii() and path.stem.isdecimal()):
                    continue
                row = json.loads(path.read_text())
                page = row["page"]
                title = page["title"]
                if title not in revues:
                    continue
                pages_seen += 1
                anchor = {k: page[k] for k in ("document_id", "version_pdf", "page_pdf")}
                for block in row["blocks"]:
                    if block["status"] != "ok" or block["label"] not in ALLOWED_LABELS:
                        continue
                    text = unicodedata.normalize("NFC", block.get("text_normalized") or "")
                    if not text.strip():
                        continue
                    zone_id = block["zone_id"]
                    for start, end, chunk in split_text(text):
                        spans = [s for s in block["source_spans"] if s["start"] < end and start < s["end"]]
                        sources = [dict(
                            zone_id=zone_id,
                            ocr_id=block["ocr_id"],
                            start=start,
                            end=end,
                            line_ids=[s["line_id"] for s in spans],
                        )]
                        identity = json.dumps(["block", anchor, sources, chunk], sort_keys=True, ensure_ascii=False)
                        key = hashlib.sha256(identity.encode()).hexdigest()
                        rec = dict(id=key, texte=chunk, level="block", language=block["language"], **anchor, sources=sources)
                        full_out.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        idx = total_units % args.shards
                        shard_files[idx].write(json.dumps({"id": key, "texte": chunk}, ensure_ascii=False) + "\n")
                        shard_counts[idx] += 1
                        total_units += 1
                        per_revue[title] = per_revue.get(title, 0) + 1
        finally:
            for sf in shard_files:
                sf.close()

    manifest = dict(
        prefix=args.prefix,
        revues=sorted(revues),
        pages=pages_seen,
        total_units=total_units,
        per_revue=per_revue,
        shards=[dict(file=p.name, count=c) for p, c in zip(shard_paths, shard_counts)],
    )
    (args.output / f"{args.prefix}_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
