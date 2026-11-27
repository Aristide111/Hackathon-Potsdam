# Stage 1. Page layout analysis

This stage segments every page of the corpus into typed regions. Pages are rendered at 300 dpi and analysed with DocLayout-YOLO (version 0.0.4, checkpoint `doclayout_yolo_docstructbench_imgsz1024.pt`, input size 1024, confidence threshold 0.20). Each detected region is recorded with its class, its confidence score and its coordinates in both raster pixels and PDF points, together with the SHA-256 digest of the source file, so that later stages can refer to a stable location on the page.

A pilot on 120 pages drawn from the five periodicals preceded the production run, which covered 28,937 pages in 56 batches on the CC-IN2P3 computing centre and produced 806,117 regions. The classes are those of the detection model, which was trained on other kinds of documents; the precision and recall of the segmentation on this corpus have not yet been measured against independent annotation.

Before reuse, replace `/path/to/workdir` and `YOUR_ACCOUNT` in the Slurm scripts with local values.

## Files

| File | Purpose |
|---|---|
| `build_production_html.py` | Build an offline EcoMedia viewer with up to six pages per imported lot. |
| `pilot/pilot.py` | Detect all zones for one shard. Coordinates refer to the original PDF page. |
| `pilot/pilot.slurm` | Slurm array job: DocLayout-YOLO layout detection on the 120-page pilot (one shard per task). |
| `pilot/prepare.py` | Build the pilot manifest and stage the corresponding original PDFs. |
| `production/detect.py` | Detect all zones for one shard. Coordinates refer to the original PDF page. |
| `production/dispatch.py` | Submit ready layout batches as their PDF inputs arrive. |
| `production/layout.slurm` | Slurm job: DocLayout-YOLO layout detection on one production batch (manifest passed as $1). |
| `production/make_manifests.py` | Split the corpus into SHA-256-verified batch manifests (one per Slurm job) for layout detection. |


## Glossary of French file names

`traiter` process, `numero` issue, `sommaire` table of contents, `unites` editorial units, `plongements` embeddings, `phrases` sentences, `blocs` blocks, `revues` periodicals, `enchainement` job chain, `preparer` prepare, `verifier` check, `voir` / `visionneuse` viewer, `relier` link, `reconstituer` rebuild, `dedupliquer` deduplicate, `carte` map, `generer` generate, `renommer` rename, `unifier` merge, `bilan` summary, `donnees` data.

Console messages and the prompts submitted to the language models are published as they were executed; part of them is in French.
