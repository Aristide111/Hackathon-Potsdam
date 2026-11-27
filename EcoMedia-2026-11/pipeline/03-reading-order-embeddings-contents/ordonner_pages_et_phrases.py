"""Production exporter for Phase 1 (rule-aware XY-Cut ordered pages, deduped boxes, separated captions)
and Phase 2 (corpus-wide hyphen resolution + SaT sat-3l-sm ONNX multilingual sentence segmentation).
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import time
import unicodedata

import fitz
import numpy as np

FLOW_LABELS = {"title", "plain text"}
CAPTION_LABELS = {"figure_caption", "table_caption", "table_footnote"}
WORD_RE = re.compile(r"[^\W\d_]{4,}")


def dedup_nested(zones, threshold=0.85):
    areas = [max(1.0, (z["box"][2] - z["box"][0]) * (z["box"][3] - z["box"][1])) for z in zones]
    order = sorted(range(len(zones)), key=lambda i: -areas[i])
    kept = []
    for i in order:
        bi = zones[i]["box"]
        contained = False
        for j in kept:
            bj = zones[j]["box"]
            ix0, iy0 = max(bi[0], bj[0]), max(bi[1], bj[1])
            ix1, iy1 = min(bi[2], bj[2]), min(bi[3], bj[3])
            if ix1 > ix0 and iy1 > iy0 and (ix1 - ix0) * (iy1 - iy0) / areas[i] >= threshold:
                contained = True
                break
        if not contained:
            kept.append(i)
    return [zones[i] for i in kept]


def detect_separators(pix, mask_boxes_px=()):
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    gray = (arr.mean(axis=2) if pix.n >= 3 else arr[:, :, 0]).copy()
    H, W = gray.shape
    for x0, y0, x1, y1 in mask_boxes_px:
        gray[max(0, y0):min(H, y1), max(0, x0):min(W, x1)] = 255
    dark = gray < 140

    h_ys = []
    band_dark = dark[:-2] | dark[1:-1] | dark[2:]
    cand_y = np.where(band_dark.mean(axis=1) > 0.35)[0]
    if len(cand_y):
        clusters, cur = [], [cand_y[0]]
        for y in cand_y[1:]:
            if y <= cur[-1] + 5:
                cur.append(y)
            else:
                clusters.append(cur)
                cur = [y]
        clusters.append(cur)
        for c in clusters:
            if len(c) <= 8:
                y0_c, y1_c = int(c[0]), int(c[-1])
                ym = float(np.mean(c))
                if 0.06 * H < ym < 0.94 * H:
                    above = dark[max(0, y0_c - 6):max(0, y0_c - 1), :].mean() if y0_c >= 6 else 1.0
                    below = dark[min(H, y1_c + 2):min(H, y1_c + 7), :].mean() if y1_c + 7 <= H else 1.0
                    if above > 0.08 or below > 0.08:
                        continue
                    row_slice = dark[max(0, int(ym) - 2):min(H, int(ym) + 3), :].any(axis=0)
                    padded = np.concatenate(([False], row_slice, [False]))
                    diff = np.diff(padded.astype(np.int8))
                    starts, ends = np.where(diff == 1)[0], np.where(diff == -1)[0]
                    if len(starts) and int((ends - starts).max()) >= 0.35 * W:
                        h_ys.append(ym / H)

    v_xs = []
    col_band = dark[:, :-2] | dark[:, 1:-1] | dark[:, 2:]
    cand_x = np.where(col_band.mean(axis=0) > 0.30)[0]
    if len(cand_x):
        clusters, cur = [], [cand_x[0]]
        for x in cand_x[1:]:
            if x <= cur[-1] + 5:
                cur.append(x)
            else:
                clusters.append(cur)
                cur = [x]
        clusters.append(cur)
        for c in clusters:
            if len(c) <= 8:
                x0_c, x1_c = int(c[0]), int(c[-1])
                xm = float(np.mean(c))
                if 0.08 * W < xm < 0.92 * W:
                    left = dark[:, max(0, x0_c - 6):max(0, x0_c - 1)].mean() if x0_c >= 6 else 1.0
                    right = dark[:, min(W, x1_c + 2):min(W, x1_c + 7)].mean() if x1_c + 7 <= W else 1.0
                    if left > 0.08 or right > 0.08:
                        continue
                    col_slice = dark[:, max(0, int(xm) - 2):min(W, int(xm) + 3)].any(axis=1)
                    padded = np.concatenate(([False], col_slice, [False]))
                    diff = np.diff(padded.astype(np.int8))
                    starts, ends = np.where(diff == 1)[0], np.where(diff == -1)[0]
                    if len(starts) and int((ends - starts).max()) >= 0.30 * H:
                        v_xs.append(xm / W)

    return h_ys, v_xs


def xycut_with_rules(zones, h_rules_pt, v_rules_pt, depth=0):
    if len(zones) <= 1 or depth > 12:
        return sorted(zones, key=lambda z: (z["box"][1], z["box"][0]))
    y_min = min(z["box"][1] for z in zones)
    y_max = max(z["box"][3] for z in zones)
    x_min = min(z["box"][0] for z in zones)
    x_max = max(z["box"][2] for z in zones)
    region_w = max(1.0, x_max - x_min)

    active_h = sorted(y for y in h_rules_pt if y_min + 10 < y < y_max - 10)
    if active_h:
        bands = [[] for _ in range(len(active_h) + 1)]
        for z in zones:
            cy = 0.5 * (z["box"][1] + z["box"][3])
            bands[sum(1 for hy in active_h if cy > hy)].append(z)
        non_empty = [b for b in bands if b]
        if len(non_empty) > 1:
            out = []
            for b in non_empty:
                out.extend(xycut_with_rules(b, h_rules_pt, v_rules_pt, depth + 1))
            return out

    by_y = sorted(zones, key=lambda z: (z["box"][1], z["box"][0]))
    h_groups, cur, cur_y1 = [], [by_y[0]], by_y[0]["box"][3]
    for z in by_y[1:]:
        if z["box"][1] >= cur_y1 - 2.0:
            h_groups.append(cur)
            cur, cur_y1 = [z], z["box"][3]
        else:
            cur.append(z)
            cur_y1 = max(cur_y1, z["box"][3])
    h_groups.append(cur)
    if len(h_groups) > 1 and any(any((z["box"][2] - z["box"][0]) > 0.55 * region_w for z in g) for g in h_groups):
        out = []
        for g in h_groups:
            out.extend(xycut_with_rules(g, h_rules_pt, v_rules_pt, depth + 1))
        return out

    active_v = sorted(x for x in v_rules_pt if x_min + 10 < x < x_max - 10)
    if active_v:
        cols = [[] for _ in range(len(active_v) + 1)]
        for z in zones:
            cx = 0.5 * (z["box"][0] + z["box"][2])
            cols[sum(1 for vx in active_v if cx > vx)].append(z)
        non_empty = [c for c in cols if c]
        if len(non_empty) > 1:
            out = []
            for c in non_empty:
                out.extend(xycut_with_rules(c, h_rules_pt, v_rules_pt, depth + 1))
            return out

    by_x = sorted(zones, key=lambda z: (z["box"][0], z["box"][1]))
    v_groups, cur, cur_x1 = [], [by_x[0]], by_x[0]["box"][2]
    for z in by_x[1:]:
        w = max(1.0, z["box"][2] - z["box"][0])
        if cur_x1 - z["box"][0] <= min(6.0, 0.10 * w):
            v_groups.append(cur)
            cur, cur_x1 = [z], z["box"][2]
        else:
            cur.append(z)
            cur_x1 = max(cur_x1, z["box"][2])
    v_groups.append(cur)
    if len(v_groups) > 1:
        out = []
        for g in v_groups:
            out.extend(xycut_with_rules(g, h_rules_pt, v_rules_pt, depth + 1))
        return out

    return sorted(zones, key=lambda z: (z["box"][1], z["box"][0]))


def detect_rules_for_pdf(task):
    """Detect separator rules for all dense pages of one PDF (worker function)."""
    pdf_path, page_specs = task
    out = {}
    with fitz.open(pdf_path) as doc:
        for page_pdf, mask_pdf_rects in page_specs:
            page = doc[page_pdf - 1]
            scale = 600 / max(page.rect.width, page.rect.height)
            mat = fitz.Matrix(scale, scale)
            pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
            mask_px = []
            for rect in mask_pdf_rects:
                r = fitz.Rect(rect) * page.rotation_matrix * mat
                mask_px.append((int(r.x0) - 3, int(r.y0) - 3, int(r.x1) + 3, int(r.y1) + 3))
            h_norm, v_norm = detect_separators(pix, mask_boxes_px=mask_px)
            out[page_pdf] = ([y * page.rect.height for y in h_norm], [x * page.rect.width for x in v_norm])
    return pdf_path.name, out


def resolve_hyphens(text, joins, vocab):
    if not joins or not text:
        return text, 0
    resolved = 0
    chars = list(text)
    for j in sorted(joins, key=lambda x: x.get("offset", -1), reverse=True):
        if j.get("decision") != "preserve_hyphen_review":
            continue
        cand = (j.get("candidate") or "").casefold()
        off = j.get("offset")
        if not cand or off is None or off < 0 or off >= len(chars):
            continue
        if chars[off] in ("-", "‐", "\u00ad") and vocab.get(cand, 0) >= 2:
            chars.pop(off)
            resolved += 1
    return "".join(chars), resolved


def split_chunks(text, limit=1400, overlap=150):
    start = 0
    n = len(text)
    while start < n:
        end = min(n, start + limit)
        if end < n:
            boundary = text.rfind(" ", start + limit // 2, end)
            if boundary > start:
                end = boundary
        chunk = text[start:end]
        if chunk.strip():
            yield start, end, chunk
        if end >= n:
            break
        start = max(start + 1, end - overlap)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkpoints", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--page-shards", type=int, default=3)
    ap.add_argument("--sent-shards", type=int, default=8)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--pages-only", action="store_true", help="Exporter uniquement Phase 1 (pages ordonnées), sans SaT")
    args = ap.parse_args()

    t0 = time.time()
    project = args.checkpoints.resolve().parents[1]
    pdfs_root = project / "corpus/pdfs"
    files = sorted(p for p in args.checkpoints.glob("??????.json") if p.stem.isascii() and p.stem.isdecimal())
    print(f"Chargement de {len(files)} pages OCR...", flush=True)

    # Pass 1: corpus vocabulary for hyphen resolution + list of dense pages needing rule detection
    vocab_by_lang = defaultdict(Counter)
    pdf_tasks = defaultdict(list)
    for p in files:
        row = json.loads(p.read_text())
        pg = row["page"]
        flow_cnt = 0
        for b in row["blocks"]:
            if b["status"] != "ok":
                continue
            if b["label"] in FLOW_LABELS:
                flow_cnt += 1
            if b["label"] in FLOW_LABELS or b["label"] in CAPTION_LABELS:
                lang = b.get("language") or "en-US"
                for w in WORD_RE.findall(b.get("text_normalized") or ""):
                    vocab_by_lang[lang][w.casefold()] += 1
        if flow_cnt >= 3:
            masks = [z["bbox_pdf_pt"] for z in pg["zones"] if z["label"] in ("figure", "table", "isolate_formula")]
            pdf_tasks[pdfs_root / pg["title"] / pg["filename"]].append((pg["page_pdf"], masks))

    print(f"Vocabulaire construit ({time.time()-t0:.0f}s). Détection de filets sur {len(pdf_tasks)} PDF ({args.workers} workers)...", flush=True)
    rules_by_page = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for fname, page_map in pool.map(detect_rules_for_pdf, pdf_tasks.items()):
            for page_pdf, hv in page_map.items():
                rules_by_page[(fname, page_pdf)] = hv
    print(f"Filets détectés sur {len(rules_by_page)} pages ({time.time()-t0:.0f}s).", flush=True)

    sat = None
    if not args.pages_only:
        from wtpsplit import SaT
        sat = SaT("sat-3l-sm", ort_providers=["CPUExecutionProvider"])
        print(f"Modèle SaT sat-3l-sm chargé ({time.time()-t0:.0f}s). Export pages + phrases...", flush=True)
    else:
        print(f"Mode --pages-only ({time.time()-t0:.0f}s). Export pages ordonnées...", flush=True)

    args.output.mkdir(parents=True, exist_ok=True)
    orders_path = args.output / "ordres_lecture_pages.jsonl"
    pages_dir = args.output / "pages"
    sents_dir = args.output / "phrases"
    (pages_dir / "shards").mkdir(parents=True, exist_ok=True)
    (sents_dir / "shards").mkdir(parents=True, exist_ok=True)

    p_shards = [(pages_dir / "shards" / f"pages_shard_{i:02d}.jsonl").open("w", encoding="utf-8") for i in range(args.page_shards)]
    s_shards = [(sents_dir / "shards" / f"phrases_shard_{i:02d}.jsonl").open("w", encoding="utf-8") for i in range(args.sent_shards)]

    page_units_count = 0
    sent_units_count = 0
    hyphens_fixed = 0
    pages_processed = 0

    try:
        with orders_path.open("w", encoding="utf-8") as ord_f, \
             (pages_dir / "pages_unites.jsonl").open("w", encoding="utf-8") as pg_f, \
             (sents_dir / "phrases_unites.jsonl").open("w", encoding="utf-8") as sn_f:

            block_buf = []

            def flush_sentences():
                nonlocal sent_units_count
                if args.pages_only or not block_buf:
                    block_buf.clear()
                    return
                texts = [item["text"] for item in block_buf]
                all_sents = sat.split(texts, batch_size=64)
                for item, sents in zip(block_buf, all_sents):
                    blk = item["block"]
                    anchor = item["anchor"]
                    cursor = 0
                    for raw_s in sents:
                        sent = raw_s.strip()
                        if len(sent) < 25:
                            continue
                        pos = item["text"].find(sent, cursor)
                        if pos < 0:
                            pos = cursor
                        end_pos = pos + len(sent)
                        cursor = end_pos
                        line_ids = [s["line_id"] for s in blk["source_spans"] if s["start"] < end_pos and pos < s["end"]]
                        src = [{"zone_id": blk["zone_id"], "ocr_id": blk["ocr_id"], "start": pos, "end": end_pos, "line_ids": line_ids}]
                        key = hashlib.sha256(json.dumps(["sentence", anchor, src, sent], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                        rec = {"id": key, "texte": sent, "level": "sentence", "language": item["lang"], **anchor, "sources": src}
                        sn_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        s_shards[sent_units_count % args.sent_shards].write(json.dumps({"id": key, "texte": sent}, ensure_ascii=False) + "\n")
                        sent_units_count += 1
                block_buf.clear()

            for idx_f, p in enumerate(files, 1):
                row = json.loads(p.read_text())
                pg = row["page"]
                anchor = {k: pg[k] for k in ("document_id", "version_pdf", "page_pdf")}
                zone_boxes = {z["zone_id"]: z["bbox_pdf_pt"] for z in pg["zones"]}

                flow_raw, cap_raw = [], []
                for b in row["blocks"]:
                    if b["status"] != "ok":
                        continue
                    txt = unicodedata.normalize("NFC", b.get("text_normalized") or "").strip()
                    box = zone_boxes.get(b["zone_id"])
                    if not txt or not box:
                        continue
                    lang = b.get("language") or "en-US"
                    fixed_txt, n_fix = resolve_hyphens(txt, b.get("joins") or [], vocab_by_lang[lang])
                    hyphens_fixed += n_fix
                    entry = {"zone_id": b["zone_id"], "box": box, "block": b, "text": fixed_txt, "lang": lang, "anchor": anchor}
                    if b["label"] in FLOW_LABELS:
                        flow_raw.append(entry)
                    elif b["label"] in CAPTION_LABELS:
                        cap_raw.append(entry)

                flow_zones = dedup_nested(flow_raw)
                cap_zones = dedup_nested(cap_raw)
                if not flow_zones and not cap_zones:
                    continue
                pages_processed += 1
                h_pt, v_pt = rules_by_page.get((pg["filename"], pg["page_pdf"]), ([], []))
                ordered = xycut_with_rules(flow_zones, h_pt, v_pt)
                cap_ordered = sorted(cap_zones, key=lambda z: (z["box"][1], z["box"][0]))

                ord_f.write(json.dumps({
                    **anchor,
                    "title": pg["title"],
                    "method": "rules-xycut-v2",
                    "rules_h": len(h_pt),
                    "rules_v": len(v_pt),
                    "zone_ids": [z["zone_id"] for z in ordered],
                    "caption_zone_ids": [z["zone_id"] for z in cap_ordered],
                }, ensure_ascii=False) + "\n")

                # Page-level units (main flow only; captions kept separately)
                if ordered:
                    joined_parts, segments, cursor = [], [], 0
                    for item in ordered:
                        t = item["text"]
                        segments.append((cursor, cursor + len(t), item["block"]))
                        joined_parts.append(t)
                        cursor += len(t) + 2
                    page_text = "\n\n".join(joined_parts)
                    page_lang = ordered[0]["lang"]
                    for start, end, chunk in split_chunks(page_text, limit=1400, overlap=150):
                        srcs = []
                        for left, right, blk in segments:
                            if left < end and right > start:
                                lo, hi = max(start, left) - left, min(end, right) - left
                                srcs.append({
                                    "zone_id": blk["zone_id"],
                                    "ocr_id": blk["ocr_id"],
                                    "start": lo,
                                    "end": hi,
                                    "line_ids": [s["line_id"] for s in blk["source_spans"] if s["start"] < hi and lo < s["end"]],
                                })
                        key = hashlib.sha256(json.dumps(["page", anchor, srcs, chunk], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                        rec = {"id": key, "texte": chunk, "level": "page", "language": page_lang, **anchor, "sources": srcs}
                        pg_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        p_shards[page_units_count % args.page_shards].write(json.dumps({"id": key, "texte": chunk}, ensure_ascii=False) + "\n")
                        page_units_count += 1

                    block_buf.extend(ordered)
                    if len(block_buf) >= 256:
                        flush_sentences()

                if idx_f % 2000 == 0:
                    print(f"  {idx_f}/{len(files)} pages | pages_units={page_units_count} | phrases={sent_units_count} ({time.time()-t0:.0f}s)", flush=True)
            flush_sentences()
    finally:
        for fh in p_shards + s_shards:
            fh.close()

    summary = {
        "pages_processed": pages_processed,
        "hyphens_resolved_corpus": hyphens_fixed,
        "page_units": page_units_count,
        "sentence_units": sent_units_count,
        "sentence_model": "sat-3l-sm",
        "elapsed_seconds": round(time.time() - t0, 1),
    }
    (args.output / "manifest.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print("Terminé :", json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
