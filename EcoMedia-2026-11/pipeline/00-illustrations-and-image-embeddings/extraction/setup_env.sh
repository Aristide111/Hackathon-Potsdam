#!/bin/bash
# ============================================================================
# setup_env.sh — Création de l'environnement conda pour pdf-illustrations
# ============================================================================
#
# Usage :
#   chmod +x setup_env.sh
#   ./setup_env.sh
# ============================================================================

set -e

ENV_NAME="pdf-illustrations"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "============================================"
echo "  Configuration de l'environnement conda"
echo "  Projet : Extraction d'illustrations PDF"
echo "  Modèle : DocLayout-YOLO (DocStructBench)"
echo "============================================"
echo ""

# --- Création de l'environnement ---
if conda env list | grep -q "^${ENV_NAME} "; then
    echo "L'environnement '${ENV_NAME}' existe déjà."
    echo "Pour le recréer : conda env remove -n ${ENV_NAME} && ./setup_env.sh"
else
    echo "Création de l'environnement conda '${ENV_NAME}'..."
    conda env create -f "${SCRIPT_DIR}/environment.yml"
fi

echo ""
echo "Activation de l'environnement..."
eval "$(conda shell.bash hook)"
conda activate "${ENV_NAME}"

# --- Vérifications ---
echo ""
echo "Vérification des dépendances..."
python -c "import torch; print(f'  PyTorch {torch.__version__}')"
python -c "from doclayout_yolo import YOLOv10; print(f'  DocLayout-YOLO OK')"
python -c "import pdf2image; print(f'  pdf2image OK')"
python -c "import cv2; print(f'  OpenCV {cv2.__version__}')"
python -c "from huggingface_hub import hf_hub_download; print(f'  HuggingFace Hub OK')"

echo ""
echo "============================================"
echo "  Installation terminée !"
echo ""
echo "  Pour utiliser :"
echo "    conda activate ${ENV_NAME}"
echo "    python extract_illustrations.py --input_dir ./mes_pdfs --output_dir ./output"
echo ""
echo "  Le modèle se télécharge automatiquement au premier lancement."
echo "============================================"
