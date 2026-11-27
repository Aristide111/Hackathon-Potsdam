"""Resolve Qwen evidence to the OCR pivots and preserve candidate status."""
from collections import Counter
import json
from pathlib import Path
import sys

root=Path(sys.argv[1])
def read(name):
    return [json.loads(x) for x in (root/name).read_text().splitlines()]
pages={r["id"]:r for r in read("pages.jsonl")}
def options(row, refs):
    valid={x["ref"]:x for x in row["evidence"]}
    if not isinstance(refs,list):
        return [],["invalid_evidence_field"]
    located=[valid[r] for r in refs if isinstance(r,str) and r in valid]
    invalid=[r for r in refs if not isinstance(r,str) or r not in valid]
    return located,invalid
def prepare(filename, output, extraction=False):
    if not (root/filename).is_file():
        return []
    records=[]
    for result in read(filename):
        page=pages[result["id"]]
        answer=result.get("reponse")
        if not isinstance(answer,dict):
            records.append(dict(id=result["id"],status="invalid_json"))
            continue
        items=answer.get("entries",[]) if extraction else [answer]
        if not isinstance(items,list):
            records.append(dict(id=result["id"],status="invalid_entries"))
            continue
        for index,item in enumerate(items,1):
            if not isinstance(item,dict):
                records.append(dict(id=result["id"],status="invalid_entry"))
                continue
            lines,invalid=options(page,item.get("evidence",[]))
            flags=[]
            if invalid:
                flags.append("unknown_evidence_ids")
            if not lines and (extraction or item.get("decision") in {"contents","partial_contents"}):
                flags.append("missing_evidence")
            if page["truncated"]:
                flags.append("partial_input")
            records.append(dict(id=result["id"],source_position=index,document_id=page["document_id"],
                                version_pdf=page["version_pdf"],page_pdf=page["page_pdf"],
                                status="candidate",model=result.get("modele"),answer=item,source_lines=lines,
                                invalid_refs=invalid,flags=flags))
    with (root/output).open("w") as stream:
        for record in records:
            stream.write(json.dumps(record,ensure_ascii=False)+"\n")
    return records
d=prepare("detection.jsonl","detection-verifiee.jsonl")
e=prepare("extraction.jsonl","entrees-candidates.jsonl",True)
print("Décisions", Counter(r.get("answer",{}).get("decision",r["status"]) for r in d))
print("Signalements détection", Counter(flag for r in d for flag in r.get("flags",[])))
print("Entrées",len(e),"sur",len({r["id"] for r in e}),"pages")
print("Signalements extraction",Counter(flag for r in e for flag in r.get("flags",[])))
