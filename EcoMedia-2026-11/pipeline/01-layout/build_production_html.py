"""Build an offline EcoMedia viewer with up to six pages per imported lot."""
import base64
from collections import defaultdict
import json
from pathlib import Path
import shutil
import subprocess

root = Path(__file__).resolve().parent
pdf_root = root.parent / "corpus" / "pdfs"
renderer = shutil.which("pdftoppm") or "/opt/homebrew/bin/pdftoppm"
lots = defaultdict(list)
for path in sorted((root / "resultats").glob("??????.json")):
    if path.stem.isascii() and path.stem.isdecimal():
        lots[int(path.stem) // 520].append(path)

pages = []
for lot, paths in sorted(lots.items()):
    indexes = sorted({round(i * (len(paths) - 1) / 5) for i in range(6)})
    for index in indexes:
        page = json.loads(paths[index].read_text())
        pdf = pdf_root / page["title"] / page["filename"]
        number = str(page["page_pdf"])
        image = subprocess.check_output(
            [renderer, "-f", number, "-l", number, "-singlefile", "-cropbox", "-scale-to", "1100", "-jpeg", str(pdf)],
            timeout=30,
        )
        pages.append(dict(page, lot=lot, image=base64.b64encode(image).decode("ascii")))

template = (root / "modele-visionneuse.html").read_text()
payload = json.dumps(pages, ensure_ascii=False).replace("<", "\\u003c")
output = root / "Visionneuse EcoMedia.html"
temporary = output.with_suffix(".tmp")
temporary.write_text(template.replace("/* PILOT_DATA */ []", payload))
temporary.replace(output)
print(f"{len(pages)} pages affichées, {len(lots)} lots, {sum(map(len, lots.values()))} JSON locaux.")
