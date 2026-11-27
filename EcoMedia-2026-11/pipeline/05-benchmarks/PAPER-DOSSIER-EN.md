# EcoMedia · From Digitized Periodical Page to Verifiable Multimodal Knowledge Base
**Technical & Methodological Dossier for the Paper (26 November 2026)**

---

## Abstract / Scope of the Paper

This dossier documents the end-to-end processing pipeline developed for the **EcoMedia** corpus — **490 digitized issues (28,937 pages)** spanning five countercultural and ecological periodicals in **French, German, and English** (1968–2003). The pipeline transforms raw page scans into a **fully verifiable, multi-granularity relational and vector database** where every retrieved sentence, block, page, editorial unit, or bibliographic reference traces back to its exact PDF page and bounding box via SHA-256 document versioning.

The paper can analyze four interconnected methodological contributions:
1. **Separating layout detection, OCR, reading-order reconstruction, and editorial segmentation** — rather than collapsing them into a single black-box VLM pass — while preserving lossless geometric provenance (`ecomedia-ocr-1`).
2. **Multi-granularity dense retrieval (`BAAI/bge-m3`, 2,484,688 vectors)** across four complementary levels — *blocks*, *ordered pages*, *multilingual sentences (`SaT`)*, and *editorial units* — enabling controlled retrieval ablation studies on historical multilingual print.
3. **Multimodal editorial reconstruction (490/490 issues)** combining printed table-of-contents parsing with full-page body segmentation (`Qwen 3.8 27B`), OCR line-proof validation (`Lnnn`), and folio-to-PDF resolution.
4. **Frugal, low-carbon public research computing**: combining local Apple Silicon OCR, French public HPC (`CC-IN2P3`), and sovereign academic/public LLM endpoints (`ILaaS`, `Albert`) to process 28,937 pages for **~3.7 kg CO₂eq operational** (**~5–9 kg** including embodied hardware).

---

## 1. Corpus & Historical Illustration Baseline

| Periodical | Language | Source PDFs | PDF Pages | Layout Pilot Pages | OCR Pilot Crops | Potsdam Illustrations Linked |
|---|---|---:|---:|---:|---:|---:|
| *La Gueule ouverte* | French (`fr-FR`) | 314 | 6,179 | 24 | 30 | linked (24,090 pages total) |
| *Wechselwirkung* | German (`de-DE`) | 45 | 2,952 | 24 | 30 | linked |
| *CoEvolution Quarterly* | English (`en-US`) | 41 | 6,296 | 24 | 30 | linked |
| *Whole Earth Catalog* | English (`en-US`) | 24 | 4,508 | 24 | 30 | linked |
| *Whole Earth Review* | English (`en-US`) | 66 | 9,002 | 24 | 30 | linked |
| **Total** | **FR / DE / EN** | **490** | **28,937** | **120** | **150** | **70,654 UUIDs / 490 PDFs** |

- **Potsdam baseline integration**: Prior work extracted **70,654 illustration crops** (`metadata.csv`, Poppler 300 dpi) with SigLIP2 visual/text embeddings. Our pipeline verified a 1:1 SHA-256 physical link (`illustrations-pages.jsonl`, 44 MiB) mapping every illustration UUID to `(document_id, version_pdf, page_pdf)` across 24,090 pages, while extending layout retention to all textual classes (`title`, `plain text`, `figure_caption`, `table`, `table_caption`, `table_footnote`).
- **Pilot sampling**: The layout pilot sampled 6 PDFs per periodical × 4 pages (first, last, two internal pages = 120 pages, 2,026 regions). The paired OCR pilot sampled 150 crops across 28 pages (90 text blocks, 40 titles, 20 captions; 30 crops per periodical).

---

## 2. Stage 1 — Distributed Page Layout Detection (DocLayout-YOLO)

- **Configuration**: `doclayout-yolo 0.0.4`, checkpoint `doclayout_yolo_docstructbench_imgsz1024.pt` (SHA-256 logged in every page record), `imgsz=1024`, confidence threshold `0.20`, FP16, PyMuPDF 300 dpi rendering.
- **Pilot timing** (4 Slurm `gpu_v100` jobs × 30 pages on CC-IN2P3): wall time 14 min 31 s to 16 min 42 s; internal medians **1.382 s/page** rendering and **0.035 s/page** inference.
- **Full production**: 28,937 pages split into **56 SHA-256-verified batches** (≤ 520 pages/batch) on CC-IN2P3 `gpu_v100`:
  - **28,937 / 28,937 pages completed (100%, 0 page errors)**.
  - **806,117 typed regions** exported with both 300 dpi raster (`bbox_px`) and PyMuPDF PDF-point (`bbox_pdf_pt`, top-left origin) coordinates.
  - **Total compute**: **14.14 GPU-hours** (`gpu_v100`, 60 jobs including pilot).

### Pilot Region Distribution (120 pages, 2,026 predicted regions)
| Periodical | Titles | Text Blocks | Figures | Captions | Abandon | Other |
|---|---:|---:|---:|---:|---:|---:|
| *CoEvolution Quarterly* | 29 | 165 | 24 | 7 | 42 | 1 |
| *La Gueule ouverte* | 66 | 373 | 37 | 9 | 39 | 2 |
| *Wechselwirkung* | 44 | 174 | 20 | 6 | 39 | 1 |
| *Whole Earth Catalog* | 77 | 335 | 57 | 14 | 34 | 3 |
| *Whole Earth Review* | 72 | 262 | 59 | 7 | 28 | 0 |
| **Total** | **288** | **1,309** | **197** | **43** | **182** | **7** |

---

## 3. Stage 2 — OCR Benchmark & Production (Apple Vision vs. LightOnOCR 2)

Both engines processed the exact same **150 crops** (300 dpi, 2 pt margin). Apple Vision ran locally on Apple Silicon (`.accurate`, language correction enabled, per-periodical BCP-47 `fr-FR`/`de-DE`/`en-US`). LightOnOCR 2 (`lightonocr-2-1b`) ran remotely on Albert API (timings include network round-trip, excluding pacing sleep).

| Region Class | Crops / Engine | Apple Vision Median (s) | LightOnOCR 2 Median (s) | Vision Empty | LightOnOCR Empty |
|---|---:|---:|---:|---:|---:|
| Title | 40 | **0.045** | 0.365 | 2 | 0 |
| Text block | 90 | **0.065** | 0.745 | 0 | 0 |
| Figure caption | 20 | **0.041** | 0.642 | 2 | 0 |
| **Overall** | **150** | **0.059** (P95: 0.125) | **0.626** (P95: 1.666) | **4** | **0** |

- **Key qualitative finding**: Two LightOnOCR 2 responses entered symbol-repetition loops until hitting the generation limit (on crops where Apple Vision correctly returned empty text), demonstrating why non-empty response rate must not be conflated with usable transcription quality.
- **Engine selection**: Apple Vision was selected for production based on **10× lower latency**, **native line-level bounding boxes** (essential for PDF highlighting), and **zero generation-loop failures**.
- **Full-corpus production** (local MacBook Pro M3 Max, 6–12 workers with 180 s batch / 30 s per-zone timeout protection):
  - **28,937 / 28,937 pages completed (100%)** in ~5.5 active hours.
  - **733,657 OCR blocks** and **4,439,501 OCR lines** published as 5 relational JSONL pivots (`ecomedia-ocr-1`, 5.4 GiB raw / **954 MiB** gzipped).
  - Each block stores `text_raw`, `text_normalized`, `source_spans` (`[{"line_id", "start", "end"}]`), `joins` (hyphenation audit log), and `crop_geometry` (`crop_to_pdf` affine matrix). Coordinate round-tripping was verified across all 4 PDF rotations (`0°/90°/180°/270°`) and 5 relocated/renamed PDF navigation tests.

---

## 4. Stage 3 — Reading Order, Hyphenation & Multi-Granularity Dense Embeddings

Because DocLayout-YOLO outputs unordered region boxes, building coherent passages above the block level required explicit structural reconstruction:

1. **Reading order (Phase 1 — Ordered Pages)**: Visual inspection of multi-column catalog spreads (e.g., *Whole Earth Catalog* 1968, p. 10) revealed mid-page horizontal black rules dividing independent multi-column notices. We implemented **figure/table-masked rule detection** (preventing illustration lines from triggering false dividers), **column-first XY-Cut**, **nested-box deduplication**, and **separate caption extraction** (`figure_caption`, `table_caption`, `table_footnote` kept outside the main text flow). Validated via an offline visual HTML inspector (`Visionneuse ordre de lecture.html`).
2. **Corpus-level hyphenation resolution**: Using a corpus vocabulary frequency table built across all 28,937 pages, **413,088 line-end hyphenated words** were resolved across FR/DE/EN.
3. **Multilingual sentence segmentation (Phase 2 — `SaT`)**: Rather than brittle punctuation regexes (which fail on unpunctuated historical OCR), we deployed **`SaT` (`wtpsplit` `sat-3l-sm`, EMNLP 2024)** directly on CC-IN2P3 `gpu_h100` in a single fused GPU pass with `BAAI/bge-m3`, processing all 28,937 pages in **~36 s–60 s per shard** (vs. ~5.5 h projected on CPU).

### Complete BGE-M3 Vector Indexes (`BAAI/bge-m3`, rev. `5617a9f6`, 1,024-d `<f4` L2-normalized)
| Granularity | Vectors | Coverage | `.f32` Size | `.sqlite` Size | Compute (CC-IN2P3) |
|---|---:|---|---:|---:|---|
| **`blocks`** | **672,929** | 490 / 490 PDFs (100%) | 2.6 GiB | 1.2 GiB | `gpu_h100` (9 shards) |
| **`pages`** | **134,677** | 27,926 pages (100%) | 526 MiB | 970 MiB | `gpu_h100` (3 shards) |
| **`sentences`** (`SaT`) | **1,521,092** | 490 / 490 PDFs (100%) | 5.8 GiB | 615 MiB | `gpu_h100` (9 shards) |
| **`units_all`** (editorial) | **155,990** | 490 / 490 PDFs (100%, 0 dups) | 609 MiB | 286 MiB | `gpu_h100` + `gpu_v100` |
| **Total** | **2,484,688** | **5 periodicals · 100%** | **9.5 GiB** | **3.1 GiB** | **1.96 GPU-h H100 + 0.21 GPU-h V100** |

---

## 5. Stage 4 — Multimodal Contents & Editorial Unit Segmentation (Qwen 3.8 27B)

To recover article boundaries, shared-folio notices, authorship, and editorial genres, we implemented a two-pass multimodal pipeline on **ILaaS (`qwen-3.8-27b`)** supplying both the page facsimile and deduplicated OCR with line IDs (`Lnnn`), enforcing strict OCR-proof validation (every extracted item must cite valid `Lnnn` IDs):

- **Pass 1 (`--sommaire-seul`, 490/490 scanned)**: Extracted **323 validated printed tables of contents** (*CoEvolution Quarterly* 41/41, *Wechselwirkung* 45/45, *Whole Earth Review* 66/66, *Whole Earth Catalog* 17/24, *La Gueule ouverte* 154/314), preserving printed hierarchical sections/divisions (`WHOLE SYSTEMS`, `LAND USE`, `Politics`, etc.).
- **Pass 2 (Full-body segmentation, 490/490 issues)**: Processed all 28,937 pages — including direct `--sans-sommaire` passes for the 167 issues without printed TOCs — producing **81,833 editorial units** classified into 12 standardized English genres (`article`, `review`, `notice`, `letter`, `column`, `interview`, `editorial`, `fiction`, `poem`, `advertisement`, `contents`, `other`), separating *reviewers* from *authors of reviewed works*.
- **Folio-to-PDF resolution**: Printed folios from `candidate_folios.jsonl` were mapped to physical `page_pdf` (with per-issue median-offset fallback and automatic >30% frequency filtering to eliminate noisy back-of-book index pages), powering an offline interactive HTML browser (`EcoMedia-TOC-Browser-2026-11-26.html`, 490 issues, 9,633 structured printed TOC rows, direct `#page=N` PDF links).

---

## 6. Stage 5 — Book Review Bibliography & Multi-Catalog Authority Alignment

Every unit classified as `review` (`compte_rendu`) or `notice` is passed to a structured bibliographic extraction and cascade authority-alignment pipeline (**Open Library → Internet Archive → HathiTrust → Library of Congress → BnF SRU → DNB SRU**) with a chronological plausibility constraint (`year <= review_year + 1`) and symmetric Jaccard filtering on 1-word titles. Every deduplicated work preserves full provenance in `cited_in` (`document_id`, `version_pdf`, `page_pdf`, `unit_id`, `genre`, `review_year`, `reviewer`, `page_illustrations`) and digitization availability (`open_download`, `ia_borrow`, `hathi_search_only`, `none`).

| Periodical | LLM Engine | Units Processed | Unique Books | Catalog-Aligned | Digitizations (`open` / `ia_borrow`) | Status |
|---|---|---:|---:|---:|---|---|
| *CoEvolution Quarterly* | ILaaS `qwen-3.8-27b` | 3,698 / 3,698 | **2,032** | **85.8%** | 65 / 1,058 | **100% Complete** |
| *Wechselwirkung* | Albert `gemma-4-31b-it` | 959 / 959 | **496** | **63.5%** | 1 / 22 | **100% Complete** |
| *La Gueule ouverte* | Albert `gemma-4-31b-it` | 3,294 / 3,301 | **353** | **53.5%** | 3 / 20 | **Complete** |
| *Whole Earth Review* | Albert + ILaaS | 6,601 / 6,601 | **3,588** | **74.8%** | 54 / 1,813 | **100% Complete** |
| *Whole Earth Catalog* | ILaaS `qwen-3.8-27b` | *~8,500 / 11,446* | *~4,300+* | *~64%+* | *~80 / 1,500+* | *Finishing (~20 min)* |

- **Digitized book library (`books-pdf/`)**: 51 books retrieved for *CoEvolution Quarterly* (42 public PDFs + 8 scanned image sets converted into searchable PDFs with invisible Apple Vision OCR text layers + 1 to verify), standardized under the Zotero naming scheme (`Author Year Short title.pdf`) with `BOOK-CATALOGUE.csv`/`.json`.

---

## 7. Compute & Environmental Footprint (25–26 November 2026)

Using exact Slurm `sacct` GPU-hours on CC-IN2P3, measured local runtime on Apple Silicon, and French/German grid carbon intensities (RTE/ADEME France `~52 g CO₂eq/kWh`, Germany `~380 g CO₂eq/kWh`, datacenter PUE `1.30`):

| Component | Measured Compute | Estimated Energy | Grid Mix | Operational CO₂eq |
|---|---|---:|---|---:|
| CC-IN2P3 Layout (`gpu_v100`) | **14.14 GPU-h** (60 jobs) | 6.4 kWh | France (52 g/kWh) | **0.33 kg** |
| CC-IN2P3 BGE-M3 + `SaT` (`gpu_h100`/`v100`) | **1.96 h H100 + 0.21 h V100** | 1.9 kWh | France (52 g/kWh) | **0.10 kg** |
| Local MacBook Pro M3 Max (OCR + rules + 8 books) | ~5.5 active h (~45 W) | 0.25 kWh | Potsdam (380 g/kWh) | **0.10 kg** |
| ILaaS (`qwen-3.8-27b`, multimodal + biblio) | ~45,000 requests | ~65 kWh *(40–110)* | France (52 g/kWh) | **~3.4 kg** *(2.1–5.7)* |
| Albert (`gemma-4-31b-it`, DINUM) | ~8,000 text requests | ~3 kWh | France (52 g/kWh) | **~0.16 kg** |
| **Total Operational (Electricity)** | | **~77 kWh** | | **~4.1 kg CO₂eq** |

- **Lifecycle estimate** (adding +30–50% embodied server/GPU manufacturing): **~5.5–10 kg CO₂eq** for the entire 28,937-page corpus.
- **Architectural takeaway**: Running OCR locally on Apple Silicon (`0.25 kWh`) and executing GPU/LLM workloads on French public infrastructures (`52 g/kWh`) reduced operational electricity emissions by **~7×** compared to running the same pipeline on a ~380 g/kWh grid (~29 kg CO₂eq electricity alone). Multimodal LLM body segmentation accounts for ~85% of the total carbon budget, whereas layout detection + 2.48M BGE-M3 embeddings combined represent only `0.43 kg CO₂eq`.

---

## 8. Open Evaluations & Reproducibility Assets

### Evaluations Pending for Final Paper Submission
1. **OCR accuracy (CER / WER)**: Manual diplomatic + normalized ground truth on 60 stratified pilot crops (3 languages × 3 region types), with page-clustered bootstrap confidence intervals.
2. **Layout recall & fragmentation**: Independent ground-truth bounding boxes on a stratified page sample to separate layout misses/merges from OCR transcription errors.
3. **Retrieval ablation (Recall@k, MRR)**: Annotated multilingual query set (proper nouns, captions, hyphenated terms, paraphrased topics, multi-page articles) comparing lexical raw vs. normalized OCR and BGE-M3 across all 4 granularities (`blocks`, `pages`, `sentences`, `units_all`), evaluating both passage relevance and PDF highlight accuracy.
4. **Bibliographic precision/recall**: Stratified manual audit of `aligned_high`, `aligned_ambiguous`, and `ocr_only` across the 5 periodicals.

### Reproducibility & Release Files
- **English SSD Release (`/path/to/release/EcoMedia-Dataset-2026-11-26/`, 40 GiB)**: `README.md`, `DATABASE-SCHEMA.md`, `EcoMedia-Briefing-2026-11-26.html`, `EcoMedia-TOC-Browser-2026-11-26.html`, `corpus/pdfs/`, `01-layout/`, `02-ocr-pivots/`, `03-illustrations-alignment/`, `04-embeddings-bge-m3/`, `05-editorial-units-and-tocs/`, `06-bibliographies-and-books/`.
- **Benchmark CSVs & figures (`EcoMedia - papier pipeline/`)**: `donnees/*.csv`, `figures/*.png` & `.svg`, `figures-english.R`, `preparer_benchmarks.py`, `bilan-central.py`.
- **Operational log**: `documentation/traitement-corpus/JOURNAL.md`.
