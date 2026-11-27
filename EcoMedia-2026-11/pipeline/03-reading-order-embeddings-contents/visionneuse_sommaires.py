"""Generate an offline reviewer for the Qwen pilot and historical contents."""
import base64
import json
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import quote

pilot = Path(sys.argv[1]).resolve()
project = pilot.parents[1]
def read(path):
    if not path.exists():
        return []
    lines = path.read_text().splitlines()
    result = []
    for index,line in enumerate(lines):
        try:
            result.append(json.loads(line))
        except json.JSONDecodeError:
            if index != len(lines)-1:
                raise
    return result

pages = read(pilot/"pages.jsonl")
detection = {r["id"]:r for r in read(pilot/"detection.jsonl")}
extract = {r["id"]:r for r in read(pilot/"extraction.jsonl")}
revised = {r["id"]:r for r in read(pilot/"extraction-folios-v2.jsonl")}
hierarchy = {r["id"]:r for r in read(pilot/"extraction-hierarchie-v3.jsonl")}
multimodal = {r["id"]:r for r in read(pilot/"extraction-multimodale.jsonl")}
reviewed = multimodal.get("1976_CoevolutionQuarterly_1:p004",{}).get("reponse",{})
for entry in reviewed.get("entries",[]):
    if str(entry.get("printed_page")) == "72-79" and "L047" in entry.get("evidence",[]):
        entry["display_note"] = "Astronaut Russell Schweickart on the phone"

historical = {}
for row in read(pilot.parent/"sommaires-entrees.jsonl"):
    historical.setdefault((row["document_id"],row["version_pdf"]),[]).append(row)
wanted = {(p["document_id"],p["version_pdf"],p["page_pdf"]) for p in pages}
ocr_pages = {}
for path in sorted((project/"EcoMedia - OCR production/pages-ocr").glob("??????.json")):
    row=json.loads(path.read_text())
    page=row["page"]
    key=(page["document_id"],page["version_pdf"],page["page_pdf"])
    if key in wanted:
        ocr_pages[key]=row

renderer = shutil.which("pdftoppm") or "/opt/homebrew/bin/pdftoppm"
rendered=[]
for row in pages:
    key = (row["document_id"], row["version_pdf"], row["page_pdf"])
    issue = json.loads(row["text"])["issue"]
    local = ocr_pages.get(key)
    title = row["document_id"].split(":")[1]
    path = project/"corpus"/"pdfs"/title/issue
    number = str(row["page_pdf"])
    jpg = subprocess.check_output([renderer,"-f",number,"-l",number,"-singlefile","-cropbox","-scale-to","1200","-jpeg",str(path)])
    zones = {z["zone_id"]:z["bbox_normalized"] for z in local["page"]["zones"]} if local else {}
    line_boxes = {}
    if local:
        page = local["page"]
        a,b,c,d,e,f = page["pixel_to_pymupdf_unrotated"]
        determinant = a*d-b*c
        def pixel(x,y):
            return ((d*(x-e)-c*(y-f))/determinant/page["width_px"],
                    (-b*(x-e)+a*(y-f))/determinant/page["height_px"])
        for block in local["blocks"]:
            for line in block["lines"]:
                x1,y1,x2,y2 = line["bbox_pdf_pt"]
                points = [pixel(x,y) for x in (x1,x2) for y in (y1,y2)]
                line_boxes[line["line_id"]] = [min(q[0] for q in points), min(q[1] for q in points),
                                              max(q[0] for q in points), max(q[1] for q in points)]
    evidence = [dict(line,box=line_boxes.get(line["line_id"],zones.get(line["zone_id"]))) for line in row["evidence"]]
    result = detection.get(row["id"],{})
    reading = extract.get(row["id"],{})
    rendered.append(dict(
        id=row["id"],issue=issue,page_pdf=row["page_pdf"],truncated=row["truncated"],evidence=evidence,
        detection=result.get("reponse"),error=result.get("erreur"),extraction=reading.get("reponse"),
        multimodal=multimodal.get(row["id"],{}).get("reponse"),hierarchy=hierarchy.get(row["id"],{}).get("reponse"),revised=revised.get(row["id"],{}).get("reponse"),previous=historical.get(key[:2],[]),
        pdf="../../"+quote(path.relative_to(project).as_posix())+f"#page={number}",
        image=base64.b64encode(jpg).decode(),
    ))

template = pilot/"modele.html"
payload = json.dumps(rendered,ensure_ascii=False).replace("<","\\u003c")
output = pilot/"Sommaires EcoMedia.html"
temporary = output.with_suffix(".tmp")
temporary.write_text(template.read_text().replace("/*DATA*/ []",payload))
temporary.replace(output)
print(f"{len(rendered)} pages, {len(detection)} lignes du relais, {len(extract)} pages d'extraction, {len(revised)} reprises par folio, {len(multimodal)} reprises image et texte")
