"""One held-out folio test: contents, local page retrieval, body verification."""
import base64,json,re,subprocess,sys,unicodedata
from pathlib import Path
from urllib.request import Request,urlopen

root=Path(sys.argv[1])
folder=root/"EcoMedia - sommaires et plongements/pilote-qwen"
filename="1978_CoevolutionQuarterly_1.pdf"
pdf=root/"corpus/pdfs/Coevolution_Quarterly"/filename
pages={}
for f in (root/"EcoMedia - OCR production/pages-ocr").glob("??????.json"):
    row=json.loads(f.read_text())
    if row["page"]["filename"]==filename:
        pages[row["page"]["page_pdf"]]=row
        if len(pages)==row["page"]["total_pages"]:break
assert len(pages)==158
key=subprocess.check_output(["security","find-generic-password","-s","recherche-shs","-a","ilaas","-w"],text=True).strip()
def read(number,prompt,context):
    row=pages[number]
    lines=[]
    for b in row["blocks"]:
        for l in b["lines"]:
            lines.append(dict(id=f"L{len(lines)+1:03}",zone_id=b["zone_id"],line_id=l["line_id"],
                              box=[round(v,1) for v in l["bbox_pdf_pt"]],text=l["text"]))
    jpg=subprocess.check_output(["/opt/homebrew/bin/pdftoppm","-f",str(number),"-l",str(number),
        "-singlefile","-cropbox","-scale-to","1950","-jpeg",str(pdf)])
    source=json.dumps(dict(context=context,lines=[{k:l[k] for k in ("id","box","text")} for l in lines]),ensure_ascii=False)
    payload=dict(model="qwen-3.8-27b",temperature=0,max_tokens=4500,chat_template_kwargs={"enable_thinking":False},
        messages=[dict(role="user",content=[dict(type="text",text=prompt),
        dict(type="image_url",image_url=dict(url="data:image/jpeg;base64,"+base64.b64encode(jpg).decode())),
        dict(type="text",text=source)])])
    req=Request("https://llm.ilaas.fr/v1/chat/completions",data=json.dumps(payload).encode(),
        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    with urlopen(req,timeout=140) as r: reply=json.load(r)
    raw=reply["choices"][0]["message"]["content"].strip()
    answer=json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",raw,flags=re.I))
    return dict(answer=answer,raw=raw,lines=lines,usage=reply.get("usage"))
def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKC",s.casefold()) if c.isalnum())
toc=read(3,"Lis le scan du sommaire et l'OCR. Extrais uniquement la rangée du folio imprimé 92. "
         "Renvoie un JSON avec folio, rubrique, titres (un titre par carré ou puce) et preuves (ids L…). "
         "Ne devine pas la page PDF cible.",{"folio_cible":92})
titles=toc["answer"]["titres"]
assert len(titles)>=2,toc["answer"]
rank=[]
for number,row in pages.items():
    if number in (2,3):continue
    body=norm(" ".join(b.get("text_normalized") or "" for b in row["blocks"]))
    found=[t for t in titles if norm(t) in body]
    rank.append(dict(page_pdf=number,score=len(found),matches=found))
rank.sort(key=lambda r:(-r["score"],r["page_pdf"]))
assert rank[0]["score"]>rank[1]["score"],rank[:5]
target=rank[0]["page_pdf"]
print("Sommaire",toc["answer"],"Premier résultat",rank[0],flush=True)
body=read(target,"Vérifie le folio imprimé sur l'image puis localise chacun des titres transmis. "
    "Pour chaque titre, relie le compte rendu et la fiche bibliographique du même objet sans les compter deux fois. "
    "Distingue auteur ou signataire du compte rendu et auteur ou éditeur de l'ouvrage; conserve les initiales telles que lues. "
    "Pour chaque notice, cite des ids L… distincts pour le titre, le compte rendu, la signature et la fiche. "
    "Donne une description des limites spatiales et indique si la fin est incertaine. N'inclus pas les autres notices. "
    "Réponds en JSON {folio_vu,notices:[{titre,signataire,ouvrage_auteurs,preuve_titre,preuve_compte_rendu,preuve_signature,preuve_fiche,limites,fin_incertaine}]}.",
    {"sommaire":toc["answer"]})
def evidence(stage):
    valid={l["id"] for l in stage["lines"]}
    def walk(v):
        if isinstance(v,dict):
            for value in v.values():yield from walk(value)
        elif isinstance(v,list):
            for i in v:yield from walk(i)
        elif isinstance(v,str) and re.fullmatch(r"L\d{3,}",v):
            yield v
    cited=set(walk(stage["answer"]))
    stage["unknown_refs"]=sorted(cited-valid)
    stage["resolved_lines"]=[l for l in stage["lines"] if l["id"] in cited]
    del stage["lines"]
for stage in (toc,body):evidence(stage)
out=dict(document_id=pages[target]["page"]["document_id"],version_pdf=pages[target]["page"]["version_pdf"],
         toc_page_pdf=3,rank=rank[:5],selected_pdf_page=target,toc=toc,body=body)
(folder/"test-bout-en-bout-1978-92.json").write_text(json.dumps(out,ensure_ascii=False,indent=2))
print(json.dumps(body["answer"],ensure_ascii=False),flush=True)
