"""Re-run the three reviewed contents pages with image plus OCR evidence."""
import base64
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import Request, urlopen

pilot=Path(sys.argv[1]).resolve()
project=pilot.parents[1]
key=subprocess.check_output(["security","find-generic-password","-s","recherche-shs","-a","ilaas","-w"],text=True).strip()
rows=list(map(json.loads,(pilot/"pages-folios-v2.jsonl").open()))
instructions="""L'image est la preuve principale. L'OCR avec ses coordonnées aide à localiser et à contrôler exactement les titres, folios et auteurs.
Lis la structure visuelle. Un grand titre de rubrique, même sur plusieurs lignes dans la colonne de gauche, est un objet section, jamais une contribution. Pour les sections, regroupe les lignes du titre et attribue un section_id local S01, etc.
Si folio_position est trailing, chaque folio imprimé clôt une entrée; plusieurs folios sur une même ligne ouvrent plusieurs entrées distinctes. Sur la première ligne de 1974, lire les deux entrées, y compris le texte entre les deux folios. Garde ensemble les éléments à puces qui ne partagent qu'un seul folio. Si leading, chaque nombre ou intervalle dans la colonne gauche commence une entrée et son texte est à droite; utilise la hauteur et les row_hints, qui ne couvrent pas les nombres déjà dans la même ligne. Garde les rangées qui se poursuivent. Écarte colophon, date, numéros dans le titre. Une destination telle que inside back cover peut fonder une entrée. Relève tous les auteurs explicitement attribués, d'après le texte ou la typographie, sans inférer un auteur de la seule mention de son nom.
Réponds uniquement en JSON: {"sections":[{"section_id":"S01","title":"...","evidence":["L..."]}],"entries":[{"title":"...","printed_page":null,"authors":[],"section_id":null,"evidence":["L..."],"uncertain":false}],"incomplete":false}. Les refs doivent exister dans les lignes données. Ne force pas une référence fausse si l'image est seule lisible; indique uncertain. Chaque entrée cite les lignes nécessaires au titre, au folio et à la signature. Ne mets aucun fragment de titre de rubrique dans entries."""
def read(row):
    source=json.loads(row["text"])
    pdf=project/"corpus/pdfs"/row["document_id"].split(":")[1]/source["issue"]
    number=str(row["page_pdf"])
    jpg=subprocess.check_output(["/opt/homebrew/bin/pdftoppm","-f",number,"-l",number,"-singlefile","-cropbox","-scale-to","2100","-jpeg",str(pdf)])
    payload=dict(model="qwen-3.8-27b",temperature=0,max_tokens=6500,chat_template_kwargs={"enable_thinking":False},
             messages=[dict(role="user",content=[dict(type="text",text=instructions),dict(type="image_url",image_url=dict(url="data:image/jpeg;base64,"+base64.b64encode(jpg).decode())),dict(type="text",text=row["text"])])])
    req=Request("https://llm.ilaas.fr/v1/chat/completions",data=json.dumps(payload).encode(),
                headers={"Content-Type":"application/json","Authorization":"Bearer "+key})
    start=time.monotonic()
    with urlopen(req,timeout=140) as response:
        payload=json.load(response)
    choice=payload["choices"][0]
    raw=choice["message"]["content"].strip()
    clean=re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",raw,flags=re.I)
    answer=json.loads(clean)
    refs={l["ref"] for l in source["lines"]}
    sections={l["section_id"]:l["title"] for l in answer["sections"]}
    problems=[]
    for item in answer["sections"]+answer["entries"]:
        bad=set(item.get("evidence",[]))-refs
        if bad:
            problems.append(dict(title=item["title"],invalid_refs=sorted(bad)))
    for entry in answer["entries"]:
        entry["section"]=sections.get(entry.get("section_id"))
    result=dict(id=row["id"],reponse=answer,raw=raw,modele=payload.get("model"),usage=payload.get("usage"),
                finish_reason=choice.get("finish_reason"),seconds=round(time.monotonic()-start,2),ref_errors=problems)
    print(row["id"],len(answer["sections"]),"rubriques",len(answer["entries"]),"entrées",len(problems),"références invalides",flush=True)
    return result
target=pilot/"extraction-multimodale.jsonl"
temporary=target.with_suffix(".tmp")
with ThreadPoolExecutor(max_workers=3) as pool, temporary.open("w") as stream:
    for row in pool.map(read,rows):
        stream.write(json.dumps(row,ensure_ascii=False)+"\n")
temporary.replace(target)
