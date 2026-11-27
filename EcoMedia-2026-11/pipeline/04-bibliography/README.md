# Stage 4: reviewed books, extraction and catalogue alignment

| File | Purpose |
|---|---|
| `extraire_biblio_coevolution.py` | Production resumable pipeline: extract & align all CoEvolution Quarterly book reviews & notices. |
| `extraire_biblio_revues_albert.py` | Production resumable pipeline on Albert API (gemma-4-31b-it): extract & align book reviews & notices for any EcoMedia periodical. |
| `generer_html_biblio.py` | Generate the fast, standalone offline HTML Bibliography Browser from the unified deduplicated 5-periodical catalog (ecomedia_biblio_unifiee.jsonl). |
| `prototype_biblio.py` | End-to-end prototype: extraction of bibliographic records (Qwen / ILaaS) + alignment with Open Library / Internet Archive / HathiTrust / Library of Congress + BibTeX export and manifest of downloadable digitizations. |
| `renommer_livres_zotero.py` | Rename the retrieved PDFs according to the Zotero file-naming scheme ("Author Year Short title.pdf"). |
| `unifier_biblio_corpus.py` | Unify and deduplicate reviewed books across all 5 EcoMedia periodicals by canonical (short_title, first_surname) / work_key / ia_id, merging periodicals and deduplicating cited_in by (document_id, page_pdf). |

## French file names: glossary

`traiter` process, `numero` issue, `sommaire` table of contents, `unites` editorial units, `plongements` embeddings, `phrases` sentences, `blocs` blocks, `revues` periodicals, `enchainement` job chain, `preparer` prepare, `verifier` check, `voir` / `visionneuse` viewer, `relier` link, `reconstituer` rebuild, `dedupliquer` deduplicate, `carte` map, `generer` generate, `renommer` rename, `unifier` merge, `bilan` summary, `donnees` data.

On-screen messages and the prompts sent to the language models are kept exactly as they were run; some are in French.
