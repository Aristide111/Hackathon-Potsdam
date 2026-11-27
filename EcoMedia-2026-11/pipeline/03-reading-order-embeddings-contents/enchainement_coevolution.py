"""Process remaining CoEvolution Quarterly issues with resumable OCR/contents checkpoints."""
from collections import defaultdict
import json
from pathlib import Path
import subprocess
import sys
import time

root=Path(__file__).resolve().parent
project=root.parent
while (root/".lot-b-actif").is_dir():
    print("Lot B en cours; la suite démarre dès sa fin.",flush=True)
    time.sleep(20)
subprocess.run([sys.executable,str(root/"file_numeros.py")],check=True)
rows=[r for r in map(json.loads,(root/"file-numeros.jsonl").open())
      if r["title"]=="Coevolution_Quarterly" and r["ocr_complete"] and r["state"]!="corps_termine"]
rows.sort(key=lambda r:(not bool(r["toc_pages"]),r["filename"]))
journals=root/"journaux"
journals.mkdir(exist_ok=True)
failures=[]
for r in rows:
    pdf=r["filename"]
    out=root/"numeros"/Path(pdf).stem
    if (out/".actif").is_dir():
        print(pdf,"déjà actif",flush=True)
        continue
    args=["--toc",*map(str,r["toc_pages"])] if r["toc_pages"] else ["--reperer-sommaire"]
    print(pdf,"· pages de sommaire connues" if r["toc_pages"] else "· repérage automatique",flush=True)
    with (journals/(Path(pdf).stem+".log")).open("a") as log:
        code=subprocess.run([sys.executable,"-u",str(root/"traiter_numero.py"),str(project),pdf,
                              "--workers","8",*args],stdout=log,stderr=subprocess.STDOUT).returncode
    manifest=out/"manifeste.json"
    if code or not manifest.exists() or json.loads(manifest.read_text())["state"]!="complete":
        failures.append(pdf)
        print(pdf,"· reste à reprendre; la chaîne continue",flush=True)
subprocess.run([sys.executable,str(root/"file_numeros.py")],check=True)
print("Fin du passage. Numéros à reprendre :",failures,flush=True)
raise SystemExit(bool(failures))
