"""Join historic illustration records to the versioned production document inventory."""
import argparse
import csv
import json
from pathlib import Path
import unicodedata

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("metadata", type=Path)
parser.add_argument("manifests", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
def nfc(value):
    return unicodedata.normalize("NFC", value)
inventory = {}
for path in sorted(args.manifests.glob("*.json")):
    for row in json.loads(path.read_text()):
        key = nfc(row["filename"])
        identity = tuple(row[name] for name in ("document_id", "version_pdf", "total_pages"))
        if key in inventory and inventory[key] != identity:
            raise ValueError(f"Nom de PDF ambigu : {key}")
        inventory[key] = identity
if not inventory:
    raise ValueError("Inventaire de PDF vide")
ids, pages, documents = set(), set(), set()
temporary = args.output.with_suffix(".tmp")
with args.metadata.open(newline="") as source, temporary.open("w", encoding="utf-8") as target:
    for row in csv.DictReader(source):
        image_id = row["id"]
        document_id, version, count = inventory[nfc(row["source_pdf"])]
        page = int(row["page_number"])
        if int(row["total_pages"]) != count or not 1 <= page <= count or image_id in ids:
            raise ValueError(f"Notice incohérente : {image_id}")
        ids.add(image_id)
        documents.add((document_id, version))
        pages.add((document_id, version, page))
        coords = ("x1", "y1", "x2", "y2")
        caption = [row[f"caption_bbox_{coord}"] for coord in coords]
        record = dict(
            illustration_id=image_id, document_id=document_id, version_pdf=version, page_pdf=page,
            source_pdf_name=row["source_pdf"], image_filename=row["output_image"],
            geometry_basis="historic_page_raster", dpi=int(row["dpi"]),
            page_width_px=int(row["page_width_px"]),page_height_px=int(row["page_height_px"]),
            bbox_px=[float(row[f"bbox_{coord}"]) for coord in coords],
            bbox_normalized=[float(row[f"illust_{coord}_ratio"]) for coord in coords],
            label=row["detection_label"], score=float(row["detection_score"]),
            caption_bbox_px=list(map(float,caption)) if all(caption) else None,
            caption_text=row["caption_text"] or None,
        )
        target.write(json.dumps(record,ensure_ascii=False)+"\n")
temporary.replace(args.output)
print(f"{len(ids)} illustrations, {len(pages)} pages PDF, {len(documents)} versions de PDF")
