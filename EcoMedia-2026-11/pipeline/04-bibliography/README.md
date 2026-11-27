# Stage 4. Bibliography of reviewed books

This stage reconstructs the bookshelf of the periodicals. Editorial units classified as reviews or notices are submitted to a language model that extracts a structured bibliographic record and distinguishes the reviewer from the author of the reviewed work. Each record is then aligned with library catalogues in a fixed order (Open Library, Internet Archive, HathiTrust, Library of Congress, Bibliothèque nationale de France, Deutsche Nationalbibliothek), under the constraint that the book cannot postdate the review by more than one year.

Records are deduplicated within and across periodicals. The unified bibliography contains 10,705 distinct books; each record keeps the full list of the pages on which the book is reviewed, the reliability of its catalogue match (aligned, ambiguous, or derived from OCR alone) and the availability of a digitized copy. The precision and recall of extraction and alignment have not yet been audited, and errors of attribution and dating are present.

## Files

| File | Purpose |
|---|---|
| `extraire_biblio_coevolution.py` | Production resumable pipeline: extract & align all CoEvolution Quarterly book reviews & notices. |
| `extraire_biblio_revues_albert.py` | Production resumable pipeline on Albert API (gemma-4-31b-it): extract & align book reviews & notices for any EcoMedia periodical. |
| `generer_html_biblio.py` | Generate the fast, standalone offline HTML Bibliography Browser from the unified deduplicated 5-periodical catalog (ecomedia_biblio_unifiee.jsonl). |
| `prototype_biblio.py` | End-to-end prototype: extraction of bibliographic records (Qwen / ILaaS) + alignment with Open Library / Internet Archive / HathiTrust / Library of Congress + BibTeX export and manifest of downloadable digitizations. |
| `renommer_livres_zotero.py` | Rename the retrieved PDFs according to the Zotero file-naming scheme ("Author Year Short title.pdf"). |
| `unifier_biblio_corpus.py` | Unify and deduplicate reviewed books across all 5 EcoMedia periodicals by canonical (short_title, first_surname) / work_key / ia_id, merging periodicals and deduplicating cited_in by (document_id, page_pdf). |


## Glossary of French file names

`traiter` process, `numero` issue, `sommaire` table of contents, `unites` editorial units, `plongements` embeddings, `phrases` sentences, `blocs` blocks, `revues` periodicals, `enchainement` job chain, `preparer` prepare, `verifier` check, `voir` / `visionneuse` viewer, `relier` link, `reconstituer` rebuild, `dedupliquer` deduplicate, `carte` map, `generer` generate, `renommer` rename, `unifier` merge, `bilan` summary, `donnees` data.

Console messages and the prompts submitted to the language models are published as they were executed; part of them is in French.
