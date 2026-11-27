"""Re-publish the spring 1974 contents from the reviewed multimodal pass."""
import json,re,sys,unicodedata
from pathlib import Path

root=Path(sys.argv[1])
d=root/"EcoMedia - sommaires et plongements"
pilot=d/"pilote-qwen"
issue=d/"numeros/1974_CoevolutionQuarterly_1"
identifier="1974_CoevolutionQuarterly_1:p003"
def find(file):
    return next(r for r in map(json.loads,(pilot/file).open()) if r["id"]==identifier)
source=find("extraction-multimodale.jsonl")
page=find("pages-folios-v2.jsonl")
refs={r["ref"]:r for r in page["evidence"]}
assert not source.get("ref_errors")
groups=[]
for entry in source["reponse"]["entries"]:
    row=dict(section=entry.get("section"),folio=entry.get("printed_page"),titles=[entry["title"]],
        authors_printed=entry.get("authors",[]),lines=[refs[r] for r in entry["evidence"]],unknown_refs=[])
    if row["folio"] is None and not row["lines"]:
        raise ValueError("Entrée sans justification")
    groups.append(row)
assert len(groups)==42 and all(r["lines"] for r in groups)
assert sum(r["folio"] is not None for r in groups)>=40
corrected=dict(document_id=page["document_id"],version_pdf=page["version_pdf"],page_pdf=3,
     answer={"rows":groups},source="pilote-qwen/extraction-multimodale.jsonl")
on_disk={}
for f in (root/"EcoMedia - OCR production/pages-ocr").glob("??????.json"):
    r=json.loads(f.read_text());header=r["page"]
    if header["document_id"]==page["document_id"] and header["version_pdf"]==page["version_pdf"]:
        on_disk[header["page_pdf"]]=r
        if len(on_disk)==header["total_pages"]:break
assert len(on_disk)==100
def fold(text):
    return "".join(c for c in unicodedata.normalize("NFKC",text.casefold()) if c.isalnum())
bodies={n:fold(" ".join(b.get("text_normalized") or "" for b in a["blocks"])) for n,a in on_disk.items() if n!=3}
anchors=[r for r in map(json.loads,(d/"concordance-folios-pdf.jsonl").open())
         if r["document_id"]==page["document_id"] and r["version_pdf"]==page["version_pdf"]]
offsets={r["page_pdf"]-r["printed_folio"] for r in anchors}
first,last=min(r["printed_folio"] for r in anchors),max(r["printed_folio"] for r in anchors)
for row in groups:
    terms=list(dict.fromkeys(fold(v) for s in row["titles"] for v in re.split(r"\s*[•▪■]\s*",s) if len(fold(v))>=8))
    matches=[(sum(t in text for t in terms),n) for n,text in bodies.items() if terms]
    matches.sort(key=lambda i:(-i[0],i[1]))
    row["page_candidates"]=[dict(page_pdf=n,titles_matched=s,method="ocr_title_match") for s,n in matches[:3] if s]
    if str(row["folio"]).isdigit():
        folio=int(row["folio"])
        if first<=folio<=last and len(offsets)==1:
            projected=folio+next(iter(offsets))
            hit=next((x for x in row["page_candidates"] if x["page_pdf"]==projected),None)
            if hit:
                hit["folio_projection"]=True
            elif projected not in (3,) and projected in on_disk:
                row["page_candidates"].append(dict(page_pdf=projected,titles_matched=0,
                    method="folio_projection_candidate"))
    row["toc_page_pdf"]=3
def save(path,text):
    tmp=path.with_suffix(".correction.tmp")
    tmp.write_text(text)
    tmp.replace(path)
save(issue/"sommaire/0003.corrige.json",json.dumps(corrected,ensure_ascii=False,indent=2))
save(issue/"sommaire-candidats.jsonl","".join(json.dumps(r,ensure_ascii=False)+"\n" for r in groups))
print(len(groups),"rangées",sum(r["folio"] is not None for r in groups),"destinations",sum(bool(r["page_candidates"]) for r in groups),"rapprochements")
for r in groups[:6]:
    print(r["folio"],r["titles"],r["page_candidates"][:2])
