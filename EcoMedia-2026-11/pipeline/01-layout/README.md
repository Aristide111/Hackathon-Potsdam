# Stage 1: page layout detection

Layout detection with DocLayout-YOLO on the CC-IN2P3 computing centre (Slurm).

- `pilot/`: 120-page pilot (prepare.py, pilot.py, pilot.slurm).
- `production/`: full corpus, 28,937 pages in 56 batches (make_manifests.py, detect.py, dispatch.py, layout.slurm).
- `build_production_html.py`: offline viewer of the results.

Configuration: doclayout-yolo 0.0.4, checkpoint doclayout_yolo_docstructbench_imgsz1024.pt, imgsz 1024, confidence 0.20, 300 dpi rendering. Replace `/path/to/workdir` and `YOUR_ACCOUNT` with your own values.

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

## French file names: glossary

`traiter` process, `numero` issue, `sommaire` table of contents, `unites` editorial units, `plongements` embeddings, `phrases` sentences, `blocs` blocks, `revues` periodicals, `enchainement` job chain, `preparer` prepare, `verifier` check, `voir` / `visionneuse` viewer, `relier` link, `reconstituer` rebuild, `dedupliquer` deduplicate, `carte` map, `generer` generate, `renommer` rename, `unifier` merge, `bilan` summary, `donnees` data.

On-screen messages and the prompts sent to the language models are kept exactly as they were run; some are in French.
