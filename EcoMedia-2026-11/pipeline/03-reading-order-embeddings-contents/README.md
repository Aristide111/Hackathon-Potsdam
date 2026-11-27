# Stage 3: reading order, sentences, embeddings, tables of contents, editorial units

| File | Purpose |
|---|---|
| `assembler_plongements.py` | Assemble BGE-M3 shards retrieved from CC-IN2P3, verify integrity, and build SQLite metadata index. |
| `calculer_bge_m3.py` | Batch BGE-M3 embeddings on a CC-IN2P3 GPU. |
| `chercher_bge_m3.py` | Fast local semantic search on assembled BGE-M3 EcoMedia indexes (blocks or CoEvolution units). |
| `corriger_sommaire_1974.py` | Re-publish the spring 1974 contents from the reviewed multimodal pass. |
| `dedupliquer_qwen.py` | Preserve one representative per OCR line duplicated by overlapping layout zones. |
| `enchainement_autres_revues.py` | Process remaining magazines in --sommaire-seul mode after CoEvolution Quarterly finishes. |
| `enchainement_coevolution.py` | Process remaining CoEvolution Quarterly issues with resumable OCR/contents checkpoints. |
| `enchainement_corps_autres_revues.py` | Queue body-level editorial segmentation (--workers 6) on the 4 other magazines after their TOC pass. |
| `exporter_blocs_plongements.py` | Export versioned OCR block units and slim BGE-M3 shards for selected magazines. |
| `exporter_unites_coevolution.py` | Export CoEvolution Quarterly editorial units (articles, reviews, notices...) for BGE-M3 embedding. |
| `exporter_unites_revues.py` | Export editorial units (unites.jsonl) of selected EcoMedia magazines for BGE-M3 embedding on CC-IN2P3. |
| `extraire_qwen_image.py` | Re-run the three reviewed contents pages with image plus OCR evidence. |
| `file_numeros.py` | Publish OCR coverage and enqueue issues with a configured contents page. |
| `fusionner_unites_all.py` | Merge unites_cq + unites_lot1 + unites_lot2a + unites_lot2b into a single 100%-English index: units_all (490/490 issues). |
| `generer_html_sommaires.py` | Generate a structured, standalone offline HTML browser for all 490 EcoMedia tables of contents (grouped by printed sections + body editorial units). |
| `importer_sommaires.py` | Preserve local TOC entries and propose title anchors from available OCR. |
| `ordonner_pages_et_phrases.py` | Production exporter for Phase 1 (rule-aware XY-Cut ordered pages, deduped boxes, separated captions) and Phase 2 (corpus-wide hyphen resolution + SaT sat-3l-sm ONNX multilingual sentence segmentation). |
| `plongements.slurm` | Slurm job: BGE-M3 embeddings of one JSONL export (pilot). |
| `plongements_lot1.slurm` | Slurm array job: BGE-M3 embeddings of OCR blocks, batch 1 (V100). |
| `plongements_lot1_h100.slurm` | Slurm array job: BGE-M3 embeddings of OCR blocks, batch 1 (H100). |
| `plongements_lot2_h100.slurm` | Slurm array job: BGE-M3 embeddings of OCR blocks, batch 2 (H100). |
| `plongements_pages_h100.slurm` | Slurm array job: BGE-M3 embeddings of reading-ordered pages (H100). |
| `plongements_phrases_gpu_h100.slurm` | Slurm array job: SaT sentence segmentation and BGE-M3 sentence embeddings in one GPU pass (H100). |
| `plongements_phrases_h100.slurm` | Slurm array job: BGE-M3 embeddings of sentences (H100). |
| `plongements_unites_coevolution.slurm` | Slurm array job: BGE-M3 embeddings of CoEvolution Quarterly editorial units. |
| `preparer.py` | Export versioned retrieval units and candidate tables of contents from OCR checkpoints. |
| `preparer_folios.py` | Supply page-specific folio direction and geometric evidence for the three reviewed pages. |
| `preparer_qwen.py` | Build the five-issue Qwen contents pilot from local OCR checkpoints. |
| `reconstituer_sommaires.py` | Rebuild one unified table of contents per issue (printed contents + editorial units of the body) for the whole EcoMedia corpus. |
| `relier_illustrations.py` | Join historic illustration records to the versioned production document inventory. |
| `relier_rubriques.py` | Attach reviewed section headings to extracted entries on the three pilot facsimiles. |
| `sat_et_bge_phrases.py` | Segment OCR block shards with SaT (sat-3l-sm) on GPU and embed all sentences with BGE-M3 in one pass. |
| `sonder_qwen_image.py` | Probe the deployed Qwen route with a real scan and an image-only visual question. |
| `test_bout_en_bout.py` | One held-out folio test: contents, local page retrieval, body verification. |
| `tester_ordre_filets.py` | Test rule-line detection + recursive XY-Cut reading order on 10 tricky pages across the 5 magazines. Generates an offline HTML visual viewer with detected separator lines (red) and numbered reading order. |
| `tester_subdivisions.py` | Test shared-folio subdivisions on four reviewed CoEvolution Quarterly pages. |
| `tester_subdivisions_elargies.py` | Test shared-folio subdivisions on four reviewed CoEvolution Quarterly pages. |
| `traiter_numero.py` | Process an OCR-complete issue with two multimodal passes and resumable page results. |
| `verifier_qwen.py` | Resolve Qwen evidence to the OCR pivots and preserve candidate status. |
| `visionneuse_sommaires.py` | Generate an offline reviewer for the Qwen pilot and historical contents. |
| `voir_numero.py` | Make a local static review page using available whole-issue checkpoints. |
| `voir_subdivisions.py` | Generate the standalone display for the shared-folio test. |
| `voir_subdivisions_elargies.py` | Generate the standalone display for the shared-folio test. |

## French file names: glossary

`traiter` process, `numero` issue, `sommaire` table of contents, `unites` editorial units, `plongements` embeddings, `phrases` sentences, `blocs` blocks, `revues` periodicals, `enchainement` job chain, `preparer` prepare, `verifier` check, `voir` / `visionneuse` viewer, `relier` link, `reconstituer` rebuild, `dedupliquer` deduplicate, `carte` map, `generer` generate, `renommer` rename, `unifier` merge, `bilan` summary, `donnees` data.

On-screen messages and the prompts sent to the language models are kept exactly as they were run; some are in French.
