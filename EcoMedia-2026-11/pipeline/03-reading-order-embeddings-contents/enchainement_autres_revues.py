"""Process remaining magazines in --sommaire-seul mode after CoEvolution Quarterly finishes."""
import json
from pathlib import Path
import subprocess
import sys
import time

ORDER = [
    "Wechselwirkung",
    "WholeEarth_Catalog",
    "Wholeearth_Review",
    "LaGueuleOuverte",
]

root = Path(__file__).resolve().parent
project = root.parent
journals = root / "journaux"
journals.mkdir(exist_ok=True)


def coevolution_busy():
    if (root / ".chaine-coevolution-active").is_dir():
        return True
    res = subprocess.run(
        ["pgrep", "-f", "enchainement_coevolution|Reprendre CoEvolution"],
        capture_output=True,
    )
    return res.returncode == 0


while coevolution_busy():
    print("Chaîne ou reprise CoEvolution en cours; démarrage dès sa fin.", flush=True)
    time.sleep(60)

failures = {}
for revue in ORDER:
    subprocess.run([sys.executable, str(root / "file_numeros.py")], check=True)
    rows = [
        r
        for r in map(json.loads, (root / "file-numeros.jsonl").open())
        if r["title"] == revue and r["ocr_complete"]
    ]
    rows.sort(key=lambda r: (not bool(r["toc_pages"]), r["filename"]))
    todo = []
    for r in rows:
        out = root / "numeros" / Path(r["filename"]).stem
        ms = out / "manifeste-sommaire.json"
        if ms.exists() and json.loads(ms.read_text()).get("state") == "complete":
            continue
        todo.append(r)
    print(f"=== {revue} : {len(todo)}/{len(rows)} sommaires à traiter ===", flush=True)
    rev_failures = []
    for r in todo:
        pdf = r["filename"]
        out = root / "numeros" / Path(pdf).stem
        if (out / ".actif").is_dir():
            print(pdf, "déjà actif", flush=True)
            continue
        args = ["--toc", *map(str, r["toc_pages"])] if r["toc_pages"] else ["--reperer-sommaire"]
        print(f"{revue} · {pdf} · {'pages connues' if r['toc_pages'] else 'repérage automatique'}", flush=True)
        with (journals / (Path(pdf).stem + ".log")).open("a") as log:
            code = subprocess.run(
                [sys.executable, "-u", str(root / "traiter_numero.py"),
                 str(project), pdf, "--workers", "16", "--sommaire-seul", *args],
                stdout=log, stderr=subprocess.STDOUT,
            ).returncode
        ms = out / "manifeste-sommaire.json"
        if code or not ms.exists() or json.loads(ms.read_text()).get("state") != "complete":
            rev_failures.append(pdf)
            print(f"{revue} · {pdf} · à vérifier/reprendre; la chaîne continue", flush=True)
    failures[revue] = rev_failures
    print(f"Fin {revue} : {len(todo) - len(rev_failures)}/{len(todo)} réussis, {len(rev_failures)} à vérifier", flush=True)

subprocess.run([sys.executable, str(root / "file_numeros.py")], check=True)
print("Fin de la chaîne 4 revues. Résumé des échecs :", {k: len(v) for k, v in failures.items()}, flush=True)
