"""Export versioned retrieval units and candidate tables of contents from OCR checkpoints."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import unicodedata

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("checkpoints", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--validated-order", type=Path, help="JSONL of reviewed page reading orders")
parser.add_argument("--limit", type=int, help="Sample at most this many pages across active issues")
args = parser.parse_args()
args.output.mkdir(parents=True, exist_ok=True)
legacy = defaultdict(list)
archive = args.checkpoints.resolve().parents[1] / "corpus" / "toc_mistral"
for path in sorted(archive.rglob("*_ocr_toc.md")):
    issue = path.name.removesuffix("_ocr_toc.md") + ".pdf"
    for number in re.findall(r"^--- Page (\d+) ---", path.read_text(), re.M):
        legacy[issue].append((int(number), path.relative_to(archive).as_posix()))


def write(name, rows):
    target = args.output / name
    temp = target.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    temp.replace(target)

reviewed = {}
if args.validated_order:
    for row in map(json.loads, args.validated_order.read_text().splitlines()):
        reviewed[(row["document_id"], row["version_pdf"], row["page_pdf"])] = row["zone_ids"]

headings = re.compile(r"^\s*(sommaire|au sommaire|dans ce num[eé]ro|inhaltsverzeichnis|inhalt|in diesem heft|table of contents|contents|in this issue)\s*(?:$|[:.·|])", re.I)
page_numbers = re.compile(r"(?:\.{2,}|\s{2,}|\b[pP]\.?\s+)\d{1,4}\s*$")
groups = defaultdict(list)
for path in sorted(args.checkpoints.glob("??????.json")):
    if path.stem.isascii() and path.stem.isdecimal():
        row = json.loads(path.read_text())
        page = row["page"]
        groups[(page["document_id"], page["version_pdf"])].append((page["page_pdf"], path))

def split_text(text, limit=1800):
    start = 0
    while start < len(text):
        end = min(len(text), start+limit)
        if end < len(text):
            boundary = text.rfind(" ", start+limit//2, end)
            if boundary > start:
                end = boundary
        chunk = text[start:end]
        if chunk.strip():
            yield start,end,chunk
        start = end

units = []
candidates = []
coverage = []
for (document_id, version), files in sorted(groups.items()):
    rows = [json.loads(path.read_text()) for _, path in sorted(files)]
    coverage.append(dict(document_id=document_id, version_pdf=version,
                         total_pages=rows[0]["page"]["total_pages"],
                         ocr_pages=[r["page"]["page_pdf"] for r in rows]))
    for row in rows:
        number = row["page"]["page_pdf"]
        anchor = dict(document_id=document_id, version_pdf=version, page_pdf=number)
        matches = []
        numeric = 0
        for block in row["blocks"]:
            text = block.get("text_normalized") or ""
            if not text:
                continue
            for line in block.get("lines", []):
                content = line["text"]
                if headings.search(content) and len(content) <= 120:
                    matches.append(dict(zone_id=block["zone_id"], line_id=line["line_id"], cue=content))
                numeric += bool(page_numbers.search(content))
        legacy_sources = [source for page_number, source in legacy[row["page"]["filename"]] if page_number == number]
        if legacy_sources or matches or (number <= 10 and numeric >= 3):
            candidates.append(dict(**anchor, status="candidate", matches=matches, numeric_lines=numeric,
                                   reason="previous_toc_ocr" if legacy_sources else "ocr_heading" if matches else "early_numeric_lines",
                                   prior_sources=legacy_sources))
    selected = rows
    if args.limit:
        quota = max(1,args.limit//len(groups))
        selected = rows if len(rows) <= quota else [rows[round(i*(len(rows)-1)/max(1,quota-1))] for i in range(quota)]
    for row in selected:
        page = row["page"]
        anchor = {k:page[k] for k in ("document_id","version_pdf","page_pdf")}
        blocks = {b["zone_id"]: b for b in row["blocks"] if b["status"]=="ok"
                  and b["label"] in ("title","plain text","figure_caption","table_caption","table_footnote")
                  and b["text_normalized"].strip()}
        def unit(level, text, sources, language):
            identity = json.dumps([level,anchor,sources,text],sort_keys=True,ensure_ascii=False)
            key = hashlib.sha256(identity.encode()).hexdigest()
            units.append(dict(id=key, texte=text, level=level, language=language, **anchor, sources=sources))
        for zone_id, block in blocks.items():
            text = unicodedata.normalize("NFC", block["text_normalized"])
            for start,end,chunk in split_text(text):
                spans = [s for s in block["source_spans"] if s["start"] < end and start < s["end"]]
                unit("block", chunk, [dict(zone_id=zone_id, ocr_id=block["ocr_id"], start=start,end=end,
                                           line_ids=[s["line_id"] for s in spans])], block["language"])
        order = reviewed.get((document_id,version,anchor["page_pdf"]))
        if order:
            if len(set(order)) != len(order) or not set(order) <= blocks.keys():
                raise ValueError(f"Invalid reviewed reading order: {anchor}")
            joined = []
            segments = []
            cursor = 0
            for zone in order:
                block = blocks[zone]
                text = block["text_normalized"]
                segments.append((cursor,cursor+len(text),block))
                joined.append(text)
                cursor += len(text)+2
            for start,end,chunk in split_text("\n\n".join(joined)):
                sources=[]
                for left,right,block in segments:
                    if left < end and right > start:
                        lo,hi=max(start,left)-left,min(end,right)-left
                        sources.append(dict(zone_id=block["zone_id"], ocr_id=block["ocr_id"], start=lo,end=hi,
                            line_ids=[s["line_id"] for s in block["source_spans"] if s["start"]<hi and lo<s["end"]]))
                unit("page",chunk,sources,blocks[order[0]]["language"])

write("unites.jsonl",units)
write("sommaires-candidats.jsonl",candidates)
write("couverture.jsonl",coverage)
print(f"{len(units)} unités, {len(candidates)} pages candidates, {len(groups)} versions PDF")
