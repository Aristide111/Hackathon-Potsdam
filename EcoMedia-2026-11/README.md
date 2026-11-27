# EcoMedia: a multimodal research corpus of ecological periodicals, 1968-2003

This directory documents the processing chain, the derived datasets and the consultation interfaces developed for the EcoMedia corpus during two research hackathons (University of Potsdam, April 2026; BnF DataLab, Paris, November 2026). The corpus brings together five periodicals of the ecological and countercultural press in three languages: the *Whole Earth Catalog*, *CoEvolution Quarterly* and *Whole Earth Review* (United States), *La Gueule ouverte* (France) and *Wechselwirkung* (Federal Republic of Germany). It comprises 490 digitized volumes and 28,937 pages.

The project investigates periodicals in which text, image and layout are inseparable. Its methodological premise is that the digital representation of such sources should preserve the relation of every textual and visual unit to its position on the original page, so that quantitative analysis remains verifiable against the facsimile.

## Authors

Silvan Auf der Maur, Aristide Curtelin, Sybille Neumeyer, Birgit Schneider and Julien Schuh.

## Method

The project proceeded in two phases. The first, begun in Potsdam, extracted the 70,654 illustrations of the corpus and encoded them with SigLIP 2 in an embedding space shared by images and texts, which allows the collection to be searched by a phrase, by an image, or by both; this component is documented in `pipeline/00-illustrations-and-image-embeddings/` and underlies the public image explorer. The second phase extended the analysis to the whole page. Its processing chain separates five operations that end-to-end models usually merge, and records the provenance of each result.

1. **Layout analysis.** Each page is segmented into typed regions (titles, text blocks, figures, captions, tables) with DocLayout-YOLO. The full corpus yields 806,117 regions, stored with their coordinates in the source PDF.
2. **Optical character recognition.** Regions are transcribed individually with Apple Vision, which returns line-level coordinates (733,657 text blocks, 4.4 million lines). The choice of engine rests on a paired benchmark reported in `pipeline/05-benchmarks/`.
3. **Reading order and segmentation.** The reading order of multi-column pages is reconstructed by rule detection and recursive XY-cut; sentences are segmented with SaT.
4. **Editorial structure.** Printed tables of contents and the body of each issue are segmented into about 82,000 editorial units, assigned to twelve genres, by open-weight vision-language models whose outputs are validated against OCR line identifiers.
5. **Retrieval and alignment.** Text is embedded at four levels (sentence, block, page, editorial unit) with BGE-M3, for a total of 2.48 million vectors, and each illustration of the first phase is linked to its page. Books reviewed in the periodicals are extracted and aligned with library catalogues (Open Library, Internet Archive, HathiTrust, Library of Congress, BnF, DNB).

Computation relied on public research infrastructures: the CC-IN2P3 computing centre for layout analysis and embeddings, and the ILaaS and Albert services for language-model inference. A technical account of each stage, with measured compute and an estimate of the associated emissions, is given in `pipeline/05-benchmarks/PAPER-DOSSIER-EN.md`.

## Contents of this directory

| Path | Description |
|---|---|
| `pipeline/` | Source code for each stage of the processing chain. Each subdirectory contains a README that lists its scripts and their function. |
| `data/bibliography/` | Bibliography of the 10,705 distinct books reviewed in the five periodicals (JSON Lines and BibTeX), with catalogue alignment, digitization status and the location of each review. |
| `data/DATABASE-SCHEMA.md` | Specification of the relational and vector database. |
| `data/sources_online.json` | Concordance between file names and the identifiers of the public facsimiles. |
| `data/corpus_figures_whole_earth.csv` | Descriptive statistics for the three *Whole Earth* titles. |
| `docs/ecomedia-bibliography.html` | Self-contained interface for consulting the bibliography of reviewed books, published at https://prelia.fr/ecomedia/bibliography/. |
| `docs/ecomedia-contents.html` | Self-contained interface for consulting the tables of contents of the 490 issues, published at https://prelia.fr/ecomedia/contents/. |

The bibliography of the *Whole Earth* titles is also published as a Zotero group library: https://www.zotero.org/groups/6780946/ecomedia_whole_earth_bookshelf. The image explorer is maintained separately at https://prelia.fr/ecomedia/ (source code: https://gitlab.huma-num.fr/pictoria/pictoria/-/tree/main/explorateurs/ecomedia).

## Data availability and rights

The periodicals and the books they review remain under copyright. For this reason the repository distributes neither page images, nor illustrations, nor full-text transcriptions. It distributes metadata, structural descriptions and bibliographic records, each of which refers to the corresponding page of a public facsimile: the Internet Archive and the Whole Earth Index (https://wholeearth.info/) for the *Whole Earth* publications, e-periodica for *Wechselwirkung*, and archivesautonomies.org for *La Gueule ouverte*. Layout coordinates and embedding matrices exceed the size limits of this repository and will be deposited in a research data repository.

## Limitations

The datasets result from automatic procedures and have not yet been evaluated against manually established ground truth. Transcription accuracy, layout recall, retrieval quality and the precision of bibliographic alignment remain to be measured; the evaluation protocol is described in the technical dossier. Bibliographic records in particular contain errors of attribution and dating, and each record states the reliability of its catalogue match. Results should be verified against the facsimiles before being cited.

## Reproducibility

Scripts are published in the state in which they were executed. Docstrings and comments are in English; file names, console messages and the prompts submitted to language models retain their original wording, part of which is in French, and a glossary is provided in each stage README. Working notes in French are kept in `notes-fr/`. Local paths, user names and contact addresses have been replaced by placeholders, and no credential is stored in the code.

## Citation

Auf der Maur, Silvan, Aristide Curtelin, Sybille Neumeyer, Birgit Schneider, and Julien Schuh. 2026. *EcoMedia: A Multimodal Research Corpus of Ecological Periodicals, 1968-2003*. Code and derived data. https://github.com/Aristide111/Hackathon-Potsdam/tree/main/EcoMedia-2026-11

## Licence

The code and the derived data are released under the MIT License (see `LICENSE`). The licence does not extend to the periodicals or to the books they review.
