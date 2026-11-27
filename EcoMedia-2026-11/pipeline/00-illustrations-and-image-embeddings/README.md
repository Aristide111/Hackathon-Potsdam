# Illustrations and multimodal image embeddings (SigLIP 2)

This directory contains the first component of the project, developed at the Potsdam hackathon of April 2026 and extended in October 2026: the extraction of the illustrations of the five periodicals and their representation in a joint text and image embedding space. It precedes the full-page processing chain documented in stages 1 to 4 and remains the basis of the public image explorer (https://prelia.fr/ecomedia/).

## Method

**Extraction.** Each page is rendered at 300 dpi and analysed with DocLayout-YOLO. Regions of the class "figure" above a confidence threshold of 0.20 are cropped and saved; the nearest caption region, when one is detected, is transcribed and attached to the illustration. The procedure yields 70,654 illustrations. Each record keeps the source file, the page, the coordinates of the illustration and of its caption on the page, the dimensions and the detection score, so that every image can be returned to its place in the layout (`extraction/`).

**Embedding.** Each illustration is encoded with SigLIP 2 (`google/siglip2-base-patch16-224`), which produces a 768-dimensional vector in a space shared by images and texts. Two matrices are computed: one from the image itself and one from the textual metadata associated with it. An optional step generates a caption and keywords for each image with Florence-2 and ranks the keywords by their similarity to the image (`embedding/`). Because text and image share one space, the corpus can be queried by a phrase, by an image, or by both.

**Consultation.** `search-demo/app.py` is a local interface for text-to-image and image-to-image search over the precomputed embeddings. `explorer-export/` contains the scripts that prepare the static data of the public explorer, in which the SigLIP 2 text encoder runs in the visitor's browser, so that no query is sent to a server. This directory also keeps the scripts of an earlier variant that computed embeddings through the Albert public service; they are published as a record of the alternatives that were tested.

## Limitations

The detector was trained on other kinds of documents and its recall on these periodicals has not been measured; small vignettes and illustrations merged with text are the most likely omissions. Captions are associated by proximity, which fails on complex spreads. The illustrations themselves are under copyright and are not distributed here; the embedding matrices and the metadata will be deposited separately.

## Files

| File | Purpose |
|---|---|
| `extraction/extract_illustrations.py` | Detection, cropping and description of the illustrations of a directory of PDFs; resumable. |
| `extraction/environment.yml`, `extraction/setup_env.sh` | Software environment for the extraction. |
| `extraction/notes-fr/README-fr.md` | Original documentation of the extraction script, in French. |
| `embedding/embed_local.py` | SigLIP 2 image and text embeddings, with optional Florence-2 captions and keywords, on a local machine. |
| `embedding/embed_colab.py`, `embedding/embed_colab.ipynb` | The same computation prepared for a hosted notebook with a GPU. |
| `embedding/environment.yml`, `embedding/requirements_embed.txt` | Software environment for the embeddings. |
| `search-demo/app.py` | Local search interface (text to image, image to image) over the precomputed embeddings. |
| `explorer-export/export_siglip.py` | Export of the SigLIP 2 index, catalogue and links to the online facsimiles for the public explorer. |
| `explorer-export/prepare_browser_model.py` | Retrieval of the pinned ONNX export of the model used in the browser. |
| `explorer-export/python_reference.py` | Reference search in Python, used to check the results returned in the browser. |
| `explorer-export/encode_corpus.py`, `encode_themes.py`, `export_site_data.py`, `relay.py`, `run_full_local.py` | Earlier variant based on embeddings computed through the Albert service; credentials are read from the environment. |

Function docstrings and inline comments of `extract_illustrations.py`, and some interface labels of `app.py`, are in French.
