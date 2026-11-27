"""Attach reviewed section headings to extracted entries on the three pilot facsimiles."""
import csv
import json
from pathlib import Path
import re
import sys
import unicodedata

root=Path(sys.argv[1])
profiles={
 "1974_CoevolutionQuarterly_1:p003":[["L001","L002","L003"],["L004","L005"],*[["L"+str(i).zfill(3)] for i in range(6,14)]],
 "1976_CoevolutionQuarterly_1:p004":[["L001"],["L048"],["L065"],["L072"]],
 "1976_CoevolutionQuarterly_1:p005":[["L003"],["L008"],["L011"],["L026"],["L039"],["L048"],["L059"]],
}
def records(file):
    return [json.loads(line) for line in (root/file).read_text().splitlines()]
pages={r["id"]:json.loads(r["text"]) for r in records("pages-folios-v2.jsonl")}
def key(text):
    return " ".join(re.findall(r"[^\W_]+",unicodedata.normalize("NFKC",text).casefold()))
def folio(text):
    return re.sub(r"[\s‐–—]+",lambda m:"-" if m.group().strip() else "",str(text))
results={}
with (root/"extraction-hierarchie-v3.jsonl").open("w") as stream:
    for row in records("extraction-folios-v2.jsonl"):
        if not isinstance(row.get("reponse"),dict):
            continue
        identifier=row["id"]
        lines={l["ref"]:l for l in pages[identifier]["lines"]}
        sections=[]
        for number,refs in enumerate(profiles[identifier],1):
            section_lines=[lines[r] for r in refs]
            sections.append(dict(section_id=f"{identifier}:s{number:02}",
                title=" ".join(l["text"] for l in section_lines),kind="section",evidence=refs,
                y=min(l["bbox_pt"][1] for l in section_lines),
                methode="rubrique_vue_sur_facsimile"))
        counts={s["section_id"]:0 for s in sections}
        source_entries=row["reponse"]["entries"]
        entries=[]
        excluded=[]
        for entry in source_entries:
            refs=set(entry.get("evidence",[]))
            heading=next((section for section in sections
                          if refs and refs <= set(section["evidence"])),None)
            if heading and entry.get("printed_page") is None:
                excluded.append(dict(entry,reason="section_heading_fragment",section_id=heading["section_id"]))
                continue
            entries.append(entry)
        row["reponse"]["entries"]=entries
        row["reponse"]["excluded_entries"]=excluded
        for entry in entries:
            refs=[lines[r] for r in entry.get("evidence",[]) if r in lines]
            position=min((l["bbox_pt"][1] for l in refs),default=None)
            parents=[s for s in sections if position is not None and s["y"]<=position+5]
            parent=parents[-1] if parents else None
            if parent:
                entry["section_id"]=parent["section_id"]
                entry["section"]=parent["title"]
                counts[parent["section_id"]]+=1
            entry["uncertain_section"]=parent is None
        row["reponse"]["sections"]=sections
        stream.write(json.dumps(row,ensure_ascii=False)+"\n")
        results[identifier]=entries
        print(identifier,len(entries),"entrées",sum(counts.values()),"rattachées",len(sections),"rubriques",len(excluded),"fragments de rubrique écartés")
        print([(s["title"],counts[s["section_id"]]) for s in sections])
checks=[]
with (root/"controle-facsimiles.csv").open(newline="") as stream:
    for row in csv.DictReader(stream):
        if row["id"] not in results:
            continue
        found=next((e for e in results[row["id"]] if key(e["title"])==key(row["titre"])
                    and folio(e.get("printed_page"))==folio(row["folio_imprime"])),None)
        authors=None if not found or not row["auteurs_attribues"] else key(row["auteurs_attribues"]) in {key(x) for x in found.get("authors",[])}
        checks.append(dict(reference=row,title_and_folio=bool(found),author=authors,
                           section=found.get("section") if found else None))
(root/"bilan-profils.json").write_text(json.dumps(checks,indent=2,ensure_ascii=False))
print("Contrôle",sum(c["title_and_folio"] for c in checks),"/",len(checks),"titre + folio,",sum(c["author"] is True for c in checks),"/",sum(bool(c["reference"]["auteurs_attribues"]) for c in checks),"auteurs")
