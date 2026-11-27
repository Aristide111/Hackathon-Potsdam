"""Publish OCR coverage and enqueue issues with a configured contents page."""
import argparse
from collections import defaultdict, Counter
import json
from pathlib import Path
import re
import subprocess
import sys
import time

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--execute", action="store_true")
parser.add_argument("--corps", action="store_true")
parser.add_argument("--watch", action="store_true")
parser.add_argument("--limit", type=int, default=10)
args=parser.parse_args()
root=Path(__file__).resolve().parent
project=root.parent
if args.limit<1 or args.corps and not args.execute:
    parser.error("Indiquer au moins un numéro et activer --execute pour lancer le corps")
inventory=list(map(json.loads,(root/"inventaire-ocr-source.jsonl").open()))
candidates={}
for row in map(json.loads,(root/"lot-elargi-coevolution.jsonl").open()):
    candidates[row["pdf"]]=(set(row["contents_candidate_pdf_pages"]),row["basis"])
for source in sorted((project/"corpus/toc_mistral").rglob("*_ocr_toc.md")):
    name=source.name.removesuffix("_ocr_toc.md")+".pdf"
    pages={int(n) for n in re.findall(r"^--- Page (\d+) ---",source.read_text(),re.M)}
    if pages and name not in candidates:
        candidates[name]=(pages,"legacy_toc_ocr")

profile_path=root/"profils-sommaires.json"
if profile_path.exists():
    for name,row in json.loads(profile_path.read_text()).items():
        if row.get("pages"):
            candidates[name]=(set(row["pages"]),"facsimile_reviewed_profile")

def scan():
    seen=defaultdict(set)
    for path in (project/"EcoMedia - OCR production/pages-ocr").glob("??????.json"):
        header=json.loads(path.read_text())["page"]
        seen[(header["document_id"],header["version_pdf"])].add(header["page_pdf"])
    output=[]
    for raw in inventory:
        key=raw["document_id"],raw["version_pdf"]
        full=seen[key]==set(range(1,raw["total_pages"]+1))
        issue=root/"numeros"/raw["filename"].removesuffix(".pdf")
        published=issue/"sommaire-candidats.jsonl"
        has_toc=False
        if published.exists():
            rows=list(map(json.loads,published.open()))
            has_toc=bool(rows) and any(r.get("folio") is not None for r in rows) and all(not r.get("unknown_refs") for r in rows)
        body=list((issue/"corps").glob("????.json"))
        toc,basis=candidates.get(raw["filename"],(set(),None))
        profile=raw["title"]=="Coevolution_Quarterly"
        if not full:
            state="ocr_incomplet"
        elif not profile:
            state="profil_revue_a_verifier"
        elif has_toc and len(body)==raw["total_pages"]:
            state="corps_termine"
        elif (issue/".actif").is_dir():
            state="analyse_en_cours"
        elif has_toc:
            state="sommaire_disponible"
        elif toc:
            state="sommaire_a_traiter"
        else:
            state="pages_sommaire_a_reperer"
        output.append(dict(**raw,ocr_pages=len(seen[key]),ocr_complete=full,toc_pages=sorted(toc),
                           toc_basis=basis,pages_body=len(body),state=state))
    target=root/"file-numeros.jsonl"
    temporary=target.with_suffix(".tmp")
    with temporary.open("w") as stream:
        for row in output:
            stream.write(json.dumps(row,ensure_ascii=False)+"\n")
    temporary.replace(target)
    result=Counter(r["state"] for r in output if r["title"]=="Coevolution_Quarterly")
    print("CoEvolution Quarterly",dict(result),flush=True)
    return output

started=set()
while True:
    rows=scan()
    eligible={"sommaire_a_traiter"}
    if args.corps:
        eligible.add("sommaire_disponible")
    if args.execute:
        for row in rows:
            if len(started)>=args.limit:
                break
            key=row["document_id"]
            if row["state"] not in eligible or key in started or not row["toc_pages"]:
                continue
            started.add(key)
            call=[sys.executable,"-u",str(root/"traiter_numero.py"),str(project),row["filename"],
                  "--toc",*map(str,row["toc_pages"])]
            if not args.corps:
                call.append("--sommaire-seul")
            code=subprocess.run(call,check=False).returncode
            print(f"{row['filename']} · code {code}",flush=True)
    if not args.watch or len(started)>=args.limit:
        break
    time.sleep(120)
