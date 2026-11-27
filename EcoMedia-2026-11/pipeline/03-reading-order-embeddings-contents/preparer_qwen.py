"""Build the five-issue Qwen contents pilot from local OCR checkpoints."""
import argparse
import json
from pathlib import Path

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("project",type=Path)
args=parser.parse_args()
root=args.project
out=root/"EcoMedia - sommaires et plongements"/"pilote-qwen"
out.mkdir(exist_ok=True)
issues={
    "1974_CoevolutionQuarterly_1.pdf",
    "1976_CoevolutionQuarterly_1.pdf",
    "1978_CoevolutionQuarterly_1.pdf",
    "1972_LaGueuleOuverte_1.pdf",
    "1975_LaGueuleOuverte_64.pdf",
}
rows=[]
for path in sorted((root/"EcoMedia - OCR production"/"pages-ocr").glob("??????.json")):
    data=json.loads(path.read_text())
    page=data["page"]
    number=page["page_pdf"]
    if page["filename"] not in issues or not (number <= 7 or number == page["total_pages"]):
        continue
    zones={z["zone_id"]:z for z in page["zones"]}
    lines=[]
    size=0
    truncated=False
    for block in sorted(data["blocks"],key=lambda b:(zones[b["zone_id"]]["bbox_normalized"][1],zones[b["zone_id"]]["bbox_normalized"][0])):
        for line in block["lines"]:
            text=line["text"].strip()
            if not text:
                continue
            if size+len(text)>6500:
                truncated=True
                break
            lines.append({"ref":f"L{len(lines)+1:03}","line_id":line["line_id"],"zone_id":block["zone_id"],
                          "type":block["label"],"text":text})
            size += len(text)
        if truncated:
            break
    rows.append(dict(id=page["filename"].removesuffix(".pdf")+f":p{number:03}",
       document_id=page["document_id"],version_pdf=page["version_pdf"],page_pdf=number,
       text=json.dumps(dict(issue=page["filename"],page_pdf=number,truncated=truncated,
                            lines=[{k:l[k] for k in ("ref","type","text")} for l in lines]),ensure_ascii=False),
       evidence=lines,truncated=truncated))
assert len({r["document_id"] for r in rows})==5, [(r["id"], r["page_pdf"]) for r in rows]
with (out/"pages.jsonl").open("w") as stream:
    for row in rows:
        stream.write(json.dumps(row,ensure_ascii=False)+"\n")
print(len(rows),"pages",sum(r["truncated"] for r in rows),"truncated")
