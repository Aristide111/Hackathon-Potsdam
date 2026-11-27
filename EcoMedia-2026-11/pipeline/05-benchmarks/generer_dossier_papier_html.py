"""Generate the standalone, printable English EcoMedia Paper Dossier HTML with embedded figures and direct links to all docs, CSVs, scripts, and viewers."""
import base64
from html import escape
import json
from pathlib import Path
from urllib.parse import quote


def embed_img(path: Path, caption: str) -> str:
    if not path.exists():
        return ""
    payload = base64.b64encode(path.read_bytes()).decode()
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f'<figure><img src="data:{mime};base64,{payload}" alt="{escape(caption)}"><figcaption>{escape(caption)}</figcaption></figure>'


def link_list(items, prefix=""):
    lis = []
    for label, rel in items:
        href = quote(prefix + rel)
        lis.append(f'<li><a href="{href}" target="_blank">{escape(label)}</a><code>{escape(rel)}</code></li>')
    return '<ul class="links">' + "".join(lis) + "</ul>"


def build_html(proj: Path, link_prefix: str, ssd_mode: bool = False) -> str:
    paper = proj / "EcoMedia - papier pipeline"
    bib = proj / "EcoMedia - bibliographie recensee"
    figs = paper / "figures"

    # Load live bibliography stats for all 5 periodicals
    def load_stat(fn):
        p = bib / fn
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    st_cq = load_stat("coevolution_biblio_stats.json")
    st_ww = load_stat("wechselwirkung_biblio_stats.json")
    st_lgo = load_stat("la_gueule_ouverte_biblio_stats.json")
    st_wer = load_stat("whole_earth_review_biblio_stats.json")
    st_wec = load_stat("whole_earth_catalog_biblio_stats.json")

    def bib_row(name, engine, st, status):
        u = st.get("total_units", 0)
        b = st.get("unique_books", 0)
        al = st.get("alignment") or {}
        aligned = al.get("aligned_high", 0) + al.get("aligned_ambiguous", 0)
        pct = f"{100.0 * aligned / b:.1f}%" if b else "—"
        dig = st.get("digitization") or {}
        od, ib = dig.get("open_download", 0), dig.get("ia_borrow", 0)
        badge = '<span class="badge ok">Complete</span>' if status == "done" else '<span class="badge run">Finishing</span>'
        return f"<tr><td><em>{escape(name)}</em></td><td><code>{escape(engine)}</code></td><td>{u:,}</td><td><strong>{b:,}</strong></td><td>{pct}</td><td>{od:,} open · {ib:,} borrow</td><td>{badge}</td></tr>"

    bib_rows = "\n".join([
        bib_row("CoEvolution Quarterly", "qwen-3.8-27b (ILaaS)", st_cq, "done"),
        bib_row("Wechselwirkung", "gemma-4-31b-it (Albert)", st_ww, "done"),
        bib_row("La Gueule ouverte", "gemma-4-31b-it (Albert)", st_lgo, "done"),
        bib_row("Whole Earth Review", "Albert + ILaaS", st_wer, "done"),
        bib_row("Whole Earth Catalog", "qwen-3.8-27b (ILaaS)", st_wec, "done" if st_wec.get("total_units", 0) >= 11400 else "run"),
    ])

    total_books = sum(s.get("unique_books", 0) for s in (st_cq, st_ww, st_lgo, st_wer, st_wec))

    if ssd_mode:
        doc_links = [
            ("Dataset Overview (README.md)", "README.md"),
            ("English Paper Dossier (Markdown)", "PAPER-DOSSIER-EN.md"),
            ("Complete SQL & Database Specification (DATABASE-SCHEMA.md)", "DATABASE-SCHEMA.md"),
            ("Pipeline Overview Briefing (HTML)", "EcoMedia-Briefing-2026-11-26.html"),
            ("Interactive Structured TOC Browser — 490 Issues (HTML)", "EcoMedia-TOC-Browser-2026-11-26.html"),
            ("Layout Production Viewer (HTML)", "07-paper-benchmarks-and-viewers/viewers/Layout-Production-Viewer.html"),
            ("OCR Side-by-Side Comparison Viewer — 150 Crops (HTML)", "07-paper-benchmarks-and-viewers/viewers/OCR-Comparison-Viewer.html"),
            ("Reading-Order Visual Validation Viewer (HTML)", "07-paper-benchmarks-and-viewers/viewers/Reading-Order-Viewer.html"),
            ("Benchmark CSV Data Folder", "07-paper-benchmarks-and-viewers/benchmark-csv"),
            ("Reproducible Figures & Scripts", "07-paper-benchmarks-and-viewers/figures"),
            ("BGE-M3 Vector Indexes (4 Complete Granularities)", "04-embeddings-bge-m3"),
            ("Editorial Units & TOCs (5 Complete Zips)", "05-editorial-units-and-tocs"),
            ("Book Review Bibliographies & 51 Book PDFs", "06-bibliographies-and-books"),
            ("Full Chronological Processing Log (French)", "07-paper-benchmarks-and-viewers/PROCESSING-LOG-FR.md"),
        ]
    else:
        doc_links = [
            ("English Paper Dossier (Markdown)", "EcoMedia - papier pipeline/PAPER-DOSSIER-EN.md"),
            ("Complete SQL & Database Specification (English)", "EcoMedia - SCHEMA-DONNEES-ET-BASE.md"),
            ("Pipeline Overview Briefing (HTML)", "EcoMedia - Bilan du 26 novembre 2026.html"),
            ("Interactive Structured TOC Browser — 490 Issues (HTML)", "EcoMedia - Sommaires du corpus.html"),
            ("Layout Production Viewer (HTML)", "EcoMedia - layout corpus/Visionneuse EcoMedia.html"),
            ("OCR Side-by-Side Comparison Viewer — 150 Crops (HTML)", "EcoMedia - test OCR/Comparaison OCR.html"),
            ("Reading-Order Visual Validation Viewer (HTML)", "EcoMedia - sommaires et plongements/test-ordre-lecture/Visionneuse ordre de lecture.html"),
            ("Benchmark CSV Data Folder", "EcoMedia - papier pipeline/donnees"),
            ("Reproducible Figures & R/Python Scripts", "EcoMedia - papier pipeline/figures"),
            ("Original French Paper Dossier", "EcoMedia - papier pipeline/DOSSIER-ARTICLE.md"),
            ("Full Chronological Processing Log (JOURNAL.md)", "documentation/traitement-corpus/JOURNAL.md"),
        ]

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EcoMedia · Paper Dossier &amp; Technical Documentation (26 Nov 2026)</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#eef3ef;color:#172e25;font:15px/1.55 system-ui,-apple-system,sans-serif}}
header{{background:#14382f;color:#fff;padding:1.8rem max(1.2rem,calc((100vw - 1100px)/2))}}
header h1{{margin:0;font-size:clamp(1.65rem,3.4vw,2.35rem)}}
header p{{margin:.35rem 0 0;color:#cfe4da;max-width:860px}}
.kpis{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.75rem;margin-top:1.1rem}}
.kpi{{background:rgba(255,255,255,.11);border:1px solid rgba(255,255,255,.22);border-radius:.45rem;padding:.65rem .8rem}}
.kpi strong{{display:block;font-size:1.3rem;line-height:1.15}}
.kpi span{{font-size:.8rem;color:#d6ebe1}}
nav{{position:sticky;top:0;z-index:10;background:#fff;border-bottom:1px solid #cbd9cf;padding:.55rem max(1.2rem,calc((100vw - 1100px)/2));display:flex;flex-wrap:wrap;gap:.85rem;font-size:.86rem}}
nav a{{color:#145644;text-decoration:none;font-weight:600}}nav a:hover{{text-decoration:underline}}
main{{max-width:1120px;margin:auto;padding:1rem}}
section{{background:#fff;border:1px solid #cbd9cf;border-radius:.55rem;padding:1.15rem 1.4rem;margin-bottom:1rem}}
h2{{font-size:1.28rem;margin:0 0 .65rem;color:#14382f;border-bottom:1px solid #e4ede7;padding-bottom:.35rem}}
h3{{font-size:1rem;margin:.9rem 0 .4rem;color:#1e4d41}}
p{{margin:.5rem 0}}a{{color:#12604b;font-weight:500}}
.badge{{display:inline-block;padding:.12rem .42rem;border-radius:.28rem;font-size:.76rem;font-weight:600}}
.ok{{background:#d9f2e5;color:#0e5739}}.run{{background:#fef1d6;color:#7a4f01}}
.links{{padding-left:1.2rem;margin:.5rem 0 .2rem}}.links li{{margin:.32rem 0}}
.links code{{margin-left:.4rem;color:#4a5d54;font-size:.78rem;background:#f3f7f4;padding:.06rem .35rem;border-radius:.25rem}}
table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;margin:.55rem 0;font-size:.92rem}}
th,td{{text-align:left;padding:.42rem .5rem;border-bottom:1px solid #dce6de;vertical-align:top}}
th{{background:#edf4ee;font-size:.84rem;color:#1b3e33}}
.grid2{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.75rem}}
.grid3{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.75rem}}
figure{{margin:.2rem 0;padding:.5rem;background:#f5f9f6;border:1px solid #d6e0d7;border-radius:.35rem}}
img{{display:block;max-height:330px;max-width:100%;margin:auto}}
figcaption{{font-size:.8rem;margin-top:.35rem;color:#3d5047}}
.callout{{background:#f2f8f4;border-left:4px solid #145c49;padding:.65rem .9rem;border-radius:.25rem;margin:.6rem 0;font-size:.92rem}}
@media(max-width:760px){{.kpis,.grid2,.grid3{{grid-template-columns:1fr}}}}
@media print{{nav{{display:none}}body{{background:#fff}}header{{color:#14382f;background:#fff;padding:0}}section{{border:0;page-break-inside:avoid}}}}
</style>
</head>
<body>
<header>
  <h1>EcoMedia · Paper Dossier &amp; Reproducibility Hub</h1>
  <p>From Digitized Periodical Page to Verifiable Multimodal Knowledge Base — Technical &amp; Methodological Documentation (26 November 2026)</p>
  <div class="kpis">
    <div class="kpi"><strong>490 PDFs · 28,937 p.</strong><span>100% Layout + 100% Apple Vision OCR</span></div>
    <div class="kpi"><strong>2,484,688 vectors</strong><span>BAAI/bge-m3 · 4 complete granularities</span></div>
    <div class="kpi"><strong>{total_books:,}+ books</strong><span>5 periodicals aligned across 6 catalogs</span></div>
    <div class="kpi"><strong>~4.1 kg CO₂eq</strong><span>Measured operational electricity (~7× below DE/US)</span></div>
  </div>
</header>
<nav>
  <a href="#s1">1. Corpus</a>
  <a href="#s2">2. Layout</a>
  <a href="#s3">3. OCR</a>
  <a href="#s4">4. Embeddings</a>
  <a href="#s5">5. TOCs &amp; Units</a>
  <a href="#s6">6. Bibliography</a>
  <a href="#s7">7. Carbon Footprint</a>
  <a href="#s8">8. Docs &amp; Assets</a>
</nav>
<main>

<section id="s1">
  <h2>1. Scope, Corpus &amp; Potsdam Illustration Baseline</h2>
  <p>The EcoMedia pipeline processes <strong>490 digitized issues (28,937 pages)</strong> across five French, German, and English ecological/countercultural periodicals (1968–2003), linking every textual passage, editorial unit, and reviewed book back to its exact PDF page and bounding box via SHA-256 document versioning (<code>version_pdf</code>).</p>
  <table>
    <thead><tr><th>Periodical</th><th>Language</th><th>PDFs</th><th>Pages</th><th>Layout Pilot</th><th>OCR Pilot</th></tr></thead>
    <tbody>
      <tr><td><em>La Gueule ouverte</em></td><td><code>fr-FR</code></td><td>314</td><td>6,179</td><td>24</td><td>30 crops</td></tr>
      <tr><td><em>Wechselwirkung</em></td><td><code>de-DE</code></td><td>45</td><td>2,952</td><td>24</td><td>30 crops</td></tr>
      <tr><td><em>CoEvolution Quarterly</em></td><td><code>en-US</code></td><td>41</td><td>6,296</td><td>24</td><td>30 crops</td></tr>
      <tr><td><em>Whole Earth Catalog</em></td><td><code>en-US</code></td><td>24</td><td>4,508</td><td>24</td><td>30 crops</td></tr>
      <tr><td><em>Whole Earth Review</em></td><td><code>en-US</code></td><td>66</td><td>9,002</td><td>24</td><td>30 crops</td></tr>
      <tr><td><strong>Total</strong></td><td><strong>FR / DE / EN</strong></td><td><strong>490</strong></td><td><strong>28,937</strong></td><td><strong>120</strong></td><td><strong>150 crops</strong></td></tr>
    </tbody>
  </table>
  <p><strong>Potsdam baseline integration:</strong> all <strong>70,654 historic illustration UUIDs</strong> (Poppler 300 dpi, SigLIP2 embeddings) are verified 1:1 against 24,090 PDF pages across all 490 files in <code>illustrations-pages.jsonl</code>.</p>
</section>

<section id="s2">
  <h2>2. Stage 1 — Distributed Layout Detection (DocLayout-YOLO · 100%)</h2>
  <p><strong>Configuration:</strong> <code>doclayout-yolo 0.0.4</code>, checkpoint <code>doclayout_yolo_docstructbench_imgsz1024.pt</code>, <code>imgsz=1024</code>, threshold <code>0.20</code>, FP16, PyMuPDF 300 dpi on CC-IN2P3 <code>gpu_v100</code>. Pilot medians: <strong>1.382 s/page</strong> rendering, <strong>0.035 s/page</strong> inference. Full production: <strong>28,937 / 28,937 pages (56 batches, 0 errors, 806,117 regions, 14.14 GPU-h V100)</strong>.</p>
  <div class="grid3">
    {embed_img(figs / "exemple-layout-LaGueuleOuverte.jpg", "La Gueule ouverte #1, p. 23")}
    {embed_img(figs / "exemple-layout-Wechselwirkung.jpg", "Wechselwirkung 1979 #1, p. 29")}
    {embed_img(figs / "exemple-layout-Coevolution_Quarterly.jpg", "CoEvolution Quarterly 1978 #1, p. 79")}
  </div>
  <div class="grid2">
    {embed_img(figs / "region-types-en.png", "Predicted region counts by class (120-page pilot, 2,026 regions)")}
    {embed_img(figs / "rendering-and-inference-en.png", "Measured page rendering vs. YOLO inference times")}
  </div>
</section>

<section id="s3">
  <h2>3. Stage 2 — OCR Benchmark &amp; Production (Apple Vision · 100%)</h2>
  <p>Paired benchmark on <strong>150 crops</strong> (300 dpi, 2 pt margin): local Apple Vision (<code>.accurate</code>, FR/DE/EN) vs. remote LightOnOCR 2 (<code>lightonocr-2-1b</code> on Albert). Two LightOnOCR responses entered symbol-repetition loops until hitting the generation limit on empty crops; Apple Vision was selected for <strong>10× lower median latency</strong>, <strong>native line-level coordinates</strong>, and zero loop failures.</p>
  <table>
    <thead><tr><th>Region Class</th><th>Crops</th><th>Vision Median</th><th>LightOnOCR Median</th><th>Vision Empty</th><th>LightOnOCR Empty</th></tr></thead>
    <tbody>
      <tr><td>Title</td><td>40</td><td><strong>0.045 s</strong></td><td>0.365 s</td><td>2</td><td>0</td></tr>
      <tr><td>Text block</td><td>90</td><td><strong>0.065 s</strong></td><td>0.745 s</td><td>0</td><td>0</td></tr>
      <tr><td>Figure caption</td><td>20</td><td><strong>0.041 s</strong></td><td>0.642 s</td><td>2</td><td>0</td></tr>
      <tr><td><strong>Overall</strong></td><td><strong>150</strong></td><td><strong>0.059 s</strong> (P95: 0.125)</td><td><strong>0.626 s</strong> (P95: 1.666)</td><td><strong>4</strong></td><td><strong>0</strong></td></tr>
    </tbody>
  </table>
  <p><strong>Production result:</strong> <strong>28,937 / 28,937 pages (100%)</strong> in ~5.5 active hours on M3 Max → <strong>733,657 blocks</strong> and <strong>4,439,501 lines</strong> in 5 lossless relational JSONL pivots (<code>ecomedia-ocr-1</code>, 5.4 GiB raw / <strong>954 MiB</strong> gzipped), preserving <code>source_spans</code>, <code>joins</code>, and <code>bbox_pdf_pt</code>.</p>
  <div class="grid2">
    {embed_img(figs / "ocr-latency-en.png", "Matched OCR latency distribution (log scale)")}
    {embed_img(figs / "latency-by-region-en.png", "Median OCR latency by region class")}
  </div>
</section>

<section id="s4">
  <h2>4. Stage 3 — Reading Order, Hyphenation &amp; 4-Level BGE-M3 Embeddings</h2>
  <p><strong>Reading order:</strong> figure/table-masked rule detection + column-first XY-Cut + nested-box deduplication + <strong>413,088 corpus-level hyphen resolutions</strong> + separated captions. <strong>Sentence segmentation:</strong> multilingual <code>SaT</code> (<code>sat-3l-sm</code>, EMNLP 2024) fused with <code>BAAI/bge-m3</code> (pinned rev. <code>5617a9f61b028005a4858fdac845db406aefb181</code>, 1,024-d <code>&lt;f4</code> L2-normalized) on CC-IN2P3 <code>gpu_h100</code>.</p>
  <table>
    <thead><tr><th>Granularity</th><th>Vectors</th><th>Coverage</th><th><code>.f32</code></th><th><code>.sqlite</code></th><th>Status</th></tr></thead>
    <tbody>
      <tr><td><code>blocks</code></td><td><strong>672,929</strong></td><td>490 / 490 PDFs</td><td>2.6 GiB</td><td>1.2 GiB</td><td><span class="badge ok">100%</span></td></tr>
      <tr><td><code>pages</code> (XY-Cut + rules)</td><td><strong>134,677</strong></td><td>27,926 pages</td><td>526 MiB</td><td>970 MiB</td><td><span class="badge ok">100%</span></td></tr>
      <tr><td><code>sentences</code> (<code>SaT</code>)</td><td><strong>1,521,092</strong></td><td>490 / 490 PDFs</td><td>5.8 GiB</td><td>615 MiB</td><td><span class="badge ok">100%</span></td></tr>
      <tr><td><code>units_all</code> (editorial)</td><td><strong>155,990</strong></td><td>490 / 490 PDFs (0 dups)</td><td>609 MiB</td><td>286 MiB</td><td><span class="badge ok">100%</span></td></tr>
      <tr><td><strong>Total</strong></td><td><strong>2,484,688</strong></td><td><strong>5 periodicals · 100%</strong></td><td><strong>9.5 GiB</strong></td><td><strong>3.1 GiB</strong></td><td><span class="badge ok">100%</span></td></tr>
    </tbody>
  </table>
</section>

<section id="s5">
  <h2>5. Stage 4 — Multimodal Contents &amp; Editorial Unit Segmentation (490 / 490)</h2>
  <p>Two-pass multimodal pipeline on ILaaS (<code>qwen-3.8-27b</code>, scan + deduplicated OCR with mandatory <code>Lnnn</code> line proofs): <strong>323 printed TOCs</strong> extracted with hierarchical sections/divisions + <strong>490 / 490 full-body passes</strong> (including <code>--sans-sommaire</code> for 167 issues without printed TOCs) → <strong>9,633 structured printed TOC entries</strong> and <strong>81,833 body editorial units</strong> across 12 standardized English genres. Printed folios are resolved to physical <code>page_pdf</code> via <code>candidate_folios.jsonl</code> with automatic &gt;30% noisy index-page filtering.</p>
</section>

<section id="s6">
  <h2>6. Stage 5 — Book Review Bibliography &amp; Multi-Catalog Alignment</h2>
  <p>Structured extraction from <code>review</code> and <code>notice</code> units aligned in cascade across 6 authority catalogs (<strong>Open Library, Internet Archive, HathiTrust, Library of Congress, BnF SRU, DNB SRU</strong>) with chronological plausibility (<code>year &lt;= review_year + 1</code>) and full provenance in <code>cited_in</code>. Accompanied by <strong>51 digitized book PDFs</strong> (42 public + 8 Apple Vision OCR'd searchable PDFs + 1 to verify) in <code>books-pdf/</code>.</p>
  <table>
    <thead><tr><th>Periodical</th><th>LLM Engine</th><th>Units</th><th>Unique Books</th><th>Aligned</th><th>Digitizations</th><th>Status</th></tr></thead>
    <tbody>
      {bib_rows}
    </tbody>
  </table>
</section>

<section id="s7">
  <h2>7. Compute &amp; Environmental Footprint (25–26 November 2026)</h2>
  <div class="callout">
    <strong>Key result:</strong> Processing all <strong>28,937 pages</strong> (layout + OCR + 2.48M BGE-M3 vectors + 490/490 editorial segmentation + multi-catalog bibliography) required <strong>~77 kWh (~4.1 kg CO₂eq operational</strong>, or <strong>~5.5–10 kg</strong> including embodied hardware) — roughly <strong>7× lower electricity emissions</strong> than running on a 380 g CO₂eq/kWh grid (~29 kg). Layout + 2.48M embeddings combined represent only <strong>0.43 kg CO₂eq</strong>; multimodal LLM inference accounts for ~85% of the budget.
  </div>
  <table>
    <thead><tr><th>Component</th><th>Measured Compute</th><th>Energy</th><th>Grid Mix</th><th>Operational CO₂eq</th></tr></thead>
    <tbody>
      <tr><td>CC-IN2P3 Layout (<code>gpu_v100</code>)</td><td>14.14 GPU-h (60 jobs)</td><td>6.4 kWh</td><td>France (52 g/kWh)</td><td><strong>0.33 kg</strong></td></tr>
      <tr><td>CC-IN2P3 BGE-M3 + <code>SaT</code></td><td>1.96 h H100 + 0.21 h V100</td><td>1.9 kWh</td><td>France (52 g/kWh)</td><td><strong>0.10 kg</strong></td></tr>
      <tr><td>Local M3 Max (OCR + rules + 8 books)</td><td>~5.5 active h (~45 W)</td><td>0.25 kWh</td><td>Potsdam (380 g/kWh)</td><td><strong>0.10 kg</strong></td></tr>
      <tr><td>ILaaS (<code>qwen-3.8-27b</code>) + Albert (<code>gemma-4-31b-it</code>)</td><td>~53,000 requests</td><td>~68 kWh</td><td>France (52 g/kWh)</td><td><strong>~3.56 kg</strong></td></tr>
      <tr><td><strong>Total Operational</strong></td><td></td><td><strong>~77 kWh</strong></td><td></td><td><strong>~4.1 kg CO₂eq</strong></td></tr>
    </tbody>
  </table>
</section>

<section id="s8">
  <h2>8. Open Evaluations &amp; Direct Links to All Project Documents</h2>
  <p><strong>Pending human-annotated evaluations for final paper submission:</strong> (1) OCR CER/WER on 60 stratified crops (3 languages × 3 classes, page-clustered bootstrap); (2) independent layout recall/fragmentation audit; (3) Recall@k &amp; MRR retrieval ablation across raw lexical, normalized lexical, and the 4 BGE-M3 granularities; (4) manual precision audit of bibliographic alignment.</p>
  <h3>Key Documentation, Schemas, Viewers &amp; Benchmark Files</h3>
  {link_list(doc_links, prefix=link_prefix)}
</section>

</main>
</body>
</html>
"""
    return html


def main():
    proj = Path("/path/to/ecomedia")
    # 1. Inside EcoMedia - papier pipeline/ (relative links go up 1 level "../")
    out_paper = proj / "EcoMedia - papier pipeline/EcoMedia-Paper-Dossier-EN.html"
    out_paper.write_text(build_html(proj, "../"), encoding="utf-8")
    # 2. At project root (relative links start directly from root "")
    out_root = proj / "EcoMedia - Paper Dossier EN.html"
    out_root.write_text(build_html(proj, ""), encoding="utf-8")
    # 3. Copy onto LaCie SSD if mounted (using exact SSD English paths!)
    ssd = Path("/path/to/release/EcoMedia-Dataset-2026-11-26/EcoMedia-Paper-Dossier-EN.html")
    if ssd.parent.exists():
        ssd.write_text(build_html(proj, "", ssd_mode=True), encoding="utf-8")
    print(f"OK: {out_paper} ({out_paper.stat().st_size / 1024 / 1024:.2f} MiB)")
    print(f"OK: {out_root}")
    if ssd.exists():
        print(f"OK: {ssd}")


if __name__ == "__main__":
    main()
