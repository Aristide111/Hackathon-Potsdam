"""Test rule-line detection + recursive XY-Cut reading order on 10 tricky pages across the 5 magazines.
Generates an offline HTML visual viewer with detected separator lines (red) and numbered reading order.
"""
import base64
from io import BytesIO
import json
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FLOW_LABELS = {"title", "plain text"}
CAPTION_LABELS = {"figure_caption", "table_caption", "table_footnote"}


def detect_separators(pix, mask_boxes_px=()):
    """Detect strong horizontal and vertical black separator rules OUTSIDE figure/table boxes.
    Requires thin dark line flanked by light whitespace on both sides.
    """
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    gray = arr.mean(axis=2) if pix.n >= 3 else arr[:, :, 0].copy()
    gray = gray.copy()
    H, W = gray.shape

    # Mask out detected figures/tables so illustration borders/lines never trigger false rules
    for x0, y0, x1, y1 in mask_boxes_px:
        gray[max(0, y0):min(H, y1), max(0, x0):min(W, x1)] = 255

    dark = gray < 140
    h_ys = []
    band_dark = dark[:-2] | dark[1:-1] | dark[2:]
    row_density = band_dark.mean(axis=1)
    cand_y = np.where(row_density > 0.35)[0]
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
                    # Must have clean whitespace just above and below (not a dense block/photo)
                    above = dark[max(0, y0_c - 6):max(0, y0_c - 1), :].mean() if y0_c >= 6 else 1.0
                    below = dark[min(H, y1_c + 2):min(H, y1_c + 7), :].mean() if y1_c + 7 <= H else 1.0
                    if above > 0.08 or below > 0.08:
                        continue
                    row_slice = dark[max(0, int(ym) - 2):min(H, int(ym) + 3), :].any(axis=0)
                    padded = np.concatenate(([False], row_slice, [False]))
                    diff = np.diff(padded.astype(np.int8))
                    starts = np.where(diff == 1)[0]
                    ends = np.where(diff == -1)[0]
                    max_run = int((ends - starts).max()) if len(starts) else 0
                    if max_run >= 0.35 * W:
                        h_ys.append(ym / H)

    v_xs = []
    col_band = dark[:, :-2] | dark[:, 1:-1] | dark[:, 2:]
    col_density = col_band.mean(axis=0)
    cand_x = np.where(col_density > 0.30)[0]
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
                    starts = np.where(diff == 1)[0]
                    ends = np.where(diff == -1)[0]
                    max_run = int((ends - starts).max()) if len(starts) else 0
                    if max_run >= 0.30 * H:
                        v_xs.append(xm / W)

    return h_ys, v_xs


def dedup_nested(zones, threshold=0.85):
    """Drop smaller DocLayout boxes that are almost completely contained in a larger text box."""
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
            if ix1 > ix0 and iy1 > iy0:
                inter = (ix1 - ix0) * (iy1 - iy0)
                if inter / areas[i] >= threshold:
                    contained = True
                    break
        if not contained:
            kept.append(i)
    return [zones[i] for i in kept]


def xycut_with_rules(zones, h_rules_pt, v_rules_pt, depth=0):
    """Recursive XY-Cut:
    1) Hard split on detected horizontal separator rules (e.g. WEC mid-page rule),
    2) Split only true full-width horizontal banners (>55% of region width),
    3) Hard split on detected vertical separator rules,
    4) Split vertical columns left-to-right,
    5) Fallback top-to-bottom within a column.
    """
    if len(zones) <= 1 or depth > 12:
        return sorted(zones, key=lambda z: (z["box"][1], z["box"][0]))

    y_min = min(z["box"][1] for z in zones)
    y_max = max(z["box"][3] for z in zones)
    x_min = min(z["box"][0] for z in zones)
    x_max = max(z["box"][2] for z in zones)
    region_w = max(1.0, x_max - x_min)

    # 1. Hard split on detected horizontal separator rules inside this region
    active_h = sorted(y for y in h_rules_pt if y_min + 10 < y < y_max - 10)
    if active_h:
        bands = [[] for _ in range(len(active_h) + 1)]
        for z in zones:
            cy = 0.5 * (z["box"][1] + z["box"][3])
            idx = sum(1 for hy in active_h if cy > hy)
            bands[idx].append(z)
        non_empty = [b for b in bands if b]
        if len(non_empty) > 1:
            out = []
            for b in non_empty:
                out.extend(xycut_with_rules(b, h_rules_pt, v_rules_pt, depth + 1))
            return out

    # 2. Horizontal split ONLY if at least one band contains a true full-width element (>55% width)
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
    if len(h_groups) > 1:
        has_full_width = any(
            any((z["box"][2] - z["box"][0]) > 0.55 * region_w for z in g)
            for g in h_groups
        )
        if has_full_width:
            out = []
            for g in h_groups:
                out.extend(xycut_with_rules(g, h_rules_pt, v_rules_pt, depth + 1))
            return out

    # 3. Hard split on detected vertical separator rules inside this region
    active_v = sorted(x for x in v_rules_pt if x_min + 10 < x < x_max - 10)
    if active_v:
        cols = [[] for _ in range(len(active_v) + 1)]
        for z in zones:
            cx = 0.5 * (z["box"][0] + z["box"][2])
            idx = sum(1 for vx in active_v if cx > vx)
            cols[idx].append(z)
        non_empty = [c for c in cols if c]
        if len(non_empty) > 1:
            out = []
            for c in non_empty:
                out.extend(xycut_with_rules(c, h_rules_pt, v_rules_pt, depth + 1))
            return out

    # 4. Vertical column whitespace cut (left to right)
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


def main():
    base = Path("/path/to/ecomedia")
    layout_dir = base / "EcoMedia - layout corpus/resultats"
    out_dir = base / "EcoMedia - sommaires et plongements/test-ordre-lecture"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Pick 10 tricky pages: WEC 1968 p.10 + 9 other dense multi-zone pages across all 5 magazines
    targets = []
    per_rev = {}
    for p in sorted(layout_dir.glob("??????.json")):
        d = json.loads(p.read_text())
        t = d["title"]
        is_wec10 = (d["filename"] == "1968_WholeEarthCatalog.pdf" and d["page_pdf"] == 10)
        if is_wec10:
            targets.insert(0, d)
            per_rev[t] = per_rev.get(t, 0) + 1
            continue
        if per_rev.get(t, 0) < 2 and d["page_pdf"] >= 10 and len(d["zones"]) >= 14:
            targets.append(d)
            per_rev[t] = per_rev.get(t, 0) + 1
        if len(targets) >= 10 and any(x["filename"] == "1968_WholeEarthCatalog.pdf" and x["page_pdf"] == 10 for x in targets):
            break
    targets = targets[:10]

    cards = []
    report = []
    for idx, d in enumerate(targets, 1):
        pdf_path = base / "corpus/pdfs" / d["title"] / d["filename"]
        with fitz.open(pdf_path) as doc:
            page = doc[d["page_pdf"] - 1]
            scale = 1200 / max(page.rect.width, page.rect.height)
            mat = fitz.Matrix(scale, scale)
            pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
            # Mask figure/table boxes so borders inside illustrations never trigger false rules
            mask_boxes = []
            for z in d["zones"]:
                if z["label"] in ("figure", "table", "isolate_formula"):
                    r = fitz.Rect(z["bbox_pdf_pt"]) * page.rotation_matrix * mat
                    mask_boxes.append((int(r.x0) - 4, int(r.y0) - 4, int(r.x1) + 4, int(r.y1) + 4))
            h_norm, v_norm = detect_separators(pix, mask_boxes_px=mask_boxes)
            W_pt, H_pt = page.rect.width, page.rect.height
            h_pt = [y * H_pt for y in h_norm]
            v_pt = [x * W_pt for x in v_norm]

            flow_zones = dedup_nested([
                {"zone_id": z["zone_id"], "label": z["label"], "box": z["bbox_pdf_pt"]}
                for z in d["zones"] if z["label"] in FLOW_LABELS
            ])
            caption_zones = dedup_nested([
                {"zone_id": z["zone_id"], "label": z["label"], "box": z["bbox_pdf_pt"]}
                for z in d["zones"] if z["label"] in CAPTION_LABELS
            ])
            ordered = xycut_with_rules(flow_zones, h_pt, v_pt)

            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            draw = ImageDraw.Draw(img)
            # Draw detected rules in bright red
            for hy in h_norm:
                y_px = int(hy * pix.height)
                draw.line([(0, y_px), (pix.width, y_px)], fill=(230, 30, 30), width=4)
            for vx in v_norm:
                x_px = int(vx * pix.width)
                draw.line([(x_px, 0), (x_px, pix.height)], fill=(230, 30, 30), width=4)
            # Draw main text flow boxes in blue
            for rank, z in enumerate(ordered, 1):
                r = fitz.Rect(z["box"]) * page.rotation_matrix * mat
                x0, y0, x1, y1 = int(r.x0), int(r.y0), int(r.x1), int(r.y1)
                draw.rectangle([x0, y0, x1, y1], outline=(0, 102, 204), width=2)
                draw.rectangle([x0, y0, x0 + 28, y0 + 20], fill=(0, 102, 204))
                draw.text((x0 + 4, y0 + 3), str(rank), fill=(255, 255, 255))
            # Draw separated captions in orange (L1, L2...)
            for crank, z in enumerate(caption_zones, 1):
                r = fitz.Rect(z["box"]) * page.rotation_matrix * mat
                x0, y0, x1, y1 = int(r.x0), int(r.y0), int(r.x1), int(r.y1)
                draw.rectangle([x0, y0, x1, y1], outline=(220, 120, 0), width=2)
                draw.rectangle([x0, y0, x0 + 34, y0 + 20], fill=(220, 120, 0))
                draw.text((x0 + 4, y0 + 3), f"L{crank}", fill=(255, 255, 255))

            if idx <= 3:
                img.save(out_dir / f"check_{idx:02d}_{d['title']}_p{d['page_pdf']}.jpg", quality=85)

            buf = BytesIO()
            img.save(buf, format="JPEG", quality=80)
            b64 = base64.b64encode(buf.getvalue()).decode()
            info = f"{d['title']} · {d['filename']} p.{d['page_pdf']} | flux={len(ordered)} zones, légendes={len(caption_zones)} | filets H={len(h_norm)}, V={len(v_norm)}"
            report.append(info)
            cards.append(f"<section><h2>{idx}. {info}</h2><img src='data:image/jpeg;base64,{b64}'></section>")

    html = (
        "<!doctype html><meta charset='utf-8'><title>Test ordre de lecture (filets + XY-Cut)</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:1100px;margin:20px auto;padding:0 16px;background:#f7f7f5}"
        "section{background:#fff;padding:16px;margin:20px 0;border-radius:8px;box-shadow:0 1px 4px rgba(0,0,0,.1)}"
        "img{max-width:100%;height:auto;border:1px solid #ddd}h2{font-size:16px;margin:0 0 12px}</style>"
        "<h1>Test ordre de lecture (détection de filets rouge + XY-Cut bleu) — 10 pages pièges</h1>"
        + "\n".join(cards)
    )
    (out_dir / "Visionneuse ordre de lecture.html").write_text(html, encoding="utf-8")
    for line in report:
        print(line)
    print("HTML généré :", out_dir / "Visionneuse ordre de lecture.html")


if __name__ == "__main__":
    main()
