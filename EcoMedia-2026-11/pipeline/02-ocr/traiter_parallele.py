"""Recognize local layout pages and export interoperable UTF-8 pivots."""
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
import argparse
import multiprocessing
import hashlib
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time
import unicodedata

import fitz

root = Path(__file__).resolve().parent
project = root.parent
layouts = project / "EcoMedia - layout corpus" / "resultats"
pdfs = project / "corpus" / "pdfs"
output = root / "pages-ocr"
output.mkdir(exist_ok=True)
languages = {"LaGueuleOuverte": "fr-FR", "Wechselwirkung": "de-DE"}
text_types = {"title", "plain text", "figure_caption", "table", "table_caption",
              "table_footnote", "formula_caption", "abandon"}
config = "apple-vision-accurate-correction-300dpi-v1"
hashes = {}

def normalize(lines):
    pieces = []
    spans = []
    joins = []
    words = {w.casefold() for line in lines for w in re.findall(r"[^\W\d_]+", line["text"])}
    heights = [abs(l["bbox_crop_px"][3] - l["bbox_crop_px"][1]) for l in lines]
    typical = statistics.median(heights) if heights else 0
    position = 0
    previous = None
    for line in lines:
        text = unicodedata.normalize("NFC", line["text"]).strip()
        if not text:
            continue
        separator = " " if previous else ""
        if previous:
            gap = line["bbox_crop_px"][1] - previous["bbox_crop_px"][3]
            if gap > typical * 1.1:
                separator = "\n\n"
            left = re.search(r"([^\W\d_]+)([-‐\u00ad])$", pieces[-1])
            right = re.match(r"([^\W\d_]+)", text)
            if left and right and right[1][0].islower() and separator == " ":
                candidate = (left[1] + right[1]).casefold()
                resolved = left[2] == "\u00ad" or candidate in words
                joins.append(dict(offset=position-1, candidate=candidate,
                                  decision="remove_hyphen" if resolved else "preserve_hyphen_review"))
                if resolved:
                    pieces[-1] = pieces[-1][:-1]
                    spans[-1]["end"] -= 1
                    position -= 1
                separator = ""
        pieces.extend([separator, text])
        position += len(separator)
        spans.append(dict(line_id=line["line_id"], start=position, end=position+len(text)))
        position += len(text)
        previous = line
    return "".join(pieces), spans, joins

def save(path, records):
    temp = path.with_suffix(".tmp")
    with temp.open("w") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    temp.replace(path)

def correct_pdf(data):
    path = pdfs / data["title"] / data["filename"]
    stamp = path.stat().st_mtime_ns
    if hashes.get(path, (None,))[0] != stamp:
        with path.open("rb") as stream:
            hashes[path] = (stamp, hashlib.file_digest(stream, "sha256").hexdigest())
    if hashes[path][1] != data["version_pdf"]:
        raise ValueError(f"PDF SHA-256 différent pour {path.name}")
    return path

def run_vision(temporary, items, batch_timeout=180, item_timeout=30):
    (temporary / "manifest.json").write_text(json.dumps(items))
    try:
        result = subprocess.run([str(root / "vision")], cwd=temporary, check=True,
                                capture_output=True, text=True, timeout=batch_timeout)
        return {r["zone_id"]: r for r in map(json.loads, result.stdout.splitlines())}
    except subprocess.TimeoutExpired:
        print(f"AVERTISSEMENT timeout Apple Vision ({batch_timeout}s) sur lot de {len(items)} zones, reprise zone par zone",
              file=sys.stderr, flush=True)
        observed = {}
        for item in items:
            (temporary / "manifest.json").write_text(json.dumps([item]))
            try:
                res = subprocess.run([str(root / "vision")], cwd=temporary, check=True,
                                     capture_output=True, text=True, timeout=item_timeout)
                for line in res.stdout.splitlines():
                    row = json.loads(line)
                    observed[row["zone_id"]] = row
            except subprocess.TimeoutExpired:
                print(f"ERREUR timeout Apple Vision ({item_timeout}s) sur zone {item['zone_id']}",
                      file=sys.stderr, flush=True)
                observed[item["zone_id"]] = {"zone_id": item["zone_id"], "error": f"timeout ({item_timeout}s)"}
            except Exception as err:
                observed[item["zone_id"]] = {"zone_id": item["zone_id"], "error": str(err)}
        return observed

def batch(paths):
    records, items, errors = {}, [], {}
    with tempfile.TemporaryDirectory(prefix="ecomedia-ocr-") as directory:
        temporary = Path(directory)
        for path in paths:
            try:
                data = json.loads(path.read_text())
                local = []
                lang = languages.get(data["title"], "en-US")
                with fitz.open(correct_pdf(data)) as pdf:
                    page = pdf[data["page_pdf"]-1]
                    scale = fitz.Matrix(300/72, 300/72)
                    for zone in data["zones"]:
                        if zone["label"] not in text_types:
                            continue
                        rect = fitz.Rect(zone["bbox_pdf_pt"]) * page.rotation_matrix
                        rect = fitz.Rect(rect.x0-2, rect.y0-2, rect.x1+2, rect.y1+2) & page.rect
                        if rect.is_empty:
                            continue
                        raster = page.get_pixmap(matrix=scale, clip=rect, colorspace=fitz.csRGB)
                        crop = f"{zone['zone_id']}.png"
                        raster.save(temporary / crop)
                        transform = fitz.Matrix(1,0,0,1,raster.x,raster.y) * ~(page.rotation_matrix*scale)
                        local.append(dict(zone_id=zone["zone_id"], crop=crop, language=lang,
                                          width=raster.width, height=raster.height, crop_to_pdf=list(transform)))
                records[path] = (data, local)
                items.extend(local)
            except Exception as error:
                errors[path] = str(error)
        if items:
            observed = run_vision(temporary, items)
            if len(observed) != len(items) or all("error" in row for row in observed.values()):
                raise RuntimeError(f"Apple Vision indisponible. {next(iter(observed.values()), {})}")
        else:
            observed = {}
        for path, (data, local) in records.items():
            blocks = []
            zones = {z["zone_id"]: z for z in data["zones"]}
            for crop in local:
                zone = zones[crop["zone_id"]]
                reading = observed[crop["zone_id"]]
                matrix = fitz.Matrix(*crop["crop_to_pdf"])
                lines = []
                for index, line in enumerate(reading.get("lines", [])):
                    x0,y0,x1,y1 = line["bbox_vision"]
                    w,h = crop["width"],crop["height"]
                    box = fitz.Rect(x0*w,(1-y1)*h,x1*w,(1-y0)*h)
                    lines.append(dict(**line, line_id=f"{zone['zone_id']}:{config}:{index}",
                                      bbox_crop_px=list(box), bbox_pdf_pt=list(box*matrix)))
                normalized, spans, joins = normalize(lines)
                block = dict(ocr_id=f"{zone['zone_id']}:{config}", zone_id=zone["zone_id"], label=zone["label"],
                             language=crop["language"], engine="Apple Vision", settings=config,
                             revision=reading.get("revision"), seconds=reading.get("seconds"),
                             status="error" if "error" in reading else "ok" if normalized else "empty",
                             error=reading.get("error"), text_raw=reading.get("text"), text_normalized=normalized,
                             source_spans=spans, joins=joins, lines=lines,
                             crop_geometry={k:crop[k] for k in ("width","height","crop_to_pdf")})
                blocks.append(block)
            save(output/path.name, [dict(page=data, blocks=blocks)])
            print(path.stem, data["filename"], data["page_pdf"], len(blocks), flush=True)
        for path,error in errors.items():
            print(f"ERREUR {path.name} {error}", file=sys.stderr, flush=True)
        return len(records), len(errors)

def export():
    generation = root / "pivots"
    generation.mkdir(exist_ok=True)
    names = ("documents", "pages", "zones", "blocs_ocr", "lignes_ocr")
    temporary = {name:(generation/f"{name}.jsonl.tmp").open("w") for name in names}
    counts = Counter()
    documents = set()
    def write(name,row):
        temporary[name].write(json.dumps(row,ensure_ascii=False)+"\n")
        counts[name]+=1
    try:
        for path in sorted(output.glob("??????.json")):
            data = json.loads(path.read_text())
            page = data["page"]
            ref = {k:page[k] for k in ("document_id","version_pdf","page_pdf")}
            identity = (ref["document_id"], ref["version_pdf"])
            if identity not in documents:
                documents.add(identity)
                write("documents", {k:page[k] for k in ("document_id","version_pdf","title","filename","total_pages")})
            write("pages", dict(page, zones_count=len(page["zones"])) | {"zones":None})
            for zone in page["zones"]:
                write("zones", dict(**ref, **zone))
            for block in data["blocks"]:
                lines = block.pop("lines")
                write("blocs_ocr", dict(**ref, **block))
                for line in lines:
                    write("lignes_ocr", dict(**ref, ocr_id=block["ocr_id"], zone_id=block["zone_id"], **line))
    finally:
        for stream in temporary.values():
            stream.close()
    for name in names:
        (generation/f"{name}.jsonl.tmp").replace(generation/f"{name}.jsonl")
    save(generation/"manifest.jsonl", [dict(schema="ecomedia-ocr-1", config=config, counts=dict(counts))])
    print("Pivots actualisés", dict(counts), flush=True)

def pending():
    return [p for p in sorted(layouts.glob("??????.json")) if p.stem.isascii() and p.stem.isdecimal()
            and not (output/p.name).exists()]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    if args.export:
        export()
        return
    if args.workers < 1:
        parser.error("--workers doit être positif")
    initial = pending()
    print(f"{len(initial)} nouvelles pages locales | {args.workers} workers | publication centrale", flush=True)
    attempted = set()
    last_export = 0
    completed = 0
    started = time.monotonic()
    with ProcessPoolExecutor(max_workers=args.workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        while queue := [path for path in pending() if path not in attempted]:
            chunks = iter(queue[i:i+12] for i in range(0,len(queue),12))
            running = {}
            def fill():
                while len(running) < args.workers:
                    paths = next(chunks, None)
                    if paths is None:
                        return
                    attempted.update(paths)
                    running[pool.submit(batch,paths)] = paths
            fill()
            while running:
                done,_ = wait(running, return_when=FIRST_COMPLETED)
                for task in done:
                    paths = running.pop(task)
                    try:
                        success,errors=task.result()
                        completed += success
                        if errors:
                            print(f"{errors} pages en erreur dans le lot {paths[0].stem}",flush=True)
                    except Exception as error:
                        print(f"ERREUR lot {paths[0].stem} à {paths[-1].stem}: {error}",file=sys.stderr,flush=True)
                fill()
                if completed-last_export >= 120 or (completed and not last_export):
                    export()
                    last_export=completed
                    speed=60*completed/max(1,time.monotonic()-started)
                    print(f"Débit session : {speed:.1f} pages/min | {completed} nouvelles pages",flush=True)
    export()

if __name__ == "__main__":
    main()
