"""Build the pilot manifest and stage the corresponding original PDFs."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unicodedata

source = Path(sys.argv[1])
staging = Path(__file__).parent
inputs = staging / "pdfs"
inputs.mkdir(exist_ok=True)
manifest = []
for title in sorted(source.iterdir()):
    documents = sorted(title.glob("*.pdf"))
    if not documents:
        continue
    for sample_index in range(6):
        pdf = documents[round(sample_index * (len(documents) - 1) / 5)]
        with pdf.open("rb") as stream:
            version = hashlib.file_digest(stream, "sha256").hexdigest()
        information = subprocess.check_output(["pdfinfo", str(pdf)], text=True)
        count = int(next(line.split()[1] for line in information.splitlines() if line.startswith("Pages:")))
        if count < 4:
            raise ValueError(f"{pdf}: fewer than four pages")
        middle = max(2, min(count - 2, count // 2 + sample_index - 2))
        document_id = unicodedata.normalize("NFC", f"ecomedia:{title.name}:{pdf.stem}")
        shutil.copyfile(pdf, inputs / f"{version}.pdf")
        for page in [1, middle, middle + 1, count]:
            manifest.append(dict(document_id=document_id, version_pdf=version, page_pdf=page, total_pages=count,
                                 title=title.name, filename=pdf.name))
assert len(manifest) == 120
(staging / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
