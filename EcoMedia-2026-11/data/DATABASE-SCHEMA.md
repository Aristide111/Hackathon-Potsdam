# EcoMedia · Complete Technical & SQL Database Specification (26 November 2026)

This document is the **engineering specification** for ingesting the **EcoMedia** corpus (490 PDFs, 28,937 pages, 5 periodicals: *CoEvolution Quarterly*, *Wechselwirkung*, *Whole Earth Catalog*, *Whole Earth Review*, *La Gueule ouverte*) into a relational + vector database.

> **English SSD Release (`/path/to/release/EcoMedia-Dataset-2026-11-26/`, `15 GiB`)**: contains **only 100%-complete datasets** with all filenames, SQLite columns (`text`), and `genre` labels in English.

---

## 1. Entity-Relationship Model & Join Keys

```
documents (490)
  └──< pages (28,937)                         [PK: document_id, version_pdf, page_pdf]
         ├──< regions (806,117)               [PK: zone_id]
         │      └──< ocr_blocks (733,657)     [PK: ocr_id = zone_id:settings]
         │             └──< ocr_lines (4,439,501) [PK: line_id = ocr_id:idx]
         ├──< illustrations (70,654)          [PK: illustration_id, FK: document_id, version_pdf, page_pdf]
         ├──< blocks_meta.sqlite (672,929)    [PK: row_idx / id, extra_json.sources[].zone_id -> regions.zone_id]
         │      └──< sentences_meta.sqlite (1,521,092) [extra_json.block_id -> blocks_meta.id]
         ├──< pages_meta.sqlite (134,677)     [PK: row_idx / id, FK: document_id, version_pdf, page_pdf]
         └──< editorial_units / units_cq_meta.sqlite (24,502) [PK: row_idx / id, extra_json.unit_id]
                └──< bibliography.cited_in[]  [FK: unit_id, document_id, version_pdf, page_pdf]
                       └──> books-pdf / BOOK-CATALOGUE.json [FK: work_key]
```

---

## 2. Exact SQLite Specification (`04-embeddings-bge-m3/*_meta.sqlite`)

All 4 SQLite databases share the **exact same table DDL and indexes**, aligned 1:1 by `row_idx` with their companion binary float32 matrix `*_vectors.f32` (`BAAI/bge-m3` rev. `5617a9f61b028005a4858fdac845db406aefb181`, shape `(N, 1024)`, `<f4`, L2-normalized):

```sql
CREATE TABLE units (
    row_idx     INTEGER PRIMARY KEY,   -- 0-based index matching row row_idx in *_vectors.f32 and *_ids.json
    id          TEXT UNIQUE,           -- stable string ID of the embedded unit/chunk
    document_id TEXT,                  -- e.g. 'ecomedia:Coevolution_Quarterly:1974_CoevolutionQuarterly_1'
    version_pdf TEXT,                  -- 64-char SHA-256 of source PDF
    page_pdf    INTEGER,               -- 1-based physical PDF page number
    language    TEXT,                  -- BCP-47: 'en-US', 'fr-FR', 'de-DE' (NULL in sentences_meta, join via block_id)
    genre       TEXT,                  -- English editorial genre (populated in units_cq_meta only; NULL in blocks/pages/sentences)
    title       TEXT,                  -- Editorial unit title (populated in units_cq_meta only; NULL in blocks/pages/sentences)
    text        TEXT,                  -- Exact UTF-8 text embedded by BGE-M3
    extra_json  TEXT                   -- JSON object with level-specific provenance & join keys (see below)
);
CREATE INDEX idx_units_doc   ON units(document_id, page_pdf);
CREATE INDEX idx_units_genre ON units(genre);
```

### 2.1 Exact Column Population & `extra_json` Schema per Database

#### A. `blocks_meta.sqlite` — **672,929 rows** (`1.2 GiB`, 5 periodicals 100%)
- **Populated columns**: `row_idx`, `id` (64-char block hash), `document_id`, `version_pdf`, `page_pdf`, `language` (`en-US`: 442,809 · `fr-FR`: 179,160 · `de-DE`: 50,960), `text`, `extra_json`.
- **NULL columns**: `genre`, `title`.
- **`extra_json` structure**:
  ```json
  {
    "level": "block",
    "sources": [
      {"zone_id": "c23c6c62...b136", "ocr_id": "c23c6c62...b136:apple-vision-...", "line_ids": ["..."]}
    ]
  }
  ```

#### B. `pages_meta.sqlite` — **134,677 rows** (`970 MiB`, 27,926 ordered pages across 5 periodicals 100%)
- **Populated columns**: `row_idx`, `id` (64-char page-chunk hash), `document_id`, `version_pdf`, `page_pdf`, `language` (`en-US`: 81,551 · `fr-FR`: 39,309 · `de-DE`: 13,817), `text`, `extra_json`.
- **NULL columns**: `genre`, `title`.
- **`extra_json` structure**:
  ```json
  {
    "level": "page",
    "sources": [{"zone_id": "...", "ocr_id": "...", "label": "plain text"}]
  }
  ```
- **Method**: figure-masked rule detection + column-first XY-Cut + nested box deduplication + 413,088 corpus-level hyphen resolutions + captions separated.

#### C. `sentences_meta.sqlite` — **1,521,092 rows** (`615 MiB`, 5 periodicals 100%)
- **Populated columns**: `row_idx`, `id` (`<block_id>:s000`), `text`, `extra_json`.
- **NULL columns**: `document_id`, `version_pdf`, `page_pdf`, `language`, `genre`, `title` — **join to `blocks_meta.sqlite` via `json_extract(extra_json, '$.block_id') = blocks.id`** to retrieve `document_id`, `version_pdf`, `page_pdf`, `language`, and `zone_id`!
- **`extra_json` structure**:
  ```json
  {
    "block_id": "870b30131cb11f858494563867bd97e77096130428f089c4165c310f7a7e2176",
    "start": 0,
    "end": 160
  }
  ```
  (`start` and `end` are character offsets of the sentence inside `blocks.text`.)

#### D. `units_cq_meta.sqlite` — **24,502 rows** (`46 MiB`, *CoEvolution Quarterly* 41/41 100%)
- **Populated columns**: `row_idx`, `id` (`<version_pdf>:numero-v1:p0002:u01:c00`), `document_id`, `version_pdf`, `page_pdf`, `language` (`en-US`), `genre`, `title`, `text`, `extra_json`.
- **Genre distribution (12 standardized English genres)**:
  `article` (10,869), `review` (4,317), `advertisement` (1,632), `fiction` (1,551), `notice` (1,550), `letter` (1,513), `interview` (1,141), `column` (837), `contents` (409), `poem` (338), `other` (275), `editorial` (69).
- **`extra_json` structure**:
  ```json
  {
    "unit_id": "25a2d69c...a3:numero-v1:p0002:u01",
    "chunk_index": 0,
    "authors": ["Stewart Brand"],
    "reviewed_work_authors": ["Rachel Carson"]
  }
  ```

### 2.2 Ready-to-Run SQL Queries (SQLite)

```sql
-- 1. Attach blocks_meta.sqlite to enrich a sentence hit (row_idx = 42) with document, page, language & zone_id
ATTACH DATABASE 'blocks_meta.sqlite' AS blk;

SELECT s.row_idx, s.id, s.text,
       b.document_id, b.version_pdf, b.page_pdf, b.language,
       json_extract(s.extra_json, '$.block_id') AS block_id,
       json_extract(s.extra_json, '$.start')    AS char_start,
       json_extract(s.extra_json, '$.end')      AS char_end
FROM units s
JOIN blk.units b ON b.id = json_extract(s.extra_json, '$.block_id')
WHERE s.row_idx = 42;

-- 2. Filter CoEvolution Quarterly book reviews by reviewer or reviewed author
SELECT document_id, page_pdf, title,
       json_extract(extra_json, '$.authors')               AS reviewers,
       json_extract(extra_json, '$.reviewed_work_authors') AS reviewed_authors
FROM units
WHERE genre = 'review'
  AND json_extract(extra_json, '$.reviewed_work_authors') LIKE '%Bateson%';
```

---

## 3. Detailed OCR Pivot Schema (`02-ocr-pivots/*.jsonl.gz` · schema `ecomedia-ocr-1`)

All 5 tables are gzip-compressed JSONL (`954 MiB` total; readable directly via Python `gzip.open`, DuckDB `read_json_auto`, or Polars).

### Coordinate Conventions
- **`bbox_pdf_pt` (`[x0, y0, x1, y1]`)**: PyMuPDF PDF points (`72 pt/in`), **top-left origin** on the rotated page (`page.rect`). Use this directly for PDF highlighting.
- **`bbox_px` / `bbox_crop_px` (`[x0, y0, x1, y1]`)**: 300 dpi raster pixels, **top-left origin** (full page in `regions`, zone crop in `ocr_lines`).
- **`bbox_normalized` (`[x0, y0, x1, y1]`)**: `[0, 1]` relative to page width/height, **top-left origin**.
- **`bbox_vision` (`[minX, minY, maxX, maxY]`)**: Apple Vision native `[0, 1]`, **bottom-left origin** (kept for provenance).

### Reference SQL DDL for Ingesting OCR Pivots (PostgreSQL / SQLite)

```sql
-- 1. documents.jsonl.gz (490 rows)
CREATE TABLE documents (
    document_id TEXT NOT NULL,
    version_pdf TEXT NOT NULL,        -- 64-char SHA-256
    title       TEXT NOT NULL,        -- periodical series name
    filename    TEXT NOT NULL,
    total_pages INTEGER NOT NULL,
    PRIMARY KEY (document_id, version_pdf)
);

-- 2. pages.jsonl.gz (28,937 rows)
CREATE TABLE pages (
    document_id               TEXT NOT NULL,
    version_pdf               TEXT NOT NULL,
    page_pdf                  INTEGER NOT NULL, -- 1-based physical PDF page
    status                    TEXT NOT NULL,
    width_px                  INTEGER NOT NULL,
    height_px                 INTEGER NOT NULL,
    dpi                       INTEGER NOT NULL, -- 300
    rotation                  INTEGER NOT NULL, -- 0, 90, 180, 270
    cropbox_json              TEXT NOT NULL,    -- [x0, y0, x1, y1] pt
    mediabox_json             TEXT NOT NULL,    -- [x0, y0, x1, y1] pt
    pixel_to_pymupdf_json     TEXT NOT NULL,    -- 6-float affine matrix
    checkpoint_sha256         TEXT NOT NULL,
    zones_count               INTEGER NOT NULL,
    PRIMARY KEY (document_id, version_pdf, page_pdf),
    FOREIGN KEY (document_id, version_pdf) REFERENCES documents(document_id, version_pdf)
);

-- 3. regions.jsonl.gz (Mac: zones.jsonl · 806,117 rows)
CREATE TABLE regions (
    zone_id              TEXT PRIMARY KEY,      -- 64-char hash
    document_id          TEXT NOT NULL,
    version_pdf          TEXT NOT NULL,
    page_pdf             INTEGER NOT NULL,
    label                TEXT NOT NULL,         -- plain text, title, figure, figure_caption, table, table_caption, table_footnote, abandon, isolate_formula, formula_caption
    class_id             INTEGER NOT NULL,
    score                REAL NOT NULL,
    bbox_px_json         TEXT NOT NULL,         -- [x0, y0, x1, y1] at 300 dpi
    bbox_pdf_pt_json     TEXT NOT NULL,         -- [x0, y0, x1, y1] PDF pt (top-left)
    bbox_normalized_json TEXT NOT NULL,         -- [x0, y0, x1, y1] in [0,1]
    FOREIGN KEY (document_id, version_pdf, page_pdf) REFERENCES pages(document_id, version_pdf, page_pdf)
);
CREATE INDEX idx_regions_page ON regions(document_id, page_pdf);

-- 4. ocr_blocks.jsonl.gz (Mac: blocs_ocr.jsonl · 733,657 rows)
CREATE TABLE ocr_blocks (
    ocr_id              TEXT PRIMARY KEY,       -- <zone_id>:<settings>
    zone_id             TEXT NOT NULL,
    document_id         TEXT NOT NULL,
    version_pdf         TEXT NOT NULL,
    page_pdf            INTEGER NOT NULL,
    label               TEXT NOT NULL,
    language            TEXT NOT NULL,          -- en-US, fr-FR, de-DE
    engine              TEXT NOT NULL,          -- 'Apple Vision'
    settings            TEXT NOT NULL,          -- 'apple-vision-accurate-correction-300dpi-v1'
    revision            INTEGER,
    status              TEXT NOT NULL,
    error               TEXT,
    text_raw            TEXT,                   -- with original printed line breaks
    text_normalized     TEXT,                   -- continuous rejoined text
    source_spans_json   TEXT,                   -- [{"line_id": str, "start": int, "end": int}, ...]
    joins_json          TEXT,                   -- [{"offset": int, "candidate": str, "decision": str}, ...]
    crop_geometry_json  TEXT,                   -- {"width": int, "height": int, "crop_to_pdf": [6 floats]}
    FOREIGN KEY (zone_id) REFERENCES regions(zone_id)
);
CREATE INDEX idx_ocr_blocks_zone ON ocr_blocks(zone_id);

-- 5. ocr_lines.jsonl.gz (Mac: lignes_ocr.jsonl · 4,439,501 rows)
CREATE TABLE ocr_lines (
    line_id           TEXT PRIMARY KEY,         -- <ocr_id>:<line_idx>
    ocr_id            TEXT NOT NULL,
    zone_id           TEXT NOT NULL,
    document_id       TEXT NOT NULL,
    version_pdf       TEXT NOT NULL,
    page_pdf          INTEGER NOT NULL,
    text              TEXT NOT NULL,
    confidence        REAL,                     -- 0..1
    bbox_vision_json  TEXT NOT NULL,            -- [minX, minY, maxX, maxY] bottom-left [0,1]
    bbox_crop_px_json TEXT NOT NULL,            -- [x0, y0, x1, y1] zone crop px
    bbox_pdf_pt_json  TEXT NOT NULL,            -- [x0, y0, x1, y1] PDF pt (top-left)
    FOREIGN KEY (ocr_id) REFERENCES ocr_blocks(ocr_id)
);
CREATE INDEX idx_ocr_lines_ocr ON ocr_lines(ocr_id);
```

---

## 4. Illustrations, Bibliography & Book PDFs Schemas

### 4.1 `03-illustrations-alignment/illustrations-pages.jsonl` (70,654 rows, 44 MiB)
- **PK**: `illustration_id` (UUID) · **FK**: `(document_id, version_pdf, page_pdf)`.
- **Fields**: `illustration_id`, `document_id`, `version_pdf`, `page_pdf`, `source_pdf_name`, `image_filename`, `geometry_basis` (`"historic_page_raster"`), `dpi` (`300`), `page_width_px`, `page_height_px`, plus bounding box coordinates from Potsdam's `metadata.csv`.

### 4.2 `05-coevolution-quarterly-complete/bibliography/coevolution_bibliography_deduplicated.jsonl` (2,032 rows)
- **PK**: `work_key` (Open Library `/works/OL...W` or normalized `title|surname`).
- **Fields**: `work_key`, `canonical_title`, `canonical_authors` (list[str]), `canonical_year` (int|null), `canonical_publisher`, `canonical_place`, `isbn`, `lccn`, `oclc`, `authority` (`openlibrary`, `ia`, `hathitrust`, `loc`, `bnf`, `dnb`, `null`), `alignment_status` (`aligned_high`, `aligned_ambiguous`, `ocr_only`), `digitization_status` (`open_download`, `ia_borrow`, `hathi_search_only`, `none`), `ia` (`{"ia_id", "url", "status", "pdf_url"}`), `hathitrust`, `url`, and **`cited_in`** (list of provenance objects):
  ```json
  {
    "document_id": "ecomedia:Coevolution_Quarterly:1975_CoevolutionQuarterly_2",
    "version_pdf": "1b89463c...289d",
    "page_pdf": 91,
    "unit_id": "1b89463c...289d:numero-v1:p0091:u05",
    "genre": "review",
    "review_year": 1975,
    "reviewer": ["J. Baldwin"],
    "page_illustrations": ["7c7e9ccd-...", "1e00bd2f-..."]
  }
  ```

### 4.3 `05-coevolution-quarterly-complete/books-pdf/BOOK-CATALOGUE.csv` & `.json` (51 rows)
- **Fields**: `file` (Zotero-formatted filename `Author Year Short title.pdf`), `origin` (`public` | `loan_ocr` | `to_verify`), `size_mb`, `canonical_authors`, `canonical_year`, `canonical_title`, `ia_id`, `work_key` (joins to `bibliography.work_key`).

---

## 5. Quick Python Vector + SQLite Loader

```python
import json, sqlite3, numpy as np
from pathlib import Path

idx = Path("04-embeddings-bge-m3")
name = "sentences"  # "blocks", "pages", "sentences", or "units_cq"
man = json.loads((idx / f"{name}_manifest.json").read_text())
vecs = np.memmap(idx / f"{name}_vectors.f32", dtype="<f4", mode="r", shape=(man["count"], 1024))
conn = sqlite3.connect(idx / f"{name}_meta.sqlite")

# For sentences, attach blocks_meta.sqlite to get document_id, page_pdf, language:
if name == "sentences":
    conn.execute(f"ATTACH DATABASE '{idx / 'blocks_meta.sqlite'}' AS blk")
```

---

## 6. Compute & Environmental Footprint (25–26 November 2026)
- **CC-IN2P3 (France, ~52 g CO₂eq/kWh, PUE 1.30)**: Layout `gpu_v100` = `14.14 GPU-h` (`6.4 kWh`, `0.33 kg CO₂eq`); BGE-M3 + `SaT` `gpu_h100` = `1.96 GPU-h` (`1.8 kWh`, `0.09 kg CO₂eq`).
- **Local Apple Silicon M3 Max (Potsdam, ~380 g CO₂eq/kWh)**: Apple Vision OCR + rules + 8 books = `~0.25 kWh` (`0.10 kg CO₂eq`).
- **LLM inference (ILaaS `qwen-3.8-27b` + Albert `gemma-4-31b-it`, France ~52 g CO₂eq/kWh)**: ~38,000 requests ≈ `~61 kWh` (`~3.15 kg CO₂eq`).
- **Total operational**: `~70 kWh` / **`~3.7 kg CO₂eq`** (or **`~5–9 kg CO₂eq`** including embodied hardware manufacturing — ~7× lower electricity emissions than running on a German/US cloud grid).
