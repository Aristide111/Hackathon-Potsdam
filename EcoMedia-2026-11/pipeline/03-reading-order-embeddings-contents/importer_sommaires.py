"""Preserve local TOC entries and propose title anchors from available OCR."""
import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import unicodedata

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("project", type=Path)
parser.add_argument("manifests", type=Path)
args = parser.parse_args()
archive = args.project / "corpus/toc_mistral"
ocr = args.project / "EcoMedia - OCR production/pages-ocr"
dest = args.project / "EcoMedia - sommaires et plongements"
files = sorted(archive.rglob("*CoevolutionQuarterly*.json"))
inputs = {file.stem + ".pdf" for file in files}
inventory = {}
for path in sorted(args.manifests.glob("*.json")):
    for row in json.loads(path.read_text()):
        if row["filename"] in inputs:
            inventory[row["filename"]] = row

def normalized(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.findall(r"[^\W_]+", text))

titles = defaultdict(list)
coverage = Counter()
for path in sorted(ocr.glob("??????.json")):
    data = json.loads(path.read_text())
    page = data["page"]
    filename = page["filename"]
    if filename not in inventory or inventory[filename]["version_pdf"] != page["version_pdf"]:
        continue
    coverage[filename] += 1
    for block in data["blocks"]:
        text = block.get("text_normalized") or ""
        if block["label"] == "title" and len(normalized(text)) >= 8:
            titles[filename].append((page["page_pdf"], block["zone_id"], text, normalized(text)))

issues = []
entries = []
for file in files:
    data = json.loads(file.read_text())
    filename = file.stem + ".pdf"
    doc = inventory[filename]
    ref = {k:doc[k] for k in ("document_id","version_pdf")}
    source = file.relative_to(args.project).as_posix()
    text_source = file.with_name(file.stem + "_ocr_toc.md")
    toc_pages = [int(x) for x in re.findall(r"^--- Page (\d+) ---",text_source.read_text(),re.M)]
    exact_count = suggested_count = conflicts = 0
    for index, item in enumerate(data["articles"],1):
        lookup = normalized(item["titre"])
        suggested = []
        for page, zone, text, key in titles[filename]:
            if page in toc_pages:
                continue
            similarity = SequenceMatcher(None,lookup,key,autojunk=False).ratio()
            if key == lookup or (len(lookup.split())>=3 and similarity >= .75):
                suggested.append(dict(page_pdf=page,zone_id=zone,ocr_title=text,similarity=round(similarity,3),
                                      method="exact_normalized" if key==lookup else "text_similarity"))
        suggested.sort(key=lambda hit:(-hit["similarity"],hit["page_pdf"]))
        flags = []
        start,end = item.get("page_debut"),item.get("page_fin")
        if isinstance(start,int) and start <= 0:
            flags.append("nonpositive_reported_start")
        if isinstance(start,int) and isinstance(end,int) and end < start:
            flags.append("reported_end_before_start")
        exact_count += any(hit["method"]=="exact_normalized" for hit in suggested)
        suggested_count += bool(suggested)
        conflicts += bool(flags)
        entry_id=hashlib.sha256(f"{ref['document_id']}|{ref['version_pdf']}|{source}|{index}".encode()).hexdigest()
        entries.append(dict(**ref, entry_id=entry_id, source=source, source_position=index, toc_page_pdf=toc_pages,
                            title=item["titre"],authors=item.get("auteurs",[]),section=item.get("categorie"),
                            start_as_reported=start,end_as_reported=end,reported_pagination_status="unverified",
                            flags=flags, title_candidates=suggested[:3],status="candidate"))
    issues.append(dict(**ref,filename=filename, date_as_reported=data["date"],source=source,toc_page_pdf=toc_pages,
                       total_pages=doc["total_pages"],ocr_pages=coverage[filename], entries=len(data["articles"]),
                       entries_with_title_candidates=suggested_count, exact_title_candidates=exact_count, flagged_entries=conflicts))

def write(name, rows):
    target=dest/name
    temporary=target.with_suffix(".tmp")
    with temporary.open("w",encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row,ensure_ascii=False)+"\n")
    temporary.replace(target)

write("sommaires-numeros.jsonl",issues)
write("sommaires-entrees.jsonl",entries)
for i in issues:
    print(i)
