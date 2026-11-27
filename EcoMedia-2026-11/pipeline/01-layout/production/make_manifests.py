"""Split the corpus into SHA-256-verified batch manifests (one per Slurm job) for layout detection."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unicodedata

root = Path(sys.argv[1])
output = Path(__file__).parent / "manifests"
output.mkdir(exist_ok=True)
pilot = {r["version_pdf"] for r in json.loads((output.parent.parent / "manifest.json").read_text())}

def inventory(pdf):
    with pdf.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    info = subprocess.check_output(["pdfinfo", str(pdf)], text=True)
    count = int(next(line.split()[1] for line in info.splitlines() if line.startswith("Pages:")))
    return dict(document_id=unicodedata.normalize("NFC", f"ecomedia:{pdf.parent.name}:{pdf.stem}"),
                version_pdf=digest, total_pages=count, title=pdf.parent.name, filename=pdf.name,
                transfer_path=pdf.relative_to(root).as_posix(), size_bytes=pdf.stat().st_size)

with ThreadPoolExecutor(max_workers=6) as pool:
    documents = list(pool.map(inventory, sorted(root.glob("*/*.pdf"))))
assert len(documents) == 490
assert sum(d["total_pages"] for d in documents) == 28937
documents.sort(key=lambda d: (d["version_pdf"] not in pilot, d["transfer_path"]))
pages = [dict(doc, page_pdf=page) for doc in documents for page in range(1, doc["total_pages"]+1)]
for position, row in enumerate(pages):
    row["position"] = position
for start in range(0, len(pages), 520):
    (output / f"{start//520:03}.json").write_text(json.dumps(pages[start:start+520], ensure_ascii=False))
