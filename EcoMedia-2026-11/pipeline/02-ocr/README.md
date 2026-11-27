# Stage 2: OCR by region (Apple Vision)

| File | Purpose |
|---|---|
| `traiter.py` | Recognize local layout pages and export interoperable UTF-8 pivots. |
| `traiter_parallele.py` | Recognize local layout pages and export interoperable UTF-8 pivots. |
| `vision.swift` | Apple Vision OCR helper: reads manifest.json (zone id, crop path, language), runs accurate text recognition with language correction on every crop and prints line-level results with bounding boxes. |

## French file names: glossary

`traiter` process, `numero` issue, `sommaire` table of contents, `unites` editorial units, `plongements` embeddings, `phrases` sentences, `blocs` blocks, `revues` periodicals, `enchainement` job chain, `preparer` prepare, `verifier` check, `voir` / `visionneuse` viewer, `relier` link, `reconstituer` rebuild, `dedupliquer` deduplicate, `carte` map, `generer` generate, `renommer` rename, `unifier` merge, `bilan` summary, `donnees` data.

On-screen messages and the prompts sent to the language models are kept exactly as they were run; some are in French.
