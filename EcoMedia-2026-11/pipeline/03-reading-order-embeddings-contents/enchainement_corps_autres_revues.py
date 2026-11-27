"""Queue body-level editorial segmentation (--workers 6) on the 4 other magazines after their TOC pass."""
import json
from pathlib import Path
import subprocess
import sys
import time

ORDER = [
    "Wechselwirkung",
    "WholeEarth_Catalog",
    "LaGueuleOuverte",
    "Wholeearth_Review",
]

root = Path(__file__).resolve().parent
project = root.parent
journals = root / "journaux"
journals.mkdir(exist_ok=True)

while (root / ".chaine-autres-revues-active").is_dir():
    print("Chaîne sommaires 4 revues encore active; la passe corps démarre dès sa fin.", flush=True)
    time.sleep(60)

for revue in ORDER:
    subprocess.run([sys.executable, str(root / "file_numeros.py")], check=True)
    rows = [
        r for r in map(json.loads, (root / "file-numeros.jsonl").open())
        if r["title"] == revue and r["ocr_complete"] and r["state"] != "corps_termine"
    ]
    rows.sort(key=lambda r: (not bool(r["toc_pages"]), r["filename"]))
    print(f"=== Passe corps {revue} : {len(rows)} numéros ===", flush=True)
    failures = []
    for r in rows:
        pdf = r["filename"]
        out = root / "numeros" / Path(pdf).stem
        if (out / ".actif").is_dir():
            continue
        # Only run full body pass on issues that already have a validated summary manifest
        ms = out / "manifeste-sommaire.json"
        if not ms.exists() or json.loads(ms.read_text()).get("state") != "complete":
            continue
        toc_pages = json.loads(ms.read_text()).get("toc_page_pdf") or r["toc_pages"]
        args = ["--toc", *map(str, toc_pages)] if toc_pages else ["--reperer-sommaire"]
        print(f"Corps {revue} · {pdf}", flush=True)
        with (journals / (Path(pdf).stem + ".log")).open("a") as log:
            code = subprocess.run(
                [sys.executable, "-u", str(root / "traiter_numero.py"),
                 str(project), pdf, "--workers", "16", *args],
                stdout=log, stderr=subprocess.STDOUT,
            ).returncode
        man = out / "manifeste.json"
        if code or not man.exists() or json.loads(man.read_text()).get("state") != "complete":
            failures.append(pdf)
            print(f"Corps {revue} · {pdf} · à reprendre; la chaîne continue", flush=True)
    print(f"Fin passe corps {revue} : {len(failures)} à reprendre", flush=True)

subprocess.run([sys.executable, str(root / "file_numeros.py")], check=True)
