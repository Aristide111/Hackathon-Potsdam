"""Test shared-folio subdivisions on four reviewed CoEvolution Quarterly pages."""
import base64,csv,json,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import unicodedata
from urllib.request import Request,urlopen

root=Path(sys.argv[1]).resolve()
project=root.parents[1]
cases=[]
for row in csv.DictReader((root.parent/"cas-elargis.tsv").open(),delimiter="\t"):
    year,issue,physical,folio,toc_page,toc = (row[k] for k in ("year","issue","page_pdf","folio","toc_pdf","row"))
    expected=toc.split(" ▪ ")
    if (year,folio) in {("1974","5"),("1974","7")}:
        expected=expected[1:]
    cases.append((year,issue,int(physical),int(folio),int(toc_page),toc,expected))
checkpoints={}
for path in sorted((project/"EcoMedia - OCR production/pages-ocr").glob("??????.json")):
    row=json.loads(path.read_text())
    page=row["page"]
    for year,issue,physical,*_ in cases:
        if page["filename"]==f"{year}_CoevolutionQuarterly_{issue}.pdf" and page["page_pdf"]==physical:
            checkpoints[(year,physical)]=row
    if len(checkpoints)==len(cases):
        break
key=subprocess.check_output(["security","find-generic-password","-s","recherche-shs","-a","ilaas","-w"],text=True).strip()
instruction="""Vérifie sur le scan le contenu d'une rangée de sommaire de CoEvolution Quarterly. L'OCR et les boîtes localisent les lignes. Les puces de la rangée peuvent annoncer plusieurs contributions ou sous-notices distinctes au même folio. Distingue le titre englobant des unités qui ont un titre ou une présentation propres sur la page. Pour un texte présenté sous le seul nom de son auteur, reprends ce nom comme libellé et comme auteur si attribué. Donne seulement les auteurs affirmés par la page, y compris les signatures en fin de notice. Une mention, attribution d'image ou recommandation n'est pas une signature de texte. Une unité attestée visuellement peut avoir des preuves OCR manquantes: indique visual_only=true et décris sa position. N'invente pas de référence. Réponds uniquement en JSON {group_title:string|null, units:[{label:string, authors:[string], kind:'contribution'|'subentry'|'uncertain', evidence:[string], visual_only:boolean, location:string}], notes:string}."""
def run(case):
    year,issue,physical,folio,toc_page,toc,expected=case
    filename=f"{year}_CoevolutionQuarterly_{issue}.pdf"
    data=checkpoints.get((year,physical))
    if data is None:
        raise ValueError(f"OCR absent: {filename} p. PDF {physical}")
    lines=[]
    if data:
        zones={z["zone_id"]:z for z in data["page"]["zones"]}
        per_zone=[]
        for block in data["blocks"]:
            if not block["lines"]:continue
            zone=zones[block["zone_id"]]
            per_zone.append((zone,block))
        for zone,block in sorted(per_zone,key=lambda b:(b[0]["bbox_normalized"][1],b[0]["bbox_normalized"][0])):
            for i,line in enumerate(block["lines"]):
                if i>=32 and i<len(block["lines"])-5:continue
                lines.append(dict(ref=f"L{len(lines)+1:03}",zone_id=block["zone_id"],line_id=line["line_id"],
                    type=block["label"],box=[round(v,1) for v in line["bbox_pdf_pt"]],text=line["text"]))
    content=dict(issue=filename,printed_folio=folio,page_pdf=physical,toc_row=toc,
                 lines=[{k:l[k] for k in ("ref","type","box","text")} for l in lines])
    pdf=project/"corpus/pdfs/Coevolution_Quarterly"/filename
    jpg=subprocess.check_output(["/opt/homebrew/bin/pdftoppm","-f",str(physical),"-l",str(physical),
        "-singlefile","-cropbox","-scale-to","1700","-jpeg",str(pdf)])
    payload=dict(model="qwen-3.8-27b",temperature=0,max_tokens=2600,chat_template_kwargs={"enable_thinking":False},
        messages=[dict(role="user",content=[dict(type="text",text=instruction),
            dict(type="image_url",image_url=dict(url="data:image/jpeg;base64,"+base64.b64encode(jpg).decode())),
            dict(type="text",text=json.dumps(content,ensure_ascii=False))])])
    req=Request("https://llm.ilaas.fr/v1/chat/completions",data=json.dumps(payload).encode(),
        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    with urlopen(req,timeout=140) as response:
        reply=json.load(response)
    raw=reply["choices"][0]["message"]["content"].strip()
    answer=json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",raw,flags=re.I))
    refs={l["ref"]:l for l in lines}
    for unit in answer["units"]:
        cited=unit.get("evidence",[])
        unit["resolved_lines"]=[refs[r] for r in cited if r in refs]
        unit["invalid_refs"]=sorted(set(cited)-refs.keys())
    print(year,folio,len(answer["units"]),"unités",flush=True)
    return dict(year=year,filename=filename,document_id=data["page"]["document_id"] if data else None,
                version_pdf=data["page"]["version_pdf"] if data else None,printed_folio=folio,page_pdf=physical,
                toc_row=toc,expected=expected,answer=answer,raw=raw,usage=reply.get("usage"))
def norm(s):
    s=unicodedata.normalize("NFKC",s).casefold()
    return "".join(c for c in s if c.isalnum())
with ThreadPoolExecutor(max_workers=4) as pool, (root/"subdivisions-elargies.jsonl").open("w") as stream, (root/"subdivisions-elargies-controle.csv").open("w",newline="") as cs:
    jobs=[(case,pool.submit(run,case)) for case in cases]
    writer=csv.writer(cs);writer.writerow(["year","folio","unit_expected","exact_normalized_match"])
    for case,job in jobs:
        try:
            row=job.result()
        except Exception as error:
            print("Erreur",case[:4],type(error).__name__,str(error)[:200],flush=True)
            year,issue,physical,folio,toc_page,toc,expected=case
            row=dict(year=year,filename=f"{year}_CoevolutionQuarterly_{issue}.pdf",page_pdf=physical,
                     printed_folio=folio,toc_page_pdf=toc_page,toc_row=toc,expected=expected,
                     error=str(error),answer={"units":[]})
        stream.write(json.dumps(row,ensure_ascii=False)+"\n")
        stream.flush()
        found={norm(u["label"]) for u in row["answer"]["units"]}
        for name in row["expected"]:
            writer.writerow([row["year"],row["printed_folio"],name,int(norm(name) in found)])
