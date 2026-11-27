"""Supply page-specific folio direction and geometric evidence for the three reviewed pages."""
import json,re,sys
from pathlib import Path
root=Path(sys.argv[1])
project=root.parents[1]
wanted={"1974_CoevolutionQuarterly_1:p003":"trailing",
        "1976_CoevolutionQuarterly_1:p004":"leading",
        "1976_CoevolutionQuarterly_1:p005":"leading"}
rows={r["id"]:r for r in map(json.loads,(root/"pages-sans-doublons.jsonl").open()) if r["id"] in wanted}
keys={(r["document_id"],r["version_pdf"],r["page_pdf"]):r["id"] for r in rows.values()}
geometry={}
for path in (project/"EcoMedia - OCR production/pages-ocr").glob("??????.json"):
    data=json.loads(path.read_text())
    page=data["page"]
    key=(page["document_id"],page["version_pdf"],page["page_pdf"])
    if key in keys:
        geometry[keys[key]]={l["line_id"]:l["bbox_pdf_pt"] for b in data["blocks"] for l in b["lines"]}
        if len(geometry)==len(keys):
            break
with (root/"pages-folios-v2.jsonl").open("w") as stream:
    for identifier, row in rows.items():
        data=json.loads(row["text"])
        by_ref={e["ref"]:e for e in row["evidence"]}
        for line in data["lines"]:
            line["bbox_pt"]=[round(x,1) for x in geometry[identifier][by_ref[line["ref"]]["line_id"]]]
        data["folio_position"]=wanted[identifier]
        if wanted[identifier]=="leading":
            lines=data.pop("lines")
            numbers=[l for l in lines if re.fullmatch(r"\d{1,3}(?:\s*[-–]\s*\d{1,3})?",l["text"])]
            left=min((l["bbox_pt"][0] for l in numbers),default=0)
            numbers=[l for l in numbers if l["bbox_pt"][0]<left+32]
            number_refs={l["ref"] for l in numbers}
            def center(l):
                _,top,_,bottom=l["bbox_pt"]
                return (top+bottom)/2
            right=sorted((l for l in lines if l["ref"] not in number_refs),key=lambda l:(center(l),l["bbox_pt"][0]))
            data["lines"]=sorted(lines,key=lambda l:(center(l),l["bbox_pt"][0]))
            data["row_hints"]=[]
            for l in sorted(numbers,key=center):
                _,top,xmax,bottom=l["bbox_pt"]
                nearby=[r["ref"] for r in right if r["bbox_pt"][0]>=xmax-2
                        and abs(center(r)-center(l))<=max(3,(bottom-top)*.65)]
                data["row_hints"].append(dict(folio_ref=l["ref"],value=l["text"],title_refs=nearby))
        row["text"]=json.dumps(data,ensure_ascii=False)
        stream.write(json.dumps(row,ensure_ascii=False)+"\n")
        print(identifier,wanted[identifier],len(data.get("row_hints",[])))
