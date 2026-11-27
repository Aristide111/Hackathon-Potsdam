#!/usr/bin/env python3
"""
extract_illustrations.py
========================
Extract the illustrations of digitized periodicals (PDF) with DocLayout-YOLO
(a YOLO model pre-trained on DocStructBench for document layout analysis).

Features:
  - detection of figures with DocLayout-YOLO (class "figure")
  - automatic association of captions (figure_caption) with nearby figures
  - OCR of the captions, stored in the metadata
  - Apple Silicon (MPS), CUDA or CPU
  - incremental saving: JSON and CSV are updated after each PDF
  - resumable: PDFs already processed are skipped

Usage:
  python extract_illustrations.py --input_dir /path/to/pdfs --output_dir /path/to/output

Inline comments and function docstrings are in French, as written during the April 2026 hackathon.
"""

import argparse
import csv
import glob
import json
import logging
import os
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from huggingface_hub import hf_hub_download
from pdf2image import convert_from_path
from PIL import Image

# DocLayout-YOLO
from doclayout_yolo import YOLOv10

# OCR pour lire les légendes
try:
    import easyocr
    HAS_EASYOCR = True
except ImportError:
    HAS_EASYOCR = False

try:
    import pytesseract
    HAS_TESSERACT = True
except ImportError:
    HAS_TESSERACT = False

# ---------------------------------------------------------------------------
# Configuration par défaut
# ---------------------------------------------------------------------------
DEFAULT_DPI = 300
DEFAULT_SCORE_THRESHOLD = 0.2
DEFAULT_MODEL_HF_REPO = "juliozhao/DocLayout-YOLO-DocStructBench"
DEFAULT_MODEL_HF_FILE = "doclayout_yolo_docstructbench_imgsz1024.pt"

# Classes DocStructBench
DOCLAYOUT_CLASSES = {
    0: "title",
    1: "plain text",
    2: "abandon",
    3: "figure",
    4: "figure_caption",
    5: "table",
    6: "table_caption",
    7: "table_footnote",
    8: "isolate_formula",
    9: "formula_caption",
}

DEFAULT_EXTRACT_CLASSES = ["figure"]

# Légendes : distance max (en pixels) pour associer une caption à une figure
CAPTION_MAX_DISTANCE = 100

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


# ===========================================================================
# Détection du device (MPS / CUDA / CPU)
# ===========================================================================
def get_device() -> str:
    """Détecte le meilleur device disponible."""
    import torch

    if torch.cuda.is_available():
        device = "cuda"
        name = torch.cuda.get_device_name(0)
        logger.info("GPU CUDA détecté : %s", name)
    elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        device = "mps"
        logger.info("GPU Apple Silicon (MPS) détecté — accélération Metal activée")
    else:
        device = "cpu"
        logger.info("Pas de GPU détecté — utilisation du CPU")
    return device


# ===========================================================================
# OCR des légendes
# ===========================================================================
_easyocr_reader = None


def ocr_caption(image: Image.Image, lang: list = None) -> str:
    """
    Extrait le texte d'une image de légende.
    Essaie EasyOCR d'abord, puis Tesseract, puis renvoie une chaîne vide.
    """
    global _easyocr_reader

    if lang is None:
        lang = ["fr", "en"]

    # EasyOCR (meilleur sur les layouts complexes)
    if HAS_EASYOCR:
        try:
            if _easyocr_reader is None:
                _easyocr_reader = easyocr.Reader(lang, gpu=True)
            img_array = np.array(image)
            results = _easyocr_reader.readtext(img_array, detail=0)
            text = " ".join(results).strip()
            if text:
                return text
        except Exception as e:
            logger.debug("EasyOCR a échoué : %s", e)

    # Fallback : Tesseract
    if HAS_TESSERACT:
        try:
            lang_tess = "+".join(lang[:2])  # "fra+eng"
            lang_map = {"fr": "fra", "en": "eng", "de": "deu", "es": "spa", "it": "ita"}
            lang_tess = "+".join(lang_map.get(l, l) for l in lang)
            text = pytesseract.image_to_string(image, lang=lang_tess).strip()
            if text:
                return text
        except Exception as e:
            logger.debug("Tesseract a échoué : %s", e)

    return ""


# ===========================================================================
# Parsing des métadonnées depuis le chemin du fichier
# ===========================================================================
def parse_metadata_from_path(pdf_path: str) -> dict:
    """
    Extrait titre, date (année) et numéro depuis le nom du fichier et du dossier.

    Patterns supportés :
      - 1984_CoevolutionQuarterly_3.pdf  → année=1984, titre=CoevolutionQuarterly, numéro=3
      - 1987_4.pdf (dans dossier MonMagazine/)  → année=1987, titre=MonMagazine, numéro=4
      - Fallback : tout ce qu'on peut parser
    """
    p = Path(pdf_path)
    stem = p.stem
    parent_name = p.parent.name

    meta = {
        "pdf_path": str(p.resolve()),
        "pdf_filename": p.name,
        "parent_folder": parent_name,
        "title": None,
        "year": None,
        "issue_number": None,
    }

    # Pattern 1 : YYYY_Titre_Numero
    match = re.match(r"^(\d{4})_(.+?)_(\d+)$", stem)
    if match:
        meta["year"] = int(match.group(1))
        meta["title"] = match.group(2).replace("_", " ")
        meta["issue_number"] = match.group(3)
        return meta

    # Pattern 2 : YYYY_Numero (titre depuis le dossier parent)
    match = re.match(r"^(\d{4})_(\d+)$", stem)
    if match:
        meta["year"] = int(match.group(1))
        meta["issue_number"] = match.group(2)
        meta["title"] = parent_name.replace("_", " ") if parent_name else None
        return meta

    # Pattern 3 : YYYY_Titre (pas de numéro)
    match = re.match(r"^(\d{4})_(.+)$", stem)
    if match:
        meta["year"] = int(match.group(1))
        meta["title"] = match.group(2).replace("_", " ")
        return meta

    # Fallback
    year_match = re.search(r"(\d{4})", stem)
    if year_match:
        meta["year"] = int(year_match.group(1))
    meta["title"] = parent_name.replace("_", " ") if parent_name else stem

    return meta


# ===========================================================================
# Modèle
# ===========================================================================
def download_model(
    model_dir: str,
    repo_id: str = DEFAULT_MODEL_HF_REPO,
    filename: str = DEFAULT_MODEL_HF_FILE,
) -> str:
    """Télécharge le modèle depuis HuggingFace Hub. Retourne le chemin local."""
    os.makedirs(model_dir, exist_ok=True)
    local_path = os.path.join(model_dir, filename)

    if os.path.exists(local_path):
        logger.info("Modèle déjà présent : %s", local_path)
        return local_path

    logger.info("Téléchargement du modèle depuis %s/%s ...", repo_id, filename)
    downloaded = hf_hub_download(repo_id=repo_id, filename=filename, local_dir=model_dir)
    logger.info("Modèle téléchargé : %s", downloaded)
    return downloaded


def load_model(model_path: str) -> YOLOv10:
    """Charge le modèle DocLayout-YOLO."""
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"Modèle introuvable : {model_path}")
    model = YOLOv10(model_path)
    logger.info("Modèle DocLayout-YOLO chargé : %s", model_path)
    return model


# ===========================================================================
# PDF → images
# ===========================================================================
def pdf_to_images(pdf_path: str, dpi: int = DEFAULT_DPI) -> list:
    """Convertit un PDF en liste d'images PIL (une par page)."""
    logger.info("Conversion PDF → images : %s (DPI=%d)", pdf_path, dpi)
    images = convert_from_path(pdf_path, dpi=dpi, fmt="jpeg")
    logger.info("  → %d page(s) converties", len(images))
    return images


# ===========================================================================
# Détection
# ===========================================================================
def detect_all_elements(
    model: YOLOv10,
    page_image: Image.Image,
    score_threshold: float = DEFAULT_SCORE_THRESHOLD,
    imgsz: int = 1024,
    device: str = "cpu",
) -> list:
    """
    Détecte TOUS les éléments de layout dans une page.
    Retourne une liste de dicts avec bbox, score, label, class_id.
    """
    img_array = np.array(page_image)
    results = model.predict(img_array, imgsz=imgsz, conf=score_threshold, device=device, verbose=False)

    detections = []
    for result in results:
        boxes = result.boxes
        if boxes is None:
            continue
        for i in range(len(boxes)):
            cls_id = int(boxes.cls[i].item())
            label = DOCLAYOUT_CLASSES.get(cls_id, f"class_{cls_id}")
            score = float(boxes.conf[i].item())
            x1, y1, x2, y2 = boxes.xyxy[i].tolist()
            detections.append({
                "bbox": (int(x1), int(y1), int(x2), int(y2)),
                "score": round(score, 4),
                "label": label,
                "class_id": cls_id,
            })
    return detections


def filter_by_classes(detections: list, classes: list) -> list:
    """Filtre les détections par classe."""
    return [d for d in detections if d["label"] in classes]


# ===========================================================================
# Association figure ↔ légende
# ===========================================================================
def bbox_center(bbox: tuple) -> tuple:
    """Centre d'un bounding box."""
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) / 2, (y1 + y2) / 2)


def bbox_distance(bbox_a: tuple, bbox_b: tuple) -> float:
    """Distance entre les bords les plus proches de deux bounding boxes."""
    ax1, ay1, ax2, ay2 = bbox_a
    bx1, by1, bx2, by2 = bbox_b

    # Distance horizontale
    if ax2 < bx1:
        dx = bx1 - ax2
    elif bx2 < ax1:
        dx = ax1 - bx2
    else:
        dx = 0

    # Distance verticale
    if ay2 < by1:
        dy = by1 - ay2
    elif by2 < ay1:
        dy = ay1 - by2
    else:
        dy = 0

    return (dx ** 2 + dy ** 2) ** 0.5


def associate_captions_to_figures(
    figures: list, captions: list, max_distance: float = CAPTION_MAX_DISTANCE
) -> dict:
    """
    Associe chaque figure à la légende la plus proche (si distance < max_distance).
    Retourne un dict {figure_index: caption_detection}.
    Une légende n'est associée qu'à une seule figure (la plus proche).
    """
    if not captions:
        return {}

    associations = {}
    used_captions = set()

    # Pour chaque figure, trouver la caption la plus proche
    for fig_idx, fig in enumerate(figures):
        best_cap_idx = None
        best_dist = float("inf")

        for cap_idx, cap in enumerate(captions):
            if cap_idx in used_captions:
                continue
            dist = bbox_distance(fig["bbox"], cap["bbox"])
            if dist < best_dist:
                best_dist = dist
                best_cap_idx = cap_idx

        if best_cap_idx is not None and best_dist <= max_distance:
            associations[fig_idx] = captions[best_cap_idx]
            used_captions.add(best_cap_idx)

    return associations


# ===========================================================================
# Crop & debug
# ===========================================================================
def crop_illustration(page_image: Image.Image, bbox: tuple) -> Image.Image:
    """Découpe une illustration depuis la page."""
    return page_image.crop(bbox)


DEBUG_COLORS = {
    "title": (100, 100, 255),
    "plain text": (180, 180, 180),
    "abandon": (128, 128, 128),
    "figure": (0, 220, 0),
    "figure_caption": (0, 180, 255),
    "table": (255, 165, 0),
    "table_caption": (255, 200, 100),
    "table_footnote": (200, 150, 50),
    "isolate_formula": (255, 100, 255),
    "formula_caption": (200, 80, 200),
}


def draw_debug_page(page_image: Image.Image, all_detections: list) -> Image.Image:
    """Dessine toutes les détections colorées par classe sur la page."""
    img = np.array(page_image).copy()
    for det in all_detections:
        x1, y1, x2, y2 = det["bbox"]
        label = det["label"]
        color = DEBUG_COLORS.get(label, (200, 200, 200))
        thickness = 4 if label == "figure" else 2
        cv2.rectangle(img, (x1, y1), (x2, y2), color, thickness)
        label_text = f'{label} {det["score"]:.2f}'
        (tw, th), _ = cv2.getTextSize(label_text, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
        cv2.rectangle(img, (x1, max(y1 - th - 10, 0)), (x1 + tw, max(y1 - 2, 0)), color, -1)
        cv2.putText(
            img, label_text, (x1, max(y1 - 5, 15)),
            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2,
        )
    return Image.fromarray(img)


# ===========================================================================
# Noms de fichiers
# ===========================================================================
def make_image_filename(pdf_meta: dict, page_num: int, illust_idx: int) -> str:
    """Format : {titre}_{annee}_n{numero}_p{page}_{index}.jpg"""
    parts = []
    title = pdf_meta.get("title") or "unknown"
    title_clean = re.sub(r"[^\w]+", "-", title).strip("-").lower()
    parts.append(title_clean)

    year = pdf_meta.get("year")
    if year:
        parts.append(str(year))

    issue = pdf_meta.get("issue_number")
    if issue:
        parts.append(f"n{issue}")

    parts.append(f"p{page_num:03d}")
    parts.append(f"{illust_idx:02d}")

    return "_".join(parts) + ".jpg"


# ===========================================================================
# Sauvegarde incrémentale des métadonnées
# ===========================================================================
def load_existing_metadata(output_dir: str) -> tuple:
    """
    Charge les métadonnées existantes (pour la reprise).
    Retourne (records_list, set_of_processed_pdfs).
    """
    json_path = os.path.join(output_dir, "metadata.json")
    if not os.path.exists(json_path):
        return [], set()

    try:
        with open(json_path, "r", encoding="utf-8") as f:
            records = json.load(f)
        processed = {r["source_pdf_path"] for r in records}
        logger.info("Reprise : %d enregistrements existants, %d PDFs déjà traités",
                     len(records), len(processed))
        return records, processed
    except (json.JSONDecodeError, KeyError) as e:
        logger.warning("Fichier metadata.json corrompu, on repart de zéro : %s", e)
        return [], set()


def save_metadata(records: list, output_dir: str):
    """Sauvegarde les métadonnées en JSON et CSV (écrase à chaque appel)."""
    if not records:
        return

    # JSON
    json_path = os.path.join(output_dir, "metadata.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    # CSV
    csv_path = os.path.join(output_dir, "metadata.csv")
    fieldnames = records[0].keys()
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)


# ===========================================================================
# Pipeline : traitement d'un PDF
# ===========================================================================
def process_pdf(
    pdf_path: str,
    model: YOLOv10,
    output_dir: str,
    device: str = "cpu",
    dpi: int = DEFAULT_DPI,
    score_threshold: float = DEFAULT_SCORE_THRESHOLD,
    save_debug: bool = True,
    extract_classes: list = None,
    imgsz: int = 1024,
    ocr_captions: bool = True,
    ocr_langs: list = None,
) -> list:
    """
    Traite un PDF complet. Retourne la liste des métadonnées des illustrations.
    """
    if extract_classes is None:
        extract_classes = DEFAULT_EXTRACT_CLASSES

    pdf_meta = parse_metadata_from_path(pdf_path)
    title_slug = re.sub(r"[^\w]+", "-", (pdf_meta.get("title") or "unknown")).strip("-").lower()

    # Sous-dossiers
    images_dir = os.path.join(output_dir, "illustrations", title_slug)
    debug_dir = os.path.join(output_dir, "debug", title_slug)
    os.makedirs(images_dir, exist_ok=True)
    if save_debug:
        os.makedirs(debug_dir, exist_ok=True)

    # Conversion PDF → images
    page_images = pdf_to_images(pdf_path, dpi=dpi)

    all_records = []

    for page_idx, page_img in enumerate(page_images):
        page_num = page_idx + 1
        page_w, page_h = page_img.size
        logger.info("  Page %d/%d (%dx%d px)", page_num, len(page_images), page_w, page_h)

        # Détection de TOUS les éléments
        all_detections = detect_all_elements(
            model, page_img, score_threshold=score_threshold, imgsz=imgsz, device=device,
        )

        # Séparer figures et captions
        figures = filter_by_classes(all_detections, extract_classes)
        captions = filter_by_classes(all_detections, ["figure_caption"])
        logger.info("    → %d figure(s), %d légende(s)", len(figures), len(captions))

        # Associer légendes aux figures
        caption_map = associate_captions_to_figures(figures, captions)

        # Debug : page annotée
        if save_debug and all_detections:
            debug_img = draw_debug_page(page_img, all_detections)
            debug_fname = f"{title_slug}_p{page_num:03d}_debug.jpg"
            debug_img.save(os.path.join(debug_dir, debug_fname), "JPEG", quality=85)

        # Extraction de chaque figure
        for illust_idx, fig in enumerate(figures, start=1):
            cropped = crop_illustration(page_img, fig["bbox"])
            img_fname = make_image_filename(pdf_meta, page_num, illust_idx)
            img_path = os.path.join(images_dir, img_fname)
            cropped.save(img_path, "JPEG", quality=95)

            x1, y1, x2, y2 = fig["bbox"]

            # Légende associée ?
            caption_text = ""
            caption_bbox = None
            caption_score = None
            associated_caption = caption_map.get(illust_idx - 1)
            if associated_caption:
                caption_bbox = associated_caption["bbox"]
                caption_score = associated_caption["score"]
                # OCR de la légende
                if ocr_captions:
                    cap_img = crop_illustration(page_img, caption_bbox)
                    caption_text = ocr_caption(cap_img, lang=ocr_langs)
                    if caption_text:
                        logger.info("      Légende : %.80s%s",
                                    caption_text, "..." if len(caption_text) > 80 else "")

            record = {
                "id": str(uuid.uuid4()),
                # Source
                "source_pdf": pdf_meta["pdf_filename"],
                "source_pdf_path": pdf_meta["pdf_path"],
                "parent_folder": pdf_meta["parent_folder"],
                "periodical_title": pdf_meta.get("title"),
                "year": pdf_meta.get("year"),
                "issue_number": pdf_meta.get("issue_number"),
                # Page
                "page_number": page_num,
                "total_pages": len(page_images),
                # Bounding box figure (pixels)
                "bbox_x1": x1,
                "bbox_y1": y1,
                "bbox_x2": x2,
                "bbox_y2": y2,
                # Taille illustration (pixels)
                "illust_width_px": x2 - x1,
                "illust_height_px": y2 - y1,
                # Taille page (pixels)
                "page_width_px": page_w,
                "page_height_px": page_h,
                # Proportions normalisées (0-1)
                "illust_x1_ratio": round(x1 / page_w, 4) if page_w else None,
                "illust_y1_ratio": round(y1 / page_h, 4) if page_h else None,
                "illust_x2_ratio": round(x2 / page_w, 4) if page_w else None,
                "illust_y2_ratio": round(y2 / page_h, 4) if page_h else None,
                "illust_area_ratio": round(
                    ((x2 - x1) * (y2 - y1)) / (page_w * page_h), 4
                ) if (page_w and page_h) else None,
                # Détection
                "detection_label": fig["label"],
                "detection_class_id": fig["class_id"],
                "detection_score": fig["score"],
                # Légende associée
                "caption_text": caption_text,
                "caption_bbox_x1": caption_bbox[0] if caption_bbox else None,
                "caption_bbox_y1": caption_bbox[1] if caption_bbox else None,
                "caption_bbox_x2": caption_bbox[2] if caption_bbox else None,
                "caption_bbox_y2": caption_bbox[3] if caption_bbox else None,
                "caption_score": caption_score,
                # Paramètres
                "dpi": dpi,
                "score_threshold": score_threshold,
                # Sortie
                "output_image": img_fname,
                "output_image_path": str(Path(img_path).resolve()),
                "extracted_at": datetime.now().isoformat(),
            }
            all_records.append(record)

    return all_records


# ===========================================================================
# Pipeline : traitement d'un répertoire
# ===========================================================================
def process_directory(
    input_dir: str,
    output_dir: str,
    model_dir: str,
    device: str = None,
    dpi: int = DEFAULT_DPI,
    score_threshold: float = DEFAULT_SCORE_THRESHOLD,
    save_debug: bool = True,
    extract_classes: list = None,
    imgsz: int = 1024,
    ocr_captions: bool = True,
    ocr_langs: list = None,
):
    """
    Traite tous les PDFs d'un répertoire (récursif).
    Sauvegarde incrémentale après chaque PDF + reprise automatique.
    """
    # Device
    if device is None:
        device = get_device()

    # Modèle
    model_path = download_model(model_dir)
    model = load_model(model_path)

    # PDFs à traiter
    pdf_files = sorted(glob.glob(os.path.join(input_dir, "**", "*.pdf"), recursive=True))
    if not pdf_files:
        logger.warning("Aucun PDF trouvé dans %s", input_dir)
        return

    os.makedirs(output_dir, exist_ok=True)

    # Charger les résultats existants (reprise après arrêt)
    all_records, processed_pdfs = load_existing_metadata(output_dir)
    skipped = 0

    # OCR disponible ?
    if ocr_captions and not HAS_EASYOCR and not HAS_TESSERACT:
        logger.warning(
            "Aucun moteur OCR disponible (ni easyocr ni pytesseract). "
            "Les légendes seront détectées mais pas lues. "
            "Installer : pip install easyocr  ou  pip install pytesseract"
        )
        ocr_captions = False

    logger.info("=" * 60)
    logger.info("Traitement de %d PDF(s) depuis %s", len(pdf_files), input_dir)
    logger.info("Sortie : %s", output_dir)
    logger.info("Device : %s | DPI=%d | seuil=%.2f | imgsz=%d", device, dpi, score_threshold, imgsz)
    logger.info("OCR légendes : %s", "oui" if ocr_captions else "non")
    logger.info("Classes : %s", extract_classes or DEFAULT_EXTRACT_CLASSES)
    logger.info("=" * 60)

    for i, pdf_path in enumerate(pdf_files, start=1):
        pdf_abs = str(Path(pdf_path).resolve())

        # Reprise : sauter les PDFs déjà traités
        if pdf_abs in processed_pdfs:
            skipped += 1
            logger.info("[%d/%d] DÉJÀ TRAITÉ, on saute : %s", i, len(pdf_files), pdf_path)
            continue

        logger.info("\n[%d/%d] %s", i, len(pdf_files), pdf_path)

        try:
            records = process_pdf(
                pdf_path, model, output_dir,
                device=device, dpi=dpi, score_threshold=score_threshold,
                save_debug=save_debug, extract_classes=extract_classes,
                imgsz=imgsz, ocr_captions=ocr_captions, ocr_langs=ocr_langs,
            )
            all_records.extend(records)
            logger.info("  → %d illustration(s) extraites", len(records))

            # *** Sauvegarde incrémentale après chaque PDF ***
            save_metadata(all_records, output_dir)
            logger.info("  → Métadonnées sauvegardées (%d total)", len(all_records))

        except KeyboardInterrupt:
            logger.warning("\nInterruption ! Sauvegarde en cours...")
            save_metadata(all_records, output_dir)
            logger.info("Métadonnées sauvegardées. Relancez la même commande pour reprendre.")
            sys.exit(0)
        except Exception as e:
            logger.error("  ERREUR sur %s : %s", pdf_path, e, exc_info=True)
            # On sauvegarde quand même ce qu'on a
            save_metadata(all_records, output_dir)

    # Résumé final
    logger.info("\n" + "=" * 60)
    logger.info("TERMINÉ")
    logger.info("  PDFs traités     : %d", len(pdf_files) - skipped)
    logger.info("  PDFs sautés      : %d (déjà traités)", skipped)
    logger.info("  Illustrations    : %d", len(all_records))
    logger.info("  Métadonnées      : %s", os.path.join(output_dir, "metadata.json"))
    logger.info("  Sortie           : %s", output_dir)
    logger.info("=" * 60)


# ===========================================================================
# CLI
# ===========================================================================
def main():
    parser = argparse.ArgumentParser(
        description="Extraction d'illustrations de magazines PDF avec DocLayout-YOLO",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemples :
  # Traitement basique
  python extract_illustrations.py --input_dir ./pdfs --output_dir ./output

  # Forcer le CPU (si problème GPU)
  python extract_illustrations.py --input_dir ./pdfs --output_dir ./output --device cpu

  # Avec OCR des légendes en français et anglais
  python extract_illustrations.py --input_dir ./pdfs --output_dir ./output \\
      --ocr_langs fr en

  # Seuil élevé, sans debug
  python extract_illustrations.py --input_dir ./pdfs --output_dir ./output \\
      --score_threshold 0.5 --no_debug

  # Reprise après arrêt : relancer exactement la même commande !
  python extract_illustrations.py --input_dir ./pdfs --output_dir ./output

Classes disponibles (DocStructBench) :
  title, plain text, abandon, figure, figure_caption,
  table, table_caption, table_footnote, isolate_formula, formula_caption
        """,
    )
    parser.add_argument("--input_dir", required=True, help="Répertoire des PDFs (récursif)")
    parser.add_argument("--output_dir", required=True, help="Répertoire de sortie")
    parser.add_argument("--model_dir", default="./model", help="Répertoire du modèle (défaut: ./model)")
    parser.add_argument("--device", default=None, choices=["cpu", "cuda", "mps"],
                        help="Device (défaut: auto-détection)")
    parser.add_argument("--dpi", type=int, default=DEFAULT_DPI,
                        help=f"Résolution PDF→image (défaut: {DEFAULT_DPI})")
    parser.add_argument("--imgsz", type=int, default=1024,
                        help="Taille d'image pour YOLO (défaut: 1024)")
    parser.add_argument("--score_threshold", type=float, default=DEFAULT_SCORE_THRESHOLD,
                        help=f"Seuil de confiance (défaut: {DEFAULT_SCORE_THRESHOLD})")
    parser.add_argument("--no_debug", action="store_true", help="Désactiver les pages debug")
    parser.add_argument("--no_ocr", action="store_true",
                        help="Désactiver l'OCR des légendes")
    parser.add_argument("--ocr_langs", nargs="+", default=["fr", "en"],
                        help="Langues OCR (défaut: fr en)")
    parser.add_argument("--extract_classes", nargs="+", default=None,
                        help="Classes à extraire (défaut: figure)")

    args = parser.parse_args()

    process_directory(
        input_dir=args.input_dir,
        output_dir=args.output_dir,
        model_dir=args.model_dir,
        device=args.device,
        dpi=args.dpi,
        score_threshold=args.score_threshold,
        save_debug=not args.no_debug,
        extract_classes=args.extract_classes,
        imgsz=args.imgsz,
        ocr_captions=not args.no_ocr,
        ocr_langs=args.ocr_langs,
    )


if __name__ == "__main__":
    main()
