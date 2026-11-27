# Benchmarks and figures

| File | Purpose |
|---|---|
| `bilan-central.py` | Generate the offline EcoMedia pipeline briefing in strict operational order (26 November 2026). |
| `figures-english.R` | Benchmark figures (English labels): OCR latency by engine and by region class, layout region types, rendering and inference time. Reads the CSV files prepared by preparer_benchmarks.py. |
| `figures.R` | Benchmark figures (French labels): OCR latency by engine and by region class, layout region types, rendering and inference time. Reads the CSV files prepared by preparer_benchmarks.py. |
| `generer_dossier_papier_html.py` | Generate the standalone, printable English EcoMedia Paper Dossier HTML with embedded figures and direct links to all docs, CSVs, scripts, and viewers. |
| `preparer_benchmarks.py` | Rebuild the tabular benchmark inputs from the two published pilots. |

## French file names: glossary

`traiter` process, `numero` issue, `sommaire` table of contents, `unites` editorial units, `plongements` embeddings, `phrases` sentences, `blocs` blocks, `revues` periodicals, `enchainement` job chain, `preparer` prepare, `verifier` check, `voir` / `visionneuse` viewer, `relier` link, `reconstituer` rebuild, `dedupliquer` deduplicate, `carte` map, `generer` generate, `renommer` rename, `unifier` merge, `bilan` summary, `donnees` data.

On-screen messages and the prompts sent to the language models are kept exactly as they were run; some are in French.
