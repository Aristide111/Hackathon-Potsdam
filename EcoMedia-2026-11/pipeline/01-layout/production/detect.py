"""Detect all zones for one shard. Coordinates refer to the original PDF page."""
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import sys
from time import perf_counter

import cv2
import fitz
import numpy as np
from doclayout_yolo import YOLOv10

manifest = json.loads(Path(sys.argv[1]).read_text())
corpus = Path("../pdfs_corpus")
pilot_pdfs = Path("../pilote_20261125/pdfs")
weights_path = "../pilote_20261125/model.pt"
with open(weights_path, "rb") as weights:
    model_version = hashlib.file_digest(weights, "sha256").hexdigest()
model = YOLOv10(weights_path)
failures = 0
for entry in manifest:
    position = entry.pop("position")
    pilot_copy = pilot_pdfs / (entry["version_pdf"] + ".pdf")
    pdf = pilot_copy if pilot_copy.is_file() else corpus / entry.pop("transfer_path")
    entry.pop("transfer_path", None)
    entry.pop("size_bytes")
    output = Path("results") / f"{position:06}.json"
    if output.exists():
        continue
    try:
        started = perf_counter()
        with fitz.open(pdf) as document:
            page = document[entry["page_pdf"] - 1]
            scale = fitz.Matrix(300 / 72, 300 / 72)
            raster = page.get_pixmap(matrix=scale, colorspace=fitz.csRGB, alpha=False)
            device_to_pdf = ~(page.rotation_matrix * scale)
            pixel_to_pdf = fitz.Matrix(1, 0, 0, 1, raster.x, raster.y) * device_to_pdf
            image = cv2.cvtColor(
                np.frombuffer(raster.samples, dtype=np.uint8).reshape(raster.height, raster.width, 3),
                cv2.COLOR_RGB2BGR,
            )
            rendered = perf_counter()
            result = model.predict(image, imgsz=1024, conf=0.20, device=0, half=True, verbose=False)[0]
            detections = result.boxes.data.cpu().tolist()
            zones = []
            for x1, y1, x2, y2, score, class_id in sorted(detections):
                class_id = int(class_id)
                pixel_box = [x1, y1, x2, y2]
                pdf_box = fitz.Rect(pixel_box) * pixel_to_pdf
                identity = [entry["document_id"], entry["version_pdf"], entry["page_pdf"],
                            model_version, "pilot-1", len(zones), class_id, pixel_box]
                zones.append(dict(
                    zone_id=hashlib.sha256(json.dumps(identity).encode()).hexdigest(),
                    label=result.names[class_id], class_id=class_id, score=score,
                    bbox_px=pixel_box, bbox_pdf_pt=list(pdf_box),
                    bbox_normalized=[x1/raster.width, y1/raster.height, x2/raster.width, y2/raster.height],
                ))
            record = dict(
                **entry, status="ok", width_px=raster.width, height_px=raster.height,
                dpi=300, rotation=page.rotation, cropbox=list(page.cropbox), mediabox=list(page.mediabox),
                pixel_to_pymupdf_unrotated=list(pixel_to_pdf), renderer_version=fitz.VersionBind,
                checkpoint_sha256=model_version, model_library_version=version("doclayout-yolo"),
                imgsz=1024, confidence_threshold=0.20, precision="fp16", zones=zones,
                render_seconds=rendered-started, inference_seconds=perf_counter()-rendered,
            )
            if position % 250 == 0:
                preview = result.plot(line_width=3)
                preview = cv2.resize(preview, None, fx=0.32, fy=0.32, interpolation=cv2.INTER_AREA)
                cv2.imwrite(str(output.with_suffix(".jpg")), preview)
        temporary = output.with_suffix(".tmp")
        temporary.write_text(json.dumps(record, ensure_ascii=False))
        temporary.replace(output)
        print(f"{position:03} {entry['filename']} p{entry['page_pdf']} {len(zones)} zones", flush=True)
    except Exception as error:
        failures += 1
        output.with_suffix(".error").write_text(repr(error))
        print(f"{position:03} {error!r}", flush=True)
sys.exit(bool(failures))
