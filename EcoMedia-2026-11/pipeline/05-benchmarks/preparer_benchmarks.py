"""Rebuild the tabular benchmark inputs from the two published pilots."""
import csv
import json
from pathlib import Path
import shutil

root = Path(__file__).resolve().parent
project = root.parent
pilot = project / "EcoMedia - pilote layout" / "resultats"
ocr = project / "EcoMedia - test OCR"
data = root / "donnees"
figures = root / "figures"
data.mkdir(exist_ok=True)
figures.mkdir(exist_ok=True)
def write(name, columns, rows):
    with (data/name).open("w", newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(rows)

pages = [(path, json.loads(path.read_text())) for path in sorted(pilot.glob("[0-9][0-9][0-9].json"))]
assert len(pages)==120
write("layout-par-page.csv", ["document_id","version_pdf","page_pdf","revue","zones","rendu_s","inference_s"],
      ([p["document_id"],p["version_pdf"],p["page_pdf"],p["title"],len(p["zones"]),p["render_seconds"],p["inference_seconds"]] for _,p in pages))
write("layout-zones.csv", ["zone_id","document_id","version_pdf","page_pdf","revue","classe","score"],
      ([z["zone_id"],p["document_id"],p["version_pdf"],p["page_pdf"],p["title"],z["label"],z["score"]] for _,p in pages for z in p["zones"]))
rows = [json.loads(line) for line in (ocr/"comparaison.jsonl").read_text().splitlines()]
assert len(rows)==150
write("ocr-par-zone.csv", ["zone_id","document_id","version_pdf","page_pdf","revue","classe","langue","moteur","secondes","vide","fin_reponse"],
      ([r["zone_id"],r["document_id"],r["version_pdf"],r["page_pdf"],r["title"],r["label"],r["language"],engine,v["seconds"],
        int(not v["text"].strip()),v.get("finish_reason","")] for r in rows
       for engine,v in (("Apple Vision",r["apple_vision"]),("LightOnOCR",r["lightonocr"]))))
samples=[]
for title in sorted({p["title"] for _,p in pages}):
    candidates = [(path,p) for path,p in pages if p["title"]==title and path.with_suffix(".jpg").is_file()]
    path,p=max(candidates,key=lambda item:len({z["label"] for z in item[1]["zones"]}))
    name=f"exemple-layout-{title}.jpg"
    shutil.copyfile(path.with_suffix(".jpg"),figures/name)
    samples.append([name,p["document_id"],p["version_pdf"],p["page_pdf"],path.stem])
write("sources-figures.csv", ["image","document_id","version_pdf","page_pdf","page_pilote"], samples)
