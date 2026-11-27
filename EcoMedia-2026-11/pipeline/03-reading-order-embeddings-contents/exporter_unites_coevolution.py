"""Export CoEvolution Quarterly editorial units (articles, reviews, notices...) for BGE-M3 embedding."""
import hashlib
import json
from pathlib import Path
import unicodedata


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
    som = Path("/path/to/ecomedia/EcoMedia - sommaires et plongements")
    out_dir = som / "plongements-unites-coevolution"
    out_dir.mkdir(parents=True, exist_ok=True)

    full_path = out_dir / "coevolution_unites_full.jsonl"
    slim_path = out_dir / "coevolution_unites_bge.jsonl"

    issues = 0
    raw_units = 0
    exported_chunks = 0
    with full_path.open("w", encoding="utf-8") as full_f, slim_path.open("w", encoding="utf-8") as slim_f_ctx:
        for f in sorted((som / "numeros").glob("*CoevolutionQuarterly*/unites.jsonl")):
            issues += 1
            for line in f.read_text(encoding="utf-8").splitlines():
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
                unit_id = u.get("unit_id") or hashlib.sha256(full_text.encode()).hexdigest()[:16]
                for idx, (start, end, chunk) in enumerate(split_text(full_text)):
                    chunk_id = f"{unit_id}:c{idx:02d}"
                    rec = {
                        "id": chunk_id,
                        "unit_id": unit_id,
                        "chunk_index": idx,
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
                    slim_f_ctx.write(json.dumps({"id": chunk_id, "texte": chunk}, ensure_ascii=False) + "\n")
                    exported_chunks += 1

    manifest = {
        "issues": issues,
        "raw_units": raw_units,
        "exported_chunks": exported_chunks,
        "file": slim_path.name,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
