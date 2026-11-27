"""Generate the offline EcoMedia pipeline briefing in strict operational order (26 November 2026)."""
import base64
from html import escape
import json
from pathlib import Path
import sys
from urllib.parse import quote
import fitz

project = Path(sys.argv[1])
paper = "EcoMedia - papier pipeline"
pilot = "EcoMedia - pilote layout"
layout = "EcoMedia - layout corpus"
ocr = "EcoMedia - test OCR"
production = "EcoMedia - OCR production"
som = "EcoMedia - sommaires et plongements"
bib = "EcoMedia - bibliographie recensee"
docs = "documentation/traitement-corpus"


def links(*items):
    return '<ul class="links">' + "".join(
        f'<li><a href="{quote(path)}">{escape(label)}</a><code>{escape(path)}</code></li>'
        for label, path in items
    ) + "</ul>"


def visual(path, label):
    file = project / path
    if not file.exists():
        return ""
    payload = base64.b64encode(file.read_bytes()).decode()
    mime = "image/png" if file.suffix == ".png" else "image/jpeg"
    return f'<figure><img src="data:{mime};base64,{payload}" alt="{escape(label)}"><figcaption>{escape(label)}</figcaption></figure>'


def section(title, content):
    return f"<section><h2>{title}</h2>{content}</section>"


def ocr_gallery():
    folder = project / ocr
    comp = folder / "comparaison.jsonl"
    if not comp.exists():
        return ""
    rows = [json.loads(line) for line in comp.read_text().splitlines()]
    ocr_rows = [
        (next(r for r in rows if r["title"] == "LaGueuleOuverte" and "sa-\nvoir" in r["apple_vision"]["text"]), "French text block · line-end hyphen"),
        (next(r for r in rows if r["zone_id"].startswith("741dbbc4d5")), "German text block · compound word"),
        (next(r for r in rows if r["title"] == "WholeEarth_Catalog" and "know-\nledge" in r["apple_vision"]["text"]), "English text block · knowledge split across lines"),
        (next(r for r in rows if r["title"] == "Wholeearth_Review" and r["lightonocr"]["finish_reason"] == "length"), "Failure case · repeated symbols in LightOnOCR"),
    ]
    snippets = []
    for index, (row, label) in enumerate(ocr_rows, 1):
        source = folder / row["crop"]
        scale = min(900 / row["width"], 420 / row["height"])
        width, height = row["width"] * scale, row["height"] * scale
        with fitz.open() as pdf:
            page = pdf.new_page(width=width, height=height)
            page.insert_image(page.rect, filename=str(source))
            for line in row["apple_vision"]["lines"]:
                x0, y0, x1, y1 = line["bbox_vision"]
                box = fitz.Rect(x0 * width, (1 - y1) * height, x1 * width, (1 - y0) * height)
                page.draw_rect(box, color=(0.02, 0.5, 0.3), width=1.2)
            payload = base64.b64encode(page.get_pixmap().tobytes("png")).decode()

        def excerpt(text):
            return escape((text[:280] + (" …" if len(text) > 280 else "")) or "[Empty]")

        source_id = escape(row["document_id"].rsplit(":", 1)[1])
        snippets.append(f"""<article class="ocr-example">
<h3>{index}. {escape(label)}</h3>
<figure><img src="data:image/png;base64,{payload}" alt="{escape(label)}">
<figcaption>{source_id} · PDF page {row["page_pdf"]}</figcaption></figure>
<div class="grid"><div><strong>Apple Vision</strong><pre>{excerpt(row["apple_vision"]["text"])}</pre></div><div><strong>LightOnOCR</strong><pre>{excerpt(row["lightonocr"]["text"])}</pre></div></div></article>""")
    return '<h3>OCR comparison samples</h3><p class="small">Green boxes show Apple Vision line coordinates. Text is shown in the original language.</p><div class="grid">' + "".join(snippets) + "</div>"


html = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EcoMedia · Pipeline &amp; Database Briefing (26 Nov 2026)</title><style>
*{box-sizing:border-box}body{margin:0;background:#eef3ef;color:#172e25;font:15px/1.5 system-ui,-apple-system,sans-serif}
header{background:#153b32;color:#fff;padding:1.8rem max(1.2rem,calc((100vw - 1100px)/2))}
header h1{margin:0;font-size:clamp(1.7rem,3.6vw,2.4rem)}header p{margin:.35rem 0 0;color:#d2e5dc}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.75rem;margin-top:1.1rem}
.kpi{background:rgba(255,255,255,.11);border:1px solid rgba(255,255,255,.2);border-radius:.45rem;padding:.7rem .85rem}
.kpi strong{display:block;font-size:1.35rem;line-height:1.15}.kpi span{font-size:.82rem;color:#d8ebe2}
main{max-width:1140px;margin:auto;padding:1rem}
section{background:#fff;border:1px solid #cbd9cf;border-radius:.55rem;padding:1.1rem 1.35rem;margin-bottom:1rem}
h2{font-size:1.3rem;margin:0 0 .7rem;color:#153b32}h3{margin:.9rem 0 .45rem;font-size:1rem;color:#1e4d41}
p{margin:.5rem 0}a{color:#12604b;font-weight:500}
.badge{display:inline-block;padding:.15rem .45rem;border-radius:.3rem;font-size:.78rem;font-weight:600}
.ok{background:#d9f2e5;color:#0e5739}.run{background:#fef1d6;color:#7a4f01}
.links{padding-left:1.2rem;margin:.6rem 0 .2rem}.links li{margin:.35rem 0}
.links code{display:inline-block;margin-left:.4rem;color:#4a5d54;font-size:.78rem;background:#f3f7f4;padding:.05rem .35rem;border-radius:.25rem}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.75rem}
.grid3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.75rem}
figure{margin:.2rem 0;padding:.55rem;background:#f5f9f6;border:1px solid #d6e0d7;border-radius:.35rem}
img{display:block;max-height:340px;max-width:100%;margin:auto}figcaption{font-size:.82rem;margin-top:.35rem;color:#3d5047}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;margin:.5rem 0}
th,td{text-align:left;padding:.45rem .5rem;border-bottom:1px solid #dce6de;vertical-align:top}
th{background:#edf4ee;font-size:.86rem;color:#1b3e33}
.flow{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;margin:.7rem 0}
.flow span{background:#e3efe8;padding:.3rem .55rem;border-radius:.3rem;font-family:ui-monospace,SFMono-Regular,monospace;font-size:.82rem}
.ocr-example{border:1px solid #d6e0d7;padding:.6rem;border-radius:.35rem;min-width:0}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:12.5px/1.35 ui-monospace,SFMono-Regular,monospace;margin:.35rem 0;color:#263a31;background:#f7faf8;padding:.45rem;border-radius:.25rem}
.small{font-size:.88rem;color:#45574e}
@media(max-width:760px){.kpis,.grid,.grid3{grid-template-columns:1fr}}
@media print{body{background:#fff}header{color:#153b32;background:#fff;padding:0}.kpi{border-color:#cbd9cf}.kpi span{color:#45574e}figure,table{break-inside:avoid}section{border:0}}
</style></head><body>
<header>
  <h1>EcoMedia · Pipeline &amp; Database Briefing</h1>
  <p>Updated 26 November 2026 · Step-by-step from source PDFs to embeddings, reconstructed TOCs and book bibliography</p>
  <div class="kpis">
    <div class="kpi"><strong>490 PDFs · 28,937 p.</strong><span>100% Layout + 100% Apple Vision OCR</span></div>
    <div class="kpi"><strong>2,418,449 vectors</strong><span>BAAI/bge-m3 across 4 granularities (11.8 GiB)</span></div>
    <div class="kpi"><strong>70,654 illustrations</strong><span>Linked to 24,090 PDF pages via SHA-256</span></div>
    <div class="kpi"><strong>2,032 books · 51 PDFs</strong><span>CoEvolution bibliography + unified Livres-PDF/</span></div>
  </div>
</header>
<main>"""

# 1. Corpus
html += section("1. Source Corpus &amp; Illustration Links", """
<p><strong>490 PDFs · 28,937 pages · 5 periodicals</strong>: <em>La Gueule ouverte</em> (314 PDFs, 6,179 p.), <em>Wechselwirkung</em> (45 PDFs, 2,952 p.), <em>CoEvolution Quarterly</em> (41 PDFs, 6,296 p.), <em>Whole Earth Catalog</em> (24 PDFs, 4,508 p.) and <em>Whole Earth Review</em> (66 PDFs, 9,002 p.).</p>
<p>Every document is versioned by SHA-256 (<code>version_pdf</code>) and aligned to Potsdam's <strong>70,654 illustration records</strong> across 24,090 PDF pages (<code>illustrations-pages.jsonl</code>, 44 MiB).</p>""" +
    links(("Source PDFs", "corpus/pdfs"),
          ("Versioned illustration-to-page pivot (70,654 UUIDs)", f"{som}/illustrations-pages.jsonl"),
          ("Potsdam report", "documentation/Compte rendu de Potsdam.md")))

# 2. Layout
html += section("2. Page Layout Detection (DocLayout-YOLO · 100% Complete)", """
<p><span class="badge ok">28,937 / 28,937 pages · 0 errors</span> · Computed on CC-IN2P3 (<code>gpu_v100</code>, 56 batches, 300 dpi PyMuPDF rendering, <code>doclayout_yolo_docstructbench_imgsz1024</code>). Produced <strong>806,117 typed regions</strong> with both raster and PDF coordinates.</p>""" +
    links(("Layout production viewer", f"{layout}/Visionneuse EcoMedia.html"),
          ("Layout pilot viewer (30 annotated pages)", f"{pilot}/Visionneuse EcoMedia.html"),
          ("Layout JSON results (28,937 files)", f"{layout}/resultats")) +
    '<div class="grid3">' +
    visual(f"{paper}/figures/exemple-layout-LaGueuleOuverte.jpg", "La Gueule ouverte #1, p. 23") +
    visual(f"{paper}/figures/exemple-layout-Wechselwirkung.jpg", "Wechselwirkung 1979 #1, p. 29") +
    visual(f"{paper}/figures/exemple-layout-Coevolution_Quarterly.jpg", "CoEvolution Quarterly 1978 #1, p. 79") +
    "</div>" +
    '<div class="grid">' +
    visual(f"{paper}/figures/region-types-en.png", "Predicted region counts by class") +
    visual(f"{paper}/figures/rendering-and-inference-en.png", "Measured page rendering and inference times") + "</div>")

# 3. OCR & Pivots
html += section("3. Production OCR &amp; Exchange Pivots (Apple Vision · 100% Complete)", """
<p><span class="badge ok">28,937 / 28,937 pages · 733,657 blocks · 4,439,501 lines</span> · Benchmark on 150 matched crops (FR/DE/EN) compared Apple Vision (local M3 Max, <code>.accurate</code>) vs LightOnOCR 2 (Albert): Apple Vision achieved 10× lower median latency (0.059 s vs 0.626 s), line-level bounding boxes, and zero repetition-loop failures.</p>
<p>All outputs are published as <strong>5 relational JSONL pivots (5.4 GiB)</strong>: <code>documents.jsonl</code>, <code>pages.jsonl</code>, <code>zones.jsonl</code>, <code>blocs_ocr.jsonl</code>, <code>lignes_ocr.jsonl</code>, preserving raw lines, normalized text, hyphenation decisions and PDF-return coordinates.</p>""" +
    links(("OCR Production Pivots (5 JSONL files, 5.4 GiB)", f"{production}/pivots"),
          ("OCR schema & coordinate conventions", f"{production}/LISEZ-MOI.md"),
          ("OCR side-by-side comparison viewer (150 crops)", f"{ocr}/Comparaison OCR.html"),
          ("Benchmark CSVs & paper dossier", f"{paper}/DOSSIER-ARTICLE.md")) +
    '<div class="grid">' +
    visual(f"{paper}/figures/ocr-latency-en.png", "Latency distribution (Apple Vision vs LightOnOCR 2)") +
    visual(f"{paper}/figures/latency-by-region-en.png", "Median latency by region type") + "</div>" + ocr_gallery())

# 4. Reading order & BGE-M3 Embeddings
html += section("4. Reading Order &amp; BGE-M3 Vector Indexes (4 Granularities)", """
<p>Computed on CC-IN2P3 (<code>gpu_h100</code>, <code>BAAI/bge-m3</code> rev. <code>5617a9f61b028005a4858fdac845db406aefb181</code>, 1,024-dim <code>&lt;f4</code> L2-normalized). Each index pairs a raw binary matrix (<code>_vecteurs.f32</code>) with an aligned SQLite metadata database (<code>_meta.sqlite</code>, 100% matched, 0 duplicates).</p>
<table>
<thead><tr><th>Index prefix</th><th>Granularity &amp; pipeline</th><th>Vectors</th><th><code>.f32</code></th><th><code>.sqlite</code></th><th>Status</th></tr></thead>
<tbody>
<tr><td><code>blocs</code></td><td>OCR text blocks (max 1,400 chars)</td><td><strong>672,929</strong></td><td>2.6 GiB</td><td>1.2 GiB</td><td><span class="badge ok">100% (5 periodicals)</span></td></tr>
<tr><td><code>pages</code></td><td>Ordered pages (figure-masked rule detection + XY-Cut + 413,088 corpus hyphens resolved + captions separated)</td><td><strong>134,677</strong></td><td>526 MiB</td><td>970 MiB</td><td><span class="badge ok">100% (27,926 pages)</span></td></tr>
<tr><td><code>phrases</code></td><td>Multilingual FR/DE/EN sentences via <code>SaT</code> (<code>sat-3l-sm</code> GPU)</td><td><strong>1,521,092</strong></td><td>5.8 GiB</td><td>615 MiB</td><td><span class="badge ok">100% (5 periodicals)</span></td></tr>
<tr><td><code>unites_cq</code></td><td>Editorial units (articles, reviews, notices, letters…)</td><td><strong>24,502</strong></td><td>96 MiB</td><td>46 MiB</td><td><span class="badge ok">CoEvolution 41/41</span></td></tr>
<tr><td><code>unites_lot1</code></td><td>Editorial units (articles, reviews, notices, letters…)</td><td><strong>65,249</strong></td><td>255 MiB</td><td>118 MiB</td><td><span class="badge ok">WW 45 + LGO 154 + WEC 17</span></td></tr>
</tbody></table>""" +
    links(("Assembled BGE-M3 Indexes (11.8 GiB total)", f"{som}/index-bge-m3"),
          ("BGE-M3 Index README", f"{som}/index-bge-m3/LISEZ-MOI.md"),
          ("Reading-order visual validation viewer (Phase 1)", f"{som}/test-ordre-lecture/Visionneuse ordre de lecture.html"),
          ("Local semantic search CLI (np.memmap)", f"{som}/chercher_bge_m3.py")))

# 5. Contents & Editorial Segmentation
html += section("5. Contents Extraction &amp; Editorial Unit Segmentation (Qwen 3.8 Multimodal)", """
<p>Two-pass multimodal pipeline (scan + deduplicated OCR with <code>Lnnn</code> line proofs on ILaaS <code>qwen-3.8-27b</code>): printed TOC extraction (<code>--sommaire-seul</code>, <strong>490/490 scanned</strong> → 323 validated printed TOCs), followed by full-page body segmentation (<code>unites.jsonl</code>) and unified TOC reconstruction (<code>reconstituer_sommaires.py</code>), including direct <code>--sans-sommaire</code> body passes for unpaginated / no-TOC issues.</p>
<table>
<thead><tr><th>Periodical</th><th>Printed TOCs</th><th>Body segmentation (<code>unites.jsonl</code>)</th><th>Status</th></tr></thead>
<tbody>
<tr><td><em>CoEvolution Quarterly</em></td><td>41 / 41</td><td><strong>41 / 41 (6,296 pages)</strong></td><td><span class="badge ok">100% Complete</span></td></tr>
<tr><td><em>Wechselwirkung</em></td><td>45 / 45</td><td><strong>45 / 45</strong></td><td><span class="badge ok">100% Complete</span></td></tr>
<tr><td><em>Whole Earth Catalog</em></td><td>17 / 24</td><td><strong>24 / 24</strong> (7 via <code>--toc 4</code> / <code>--sans-sommaire</code>)</td><td><span class="badge run">Finishing last issue</span></td></tr>
<tr><td><em>Whole Earth Review</em></td><td>66 / 66</td><td>45+ / 66 (16 workers ILaaS)</td><td><span class="badge run">Running</span></td></tr>
<tr><td><em>La Gueule ouverte</em></td><td>154 / 314</td><td>175+ / 314 (2 parallel <code>--sans-sommaire</code> streams)</td><td><span class="badge run">Running</span></td></tr>
</tbody></table>""" +
    links(("Unified Reconstructed TOCs (JSONL)", f"{som}/sommaires-reconstitues-corpus.jsonl"),
          ("Contents pilot viewer (Qwen 3.8)", f"{som}/pilote-qwen/Sommaires EcoMedia.html"),
          ("Whole-issue viewer (CoEvolution 1978 #1)", f"{som}/numeros/1978_CoevolutionQuarterly_1/Numéro EcoMedia.html"),
          ("Editorial units per issue", f"{som}/numeros")))

# 6. Book Review Bibliography & 51 Book PDFs
html += section("6. Book Review Bibliography &amp; Unified <code>Livres-PDF/</code>", """
<p>Structured extraction of reviewed books from <code>compte_rendu</code> and <code>notice</code> units, aligned against Open Library, Internet Archive, HathiTrust, Library of Congress, BnF SRU and DNB SRU with full provenance in <code>cited_in</code> (<code>revue</code>, <code>document_id</code>, <code>version_pdf</code>, <code>page_pdf</code>, <code>unit_id</code>, <code>genre</code>, <code>review_year</code>, <code>reviewer</code>, <code>page_illustrations</code>).</p>
<ul>
  <li><strong><em>CoEvolution Quarterly</em> (41/41 — complete)</strong>: 3,698 units → 2,202 book reviews → <strong>2,032 unique books</strong> (85.8% aligned: 1,507 high, 237 ambiguous, 288 OCR-only; 65 <code>open_download</code>, 1,058 <code>ia_borrow</code>).</li>
  <li><strong>Unified <code>Livres-PDF/</code> folder</strong>: all <strong>51 downloaded books</strong> consolidated into one folder and renamed using the Zotero convention (<code>Author Year Short title.pdf</code>), with searchable Apple Vision OCR text layers embedded into all 8 scanned image sets and indexed in <code>CATALOGUE-LIVRES.csv</code> / <code>.json</code>.</li>
  <li><strong>4 other periodicals (running in parallel on Albert <code>gemma-4-31b-it</code>)</strong>: <em>Wechselwirkung</em> (960 units, DNB SRU) → <em>La Gueule ouverte</em> (BnF SRU) → <em>Whole Earth Review</em> → <em>Whole Earth Catalog</em> (10,309 units).</li>
</ul>""" +
    links(("Unified Book PDFs folder (51 PDFs)", f"{bib}/Livres-PDF"),
          ("Book PDF Catalogue (CSV)", f"{bib}/Livres-PDF/CATALOGUE-LIVRES.csv"),
          ("CoEvolution Quarterly BibTeX (2,032 books)", f"{bib}/coevolution_livres.bib"),
          ("Deduplicated JSONL with full provenance", f"{bib}/coevolution_biblio_dedoublonne.jsonl"),
          ("Bibliography folder README", f"{bib}/LISEZ-MOI.md")))

# 7. Database Schema & Sharing
html += section("7. Database Schema, Join Keys &amp; Sharing Guide", """
<p>All layers connect cleanly from vector search hits back to the exact PDF page, bounding box, illustration UUID and book record:</p>
<div class="flow">
  <span>document_id + version_pdf (SHA-256)</span><b>→</b>
  <span>page_pdf (1-based) + folio</span><b>→</b>
  <span>zone_id (DocLayout)</span><b>→</b>
  <span>line_id (Apple Vision)</span><b>→</b>
  <span>unit_id (Editorial)</span><b>→</b>
  <span>illustration_id / work_key</span>
</div>
<p>Start with <strong><a href="EcoMedia%20-%20SCHEMA-DONNEES-ET-BASE.md">EcoMedia - SCHEMA-DONNEES-ET-BASE.md</a></strong> for the full table inventory, SQLite DDL, binary <code>.f32</code> format and ready-to-run Python loading code.</p>""" +
    links(("Database Schema & Import Guide (start here)", "EcoMedia - SCHEMA-DONNEES-ET-BASE.md"),
          ("Shareable French Synthesis (26 Nov 2026)", f"{docs}/BILAN-PARTAGE-26-NOVEMBRE-2026.md"),
          ("Full Chronological Processing Log", f"{docs}/JOURNAL.md")))

output = project / "EcoMedia - Bilan du 26 novembre 2026.html"
temporary = output.with_suffix(".tmp")
temporary.write_text(html + "</main></body></html>", encoding="utf-8")
temporary.replace(output)
print("OK:", output)
