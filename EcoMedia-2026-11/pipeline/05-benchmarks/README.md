# Benchmarks and technical dossier

This directory contains the measurements on which the methodological choices rest, and the scripts that reproduce the corresponding tables and figures. `PAPER-DOSSIER-EN.md` gives the technical account of the whole processing chain: corpus, configuration of each stage, volumes produced, measured compute time, an estimate of the associated energy use and emissions, and the evaluations that remain to be carried out.

The `data/` subdirectory holds the tabular results of the two pilots: the layout pilot (120 pages, 2,026 predicted regions) and the paired OCR benchmark (150 regions transcribed by two engines). The tables contain identifiers, classes and timings, and no transcribed text.

## Files

| File | Purpose |
|---|---|
| `bilan-central.py` | Generate the offline EcoMedia pipeline briefing in strict operational order (26 November 2026). |
| `figures-english.R` | Benchmark figures (English labels): OCR latency by engine and by region class, layout region types, rendering and inference time. Reads the CSV files prepared by preparer_benchmarks.py. |
| `figures.R` | Benchmark figures (French labels): OCR latency by engine and by region class, layout region types, rendering and inference time. Reads the CSV files prepared by preparer_benchmarks.py. |
| `generer_dossier_papier_html.py` | Generate the standalone, printable English EcoMedia Paper Dossier HTML with embedded figures and direct links to all docs, CSVs, scripts, and viewers. |
| `preparer_benchmarks.py` | Rebuild the tabular benchmark inputs from the two published pilots. |


## Glossary of French file names

`traiter` process, `numero` issue, `sommaire` table of contents, `unites` editorial units, `plongements` embeddings, `phrases` sentences, `blocs` blocks, `revues` periodicals, `enchainement` job chain, `preparer` prepare, `verifier` check, `voir` / `visionneuse` viewer, `relier` link, `reconstituer` rebuild, `dedupliquer` deduplicate, `carte` map, `generer` generate, `renommer` rename, `unifier` merge, `bilan` summary, `donnees` data.

Console messages and the prompts submitted to the language models are published as they were executed; part of them is in French.
