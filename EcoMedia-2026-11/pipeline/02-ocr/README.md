# Stage 2. Optical character recognition by region

This stage transcribes each textual region separately, in the language of its periodical (French, German or English), with the Apple Vision framework in its accurate mode. Recognition by region preserves the correspondence between a transcription and its position on the page, and Apple Vision returns the coordinates of every line, which later stages use to point from a passage to the facsimile.

The engine was selected after a paired comparison with a generative OCR model on 150 regions, reported in `../05-benchmarks/`. The production run yielded 733,657 text blocks and 4.4 million lines, exported as relational JSON Lines tables in which each block keeps its raw text, its normalized text and the record of every end-of-line hyphenation that was resolved. Character and word error rates remain to be established on a reference sample.

## Files

| File | Purpose |
|---|---|
| `traiter.py` | Recognize local layout pages and export interoperable UTF-8 pivots. |
| `traiter_parallele.py` | Recognize local layout pages and export interoperable UTF-8 pivots. |
| `vision.swift` | Apple Vision OCR helper: reads manifest.json (zone id, crop path, language), runs accurate text recognition with language correction on every crop and prints line-level results with bounding boxes. |


## Glossary of French file names

`traiter` process, `numero` issue, `sommaire` table of contents, `unites` editorial units, `plongements` embeddings, `phrases` sentences, `blocs` blocks, `revues` periodicals, `enchainement` job chain, `preparer` prepare, `verifier` check, `voir` / `visionneuse` viewer, `relier` link, `reconstituer` rebuild, `dedupliquer` deduplicate, `carte` map, `generer` generate, `renommer` rename, `unifier` merge, `bilan` summary, `donnees` data.

Console messages and the prompts submitted to the language models are published as they were executed; part of them is in French.
