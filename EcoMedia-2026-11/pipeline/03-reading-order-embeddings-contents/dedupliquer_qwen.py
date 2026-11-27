"""Preserve one representative per OCR line duplicated by overlapping layout zones."""
from collections import defaultdict
import json
from pathlib import Path
import sys
import unicodedata

pilot = Path(sys.argv[1]).resolve()
pages = [json.loads(line) for line in (pilot/"pages.jsonl").read_text().splitlines()]
expected = {(r["document_id"],r["version_pdf"],r["page_pdf"]) for r in pages}
boxes = {}
for path in (pilot.parents[1]/"EcoMedia - OCR production/pages-ocr").glob("??????.json"):
    row = json.loads(path.read_text())
    page = row["page"]
    if (page["document_id"],page["version_pdf"],page["page_pdf"]) in expected:
        for block in row["blocks"]:
            for line in block["lines"]:
                boxes[line["line_id"]] = line["bbox_pdf_pt"]

def area(box):
    return max(0,box[2]-box[0])*max(0,box[3]-box[1])
def overlap(a,b):
    if not a or not b:
        return 0
    inter = area([max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])])
    return inter/(area(a)+area(b)-inter) if inter else 0

output = pilot/"pages-sans-doublons.jsonl"
counts = []
with output.open("w") as stream:
    for page in pages:
        by_text = defaultdict(list)
        unique = []
        aliases = {}
        for line in page["evidence"]:
            key = " ".join(unicodedata.normalize("NFKC",line["text"]).casefold().split())
            match = next((p for p in by_text[key] if p["zone_id"]!=line["zone_id"] and
                          overlap(boxes.get(line["line_id"]),boxes.get(p["line_id"]))>=.70),None)
            if match:
                aliases[line["ref"]]=match["ref"]
            else:
                by_text[key].append(line)
                unique.append(line)
        payload = json.loads(page["text"])
        payload["lines"] = [{k:line[k] for k in ("ref","type","text")} for line in unique]
        result = dict(page,text=json.dumps(payload,ensure_ascii=False),line_aliases=aliases)
        stream.write(json.dumps(result,ensure_ascii=False)+"\n")
        if aliases:
            counts.append((page["id"],len(aliases),len(page["evidence"]),len(unique)))
print("Alias",sum(x[1] for x in counts),"sur",len(counts),"pages")
for row in sorted(counts,key=lambda r:-r[1])[:5]:print(row)
