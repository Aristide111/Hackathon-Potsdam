# EcoMedia: tools for reading ecological periodicals (1968-2003)

Code, derived data and standalone browsers produced during two hackathons (Potsdam, April 2026; BnF DataLab, Paris, November 2026) on five periodicals: *Whole Earth Catalog*, *CoEvolution Quarterly*, *Whole Earth Review* (USA), *La Gueule ouverte* (France) and *Wechselwirkung* (Germany). 490 digitized volumes, 28,937 pages.

Team: Silvan Auf der Maur, Aristide Curtelin, Sybille Neumeyer, Birgit Schneider, Julien Schuh.

## What is here

| Folder | Content |
|---|---|
| `docs/ecomedia-bibliography.html` | Standalone browser of the 10,705 books reviewed in the five periodicals. Every review links to the page of the public online facsimile. |
| `docs/ecomedia-contents.html` | Standalone browser of the tables of contents of the 490 issues, with the same links. |
| `data/bibliography/` | Reviewed books as JSON Lines and BibTeX, with catalogue alignment, digitization status and the pages where each book is reviewed. |
| `data/sources_online.json` | Mapping from our file names to the identifiers of the online facsimiles. |
| `data/DATABASE-SCHEMA.md` | Schema of the relational and vector database. |
| `data/corpus_figures_whole_earth.csv` | Counts for the three Whole Earth titles. |
| `pipeline/` | Scripts for each stage: layout, OCR, reading order, sentence segmentation, embeddings, tables of contents, editorial units, bibliography, benchmarks, maps. |

## What is not here, and why

The periodicals and the reviewed books are under copyright. This repository contains no page image, no illustration and no full OCR text. Read the sources at the [Whole Earth Index](https://wholeearth.info/) and the Internet Archive, at e-periodica (*Wechselwirkung*) and at archivesautonomies.org (*La Gueule ouverte*). Layout coordinates and embedding matrices are too large for this repository and will be deposited separately.

## Status

Work in progress. Extraction, segmentation and bibliographic alignment are automatic and have not yet been audited; expect errors in titles, dates and attributions. Scripts are published as they were run. Docstrings and comments are in English and each stage folder has a README listing its scripts; file names, on-screen messages and the prompts sent to the language models keep their original wording, partly French (a glossary is given in each stage README). Working notes in French are kept in `notes-fr/`. Local paths, user names and e-mail addresses are replaced by placeholders, and API keys are read from the local keychain (none is stored in the code). Language-model steps used open-weight models served by French public infrastructures (ILaaS, Albert); layout and embedding jobs ran on the CC-IN2P3 computing centre.

## Licence

MIT License (see `LICENSE`). It covers the code and the derived data of this repository, not the periodicals or the books they review.

The image explorer is published separately: https://prelia.fr/ecomedia/ (code: https://gitlab.huma-num.fr/pictoria/pictoria/-/tree/main/explorateurs/ecomedia).
