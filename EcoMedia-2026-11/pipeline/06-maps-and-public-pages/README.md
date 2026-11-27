# Exploratory analyses and public interfaces

This directory gathers the scripts written for the DH2027 proposal on the *Whole Earth* publications. They draw only on data produced by the preceding stages and call no external service.

Three scripts compute a two-dimensional map of the 54,685 editorial units of the three *Whole Earth* titles from their BGE-M3 embeddings (principal component analysis followed by UMAP). One script tests navigation by opposition among book reviews under three definitions of distance; its result is that distance in the embedding space separates subjects and registers and does not retrieve opposing arguments. The remaining scripts generate the public versions of the bibliography and of the tables of contents, in which every reference to a page points to an online facsimile, and the BibTeX files prepared for the Zotero group library.

## Files

| File | Purpose |
|---|---|
| `carte_figures.py` | Draw the map (UMAP on 50 principal components of the BGE-M3 embeddings averaged per editorial unit) and give an example of navigation by proximity and by distance. No API call. |
| `carte_plongements.py` | Map of the editorial units of the Whole Earth family (WEC, CQ, WER) from the existing BGE-M3 embeddings (units_all). Mean of the chunks of each unit, then 2D UMAP. No API call. Outputs: the unit matrix used by carte_umap.py and carte_figures.py. |
| `carte_umap.py` | Reduce the unit matrix to 50 principal components, then project it to 2D with UMAP. |
| `generer_biblio_publique.py` | Public edition of the EcoMedia bibliography of reviewed books: same standalone HTML browser, but every reference to a periodical page points to the online facsimile (archive.org for the Whole Earth family, e-periodica for Wechselwirkung, archivesautonomies.org for La Gueule ouverte) and no link targets a local PDF. Read-only on the source folder. Usage: python3 generer_biblio_publique.py <project_root> <output.html> |
| `generer_sommaires_publics.py` | Public edition of the tables-of-contents browser: links to local PDFs are replaced by links to the page of the online facsimile. Works on a copy of the existing HTML (read-only). Usage: python3 generer_sommaires_publics.py <project_root> <output.html> |
| `test_opposition.py` | Tests of navigation "by opposition", restricted to the book reviews of the Whole Earth family. Three definitions compared: (a) lowest raw cosine; (b) most negative cosine after centring on the mean of the reviews; (c) the same after removing the first 5 principal components (which mostly carry register and format). No API call. |


## Glossary of French file names

`traiter` process, `numero` issue, `sommaire` table of contents, `unites` editorial units, `plongements` embeddings, `phrases` sentences, `blocs` blocks, `revues` periodicals, `enchainement` job chain, `preparer` prepare, `verifier` check, `voir` / `visionneuse` viewer, `relier` link, `reconstituer` rebuild, `dedupliquer` deduplicate, `carte` map, `generer` generate, `renommer` rename, `unifier` merge, `bilan` summary, `donnees` data.

Console messages and the prompts submitted to the language models are published as they were executed; part of them is in French.
