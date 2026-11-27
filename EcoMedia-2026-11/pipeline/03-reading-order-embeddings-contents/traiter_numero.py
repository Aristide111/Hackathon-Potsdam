"""Process an OCR-complete issue with two multimodal passes and resumable page results."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

GENRES = ("article", "compte_rendu", "chronique", "editorial", "entretien", "lettre",
          "notice", "publicite", "sommaire", "fiction", "poeme", "autre")
MODEL = "qwen-3.8-27b"
VERSION = "numero-v1"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("project", type=Path)
parser.add_argument("pdf")
mode = parser.add_mutually_exclusive_group(required=True)
mode.add_argument("--toc", nargs="+", type=int)
mode.add_argument("--reperer-sommaire", action="store_true")
mode.add_argument("--sans-sommaire", action="store_true")
parser.add_argument("--workers", type=int, default=4)
parser.add_argument("--sommaire-seul", action="store_true")
args = parser.parse_args()
project = args.project.resolve()
paths = list((project/"corpus"/"pdfs").glob("*/"+args.pdf))
if len(paths) != 1 or paths[0].name != args.pdf:
    raise SystemExit("Un seul PDF source doit correspondre au nom fourni.")
pdf = paths[0]
with pdf.open("rb") as stream:
    version = hashlib.file_digest(stream, "sha256").hexdigest()
pages = {}
for path in sorted((project/"EcoMedia - OCR production/pages-ocr").glob("??????.json")):
    row = json.loads(path.read_text())
    page = row["page"]
    if page["filename"] == pdf.name and page["version_pdf"] == version:
        pages[page["page_pdf"]] = row
        if len(pages)==page["total_pages"]:
            break
if not pages:
    raise SystemExit("OCR disponible pour aucune page de cette version.")
total = next(iter(pages.values()))["page"]["total_pages"]
missing = sorted(set(range(1,total+1))-pages.keys())
if missing:
    raise SystemExit(f"OCR incomplet dans ce numéro : {len(missing)} pages manquent.")
if not set(args.toc or []) <= pages.keys():
    raise SystemExit("Page de sommaire hors du numéro.")
profile_path=Path(__file__).with_name("profils-sommaires.json")
issue_profile=json.loads(profile_path.read_text()).get(pdf.name,{}) if profile_path.exists() else {}
series_path=Path(__file__).with_name("profils-revues.json")
series_profile=json.loads(series_path.read_text()).get(pdf.parent.name,{}) if series_path.exists() else {}
if issue_profile.get("pages"):
    args.toc=issue_profile["pages"]
    args.reperer_sommaire=False
doc_id = pages[1]["page"]["document_id"]
out = project/"EcoMedia - sommaires et plongements"/"numeros"/pdf.stem
out.mkdir(parents=True,exist_ok=True)
lock = out/".actif"
try:
    lock.mkdir()
except FileExistsError:
    raise SystemExit(f"Un traitement utilise déjà {out}.")
def save(path,data):
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2))
    temp.replace(path)
def export(name,rows):
    path=out/name
    temp=path.with_suffix(".tmp")
    with temp.open("w") as stream:
        for row in rows:
            stream.write(json.dumps(row,ensure_ascii=False)+"\n")
    temp.replace(path)
def key_text(text):
    return "".join(c for c in unicodedata.normalize("NFKC",text.casefold()) if c.isalnum())
def stage(number,prompt,context,list_field=None):
    row=pages[number]
    candidates=[]
    for block in row["blocks"]:
        for line in block["lines"]:
            text=line["text"].strip()
            if text:
                candidates.append(dict(line_id=line["line_id"],zone_id=block["zone_id"],label=block["label"],
                                       box=[round(v,1) for v in line["bbox_pdf_pt"]],text=text))
    # Retain short margin and heading lines before the larger OCR context budget is spent.
    candidates.sort(key=lambda l:(l["label"] not in ("title","figure_caption","abandon"),l["box"][1],l["box"][0]))
    lines=[]
    size=0
    for line in candidates:
        size+=len(line["text"])
        if size>11000:
            break
        lines.append(dict(id=f"L{len(lines)+1:03}",**line))
    jpg=subprocess.check_output(["/opt/homebrew/bin/pdftoppm","-f",str(number),"-l",str(number),
                  "-singlefile","-cropbox","-scale-to","1700","-jpeg",str(pdf)])
    source=json.dumps(dict(context=context,ocr_partiel=len(lines)<len(candidates),
                 lines=[{k:v for k,v in l.items() if k not in ("zone_id","line_id")} for l in lines]),ensure_ascii=False)
    request=dict(model=MODEL,temperature=0,max_tokens=12000,chat_template_kwargs={"enable_thinking":False},
             messages=[dict(role="user",content=[dict(type="text",text=prompt),
               dict(type="image_url",image_url=dict(url="data:image/jpeg;base64,"+base64.b64encode(jpg).decode())),
               dict(type="text",text=source)])])
    req=Request("https://llm.ilaas.fr/v1/chat/completions",data=json.dumps(request).encode(),
        headers={"Authorization":"Bearer "+secret,"Content-Type":"application/json"})
    for attempt in range(3):
        try:
            with urlopen(req,timeout=140) as response:
                result=json.load(response)
            choice=result["choices"][0]
            raw=choice["message"]["content"].strip()
            if choice.get("finish_reason")=="length":
                raise ValueError("JSON tronqué")
            cleaned=re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",raw,flags=re.I)
            answer=json.loads(cleaned)
            if isinstance(answer,list) and list_field and all(isinstance(x,dict) for x in answer):
                answer={list_field:answer} if list_field=="rows" else {"folio":None,list_field:answer}
            if not isinstance(answer,dict):
                raise ValueError("JSON doit être un objet")
            return dict(answer=answer,raw=raw,lines=lines,usage=result.get("usage"),model=result.get("model"))
        except (HTTPError,URLError,TimeoutError,ValueError) as error:
            if isinstance(error,HTTPError) and error.code not in (429,500,502,503,504):
                raise
            if attempt==2:
                raise
            time.sleep(45 if isinstance(error,HTTPError) and error.code==429 else 4*(attempt+1))

toc_prompt="""Lis toute cette page de sommaire avec son scan et son OCR. Extrais les vraies rangées dans l'ordre des rubriques.
Chaque folio imprimé peut regrouper plusieurs titres séparés par des carrés. Garde la rangée et une liste de ses titres candidats.
Titre de rubrique, colophon et annotations de couverture ne sont pas des rangées numérotées.
Folios et noms doivent être recopiés. Ne calcule aucun index PDF. Dans refs, cite toujours les identifiants OCR Lnnn (jamais de texte libre ni de liste vide). Réponds uniquement en JSON
{"rows":[{"section":null,"folio":null,"titles":[],"authors_printed":[],"refs":[]}]}."""
body_prompt="""Lis la page complète de ce numéro, avec le scan, l'OCR et les candidats du sommaire.
Identifie toutes les unités éditoriales visibles et les continuations, même si elles sont absentes du sommaire.
Sépare les articles, notices et contributions qui partagent la page. Pour un compte rendu, rattache sa fiche et l'ouvrage recensé sans les compter deux fois.
Distingue les personnes qui signent la contribution et celles qui ont écrit ou édité l'ouvrage recensé.
Le genre est une classification proposée, valeur unique parmi : """+", ".join(GENRES)+""". Utilise null si indécidable.
genre_imprime est réservé à une qualification éditoriale explicitement écrite sur la page, sinon null. N'ajoute aucun commentaire au champ genre.
Une contribution peut continuer avant ou après cette page. Cite les ids des lignes OCR et décris la position des frontières même si les coordonnées OCR sont incomplètes.
Les ids doivent exister. Une page sans texte peut produire un tableau vide.
Réponds uniquement en JSON {"folio":null,"units":[{"title":null,"genre":null,"genre_imprime":null,"authors":[],"reviewed_work_authors":[],
"starts_here":null,"ends_here":null,"refs":[],"boundary_note":null}]}."""
body_prompt += "\n"+series_profile.get("body","")

def recover_ocr_lines(item, lines):
    titles = [t for t in (item.get("titles") or []) if isinstance(t, str) and t.strip()]
    if not titles:
        return []
    recovered = []
    for line in lines:
        kline = key_text(line["text"])
        tokens = [key_text(w) for w in re.findall(r"[^\W_]+", line["text"])]
        for t in titles:
            kt = key_text(t)
            if len(kt) >= 8 and kt in kline:
                recovered.append(line)
                break
            if 4 <= len(kt) < 8 and (kt == kline or kt in tokens or (len(kt) >= 5 and kt in kline)):
                recovered.append(line)
                break
    if recovered:
        return recovered
    words = list(dict.fromkeys(
        key_text(w) for t in titles for w in re.findall(r"[^\W_]+", t) if len(key_text(w)) >= 4
    ))
    if not words:
        return []
    matched_words = set()
    hits = []
    for line in lines:
        kline = key_text(line["text"])
        found = [w for w in words if w in kline]
        if found:
            matched_words.update(found)
            hits.append(line)
    needed = 1 if len(words) == 1 else max(2, (len(words) + 1) // 2)
    if len(matched_words) >= needed or any(len(w) >= 8 for w in matched_words):
        return hits
    return []

def validate_toc(items, number):
    if not items or (not issue_profile.get("allow_unpaginated") and
                     not any(row.get("folio") is not None and str(row["folio"]).strip() for row in items)):
        raise ValueError(f"Sommaire page {number} : aucun folio exploitable")
    invalid = [row for row in items if row.get("unknown_refs") or not row.get("lines")]
    if invalid:
        raise ValueError(f"Sommaire page {number} : {len(invalid)} rangées sans preuve OCR valide")

def one(number,folder,prompt,context):
    target=folder/f"{number:04}.json"
    if target.exists():
        existing = json.loads(target.read_text())
        if existing.get("version_pdf") != version or existing.get("workflow") != VERSION:
            raise ValueError(f"Checkpoint d’une autre version : {target}")
        if folder.name == "sommaire":
            validate_toc(existing["answer"]["rows"], number)
        return existing
    field="rows" if folder.name=="sommaire" else "units"
    result=stage(number,prompt,context,list_field=field)
    items=result["answer"].get(field)
    if not isinstance(items,list) or any(not isinstance(item,dict) for item in items):
        raise ValueError(f"{field} invalide en page {number}")
    ref={line["id"]:line for line in result["lines"]}
    for index,item in enumerate(items,1):
        ids=item.pop("refs",[])
        ids=ids if isinstance(ids,list) else []
        item["lines"]=[ref[r] for r in ids if isinstance(r,str) and r in ref]
        item["unknown_refs"]=[r for r in ids if not isinstance(r,str) or r not in ref]
        if field=="units":
            item["unit_id"]=f"{version}:{VERSION}:p{number:04}:u{index:02}"
            if item.get("genre") not in (*GENRES,None):
                item["genre"]=None
    if field == "rows":
        rejected=[]
        accepted=[]
        for item in items:
            if item.get("unknown_refs") or not item.get("lines"):
                recovered=recover_ocr_lines(item, result["lines"])
                if recovered:
                    item["model_unknown_refs"]=item["unknown_refs"]
                    item["unknown_refs"]=[]
                    item["lines"]=recovered
                    item["evidence_status"]="ocr_title_recovered"
                else:
                    rejected.append(item)
                    continue
            accepted.append(item)
        if rejected:
            result["answer"]["rows_excluded"]=rejected
            save(folder/f"{number:04}.a-verifier.json",dict(page_pdf=number,version_pdf=version,rows=rejected))
        if not any(row.get("folio") is not None and str(row["folio"]).strip() for row in accepted):
            historical_path=out.parents[1]/"sommaires-entrees.jsonl"
            if historical_path.exists():
                for raw in map(json.loads,historical_path.open()):
                    if raw["document_id"]!=doc_id or raw["version_pdf"]!=version or number not in raw["toc_page_pdf"]:
                        continue
                    folio=raw.get("start_as_reported")
                    if not isinstance(folio,int) or folio<=0 or raw.get("flags"):
                        continue
                    term=key_text(raw["title"])
                    corroborated=[line for line in result["lines"] if len(term)>=8 and term in key_text(line["text"])]
                    if corroborated:
                        accepted.append(dict(section=raw["section"],folio=folio,titles=[raw["title"]],
                            authors_printed=raw["authors"],lines=corroborated,unknown_refs=[],
                            evidence_status="legacy_title_recovered",folio_status="historical_candidate"))
        result["answer"]["rows"]=accepted
        validate_toc(accepted, number)
        items=accepted
    result.update(page_pdf=number,document_id=doc_id,version_pdf=version,workflow=VERSION)
    save(target,result)
    print(field,number,len(items),flush=True)
    return result

try:
    secret=subprocess.check_output(["security","find-generic-password","-s","recherche-shs","-a","ilaas","-w"],text=True).strip()
    if args.sans_sommaire:
        args.toc = []
    if args.reperer_sommaire:
        scout=out/"reperage"
        scout.mkdir(exist_ok=True)
        probe="""Examine le fac-similé et son OCR. Détermine si la page donne une liste de contributions ou rubriques avec leurs folios, y compris si le sommaire commence ici ou se poursuit d'une autre page. Les annonces, le colophon, les couvertures et les articles avec une liste interne sont distincts. JSON uniquement : {"decision":"contents|partial_contents|other|uncertain","refs":["L001"]}. Cite des identifiants OCR existants."""
        def classify(n):
            target=scout/f"{n:04}.json"
            if target.exists():
                result=json.loads(target.read_text())
                if result.get("version_pdf")!=version:
                    raise ValueError(f"Repérage sur une autre version : {target}")
            else:
                result=stage(n,probe,{"page_pdf":n})
                result.update(page_pdf=n,version_pdf=version)
                save(target,result)
            answer=result["answer"]
            ids={line["id"] for line in result["lines"]}
            refs=answer.get("refs",[])
            return n if answer.get("decision") in {"contents","partial_contents"} and refs and all(r in ids for r in refs) else None
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            candidates=sorted(set(range(1,min(8,total)+1))|{total})
            args.toc=[n for n in pool.map(classify,candidates) if n is not None]
        if not args.toc:
            raise SystemExit("Aucun sommaire repéré avec preuve; numéro à contrôler.")
        print("Sommaire candidat",args.toc,flush=True)
    toc=out/"sommaire"
    body=out/"corps"
    toc.mkdir(exist_ok=True)
    body.mkdir(exist_ok=True)
    print(pdf.name,total,"pages",flush=True)
    contents=[]
    for number in args.toc:
        override=toc/f"{number:04}.corrige.json"
        if override.exists():
            corrected=json.loads(override.read_text())
            if corrected["version_pdf"] != version or corrected["page_pdf"] != number:
                raise ValueError(f"Correction sur une autre version : {override}")
            validate_toc(corrected["answer"]["rows"],number)
            contents.append(corrected)
            continue
        profile = toc_prompt+"\n"+series_profile.get("toc","")+"\n"+issue_profile.get("prompt","")
        if pdf.name == "1974_CoevolutionQuarterly_1.pdf":
            profile += ("\nPour cette mise en page, chaque folio termine l'entrée qui le précède. "
                        "Une ligne peut contenir plusieurs folios et donc plusieurs entrées. "
                        "Si plusieurs titres à puces partagent le même folio, garde les titres dans une même rangée. "
                        "Un intertitre est uniquement une rubrique. Les valeurs de refs sont des ids Lnnn; "
                        "recopie le numéro imprimé dans folio.")
        contents.append(one(number,toc,profile,{"page_sommaire":number}))
    by_page={}
    refs=[]
    bodies={n:key_text(" ".join(b.get("text_normalized") or "" for b in row["blocks"]))
            for n,row in pages.items() if n not in args.toc}
    for result in contents:
        for row in result["answer"]["rows"]:
            titles=list(dict.fromkeys(
                part for title in (row.get("titles") or []) if isinstance(title,str)
                for part in re.split(r"\s*[•▪■]\s*",title) if len(key_text(part))>=8
            ))
            scored=[]
            for n,text in bodies.items():
                score=sum(key_text(t) in text for t in titles)
                if score:scored.append((score,n))
            scored.sort(key=lambda v:(-v[0],v[1]))
            hits=[dict(page_pdf=n,titles_matched=s) for s,n in scored[:3]]
            enriched=dict(row,toc_page_pdf=result["page_pdf"],page_candidates=hits)
            refs.append(enriched)
            for hit in hits:
                by_page.setdefault(hit["page_pdf"],[]).append(dict(folio=row.get("folio"),titles=titles))
    export("sommaire-candidats.jsonl",refs)
    save(out/"manifeste-sommaire.json",dict(document_id=doc_id,version_pdf=version,model=MODEL,
        workflow=VERSION,toc_page_pdf=args.toc,rows=len(refs),state="complete"))
    if args.sommaire_seul:
        print(f"Sommaire publié : {len(refs)} entrées",flush=True)
        raise SystemExit(0)
    def publish():
        done=[]
        for path in sorted(body.glob("[0-9][0-9][0-9][0-9].json")):
            done.append(json.loads(path.read_text()))
        export("unites.jsonl",(dict(unit,document_id=r["document_id"],version_pdf=r["version_pdf"],page_pdf=r["page_pdf"])
                             for r in done for unit in r["answer"]["units"]))
        export("folios-candidats.jsonl",(dict(document_id=doc_id,version_pdf=version,page_pdf=r["page_pdf"],
                     folio=r["answer"].get("folio"),status="candidate") for r in done if r["answer"].get("folio") is not None))
        save(out/"manifeste.json",dict(document_id=doc_id,version_pdf=version,model=MODEL,workflow=VERSION,
                 generated_fields=["genre"],genre_values=GENRES,toc_page_pdf=args.toc,pages_total=total,
                 pages_processed=len(done),updated=datetime.now().astimezone().isoformat(),
                 state="complete" if len(done)==total else "partial"))
    publish()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        tasks={pool.submit(one,n,body,body_prompt,{"page_pdf":n,
                  "candidats_sommaire":by_page.get(n,[])[:12],
                  "page_sommaire_connue":n in args.toc}):n for n in sorted(pages)}
        for count,job in enumerate(as_completed(tasks),1):
            try:
                job.result()
            except Exception as error:
                print(f"ERREUR page {tasks[job]} {type(error).__name__}: {error}",file=sys.stderr,flush=True)
            if count % 12 == 0:
                publish()
    publish()
finally:
    lock.rmdir()
