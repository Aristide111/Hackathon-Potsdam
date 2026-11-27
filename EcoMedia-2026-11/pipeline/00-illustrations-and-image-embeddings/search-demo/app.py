#!/usr/bin/env python3
"""
SigLIP2 Visual Search — local Gradio demo
==========================================
Text → image  and  image → image  search over historical press illustrations
using pre-computed SigLIP2 embeddings (768-d, google/siglip2-base-patch16-224).

Usage:
    conda env create -f environment.yml
    conda activate siglip-search
    python app.py
"""

import json
import os
from pathlib import Path

import gradio as gr
import numpy as np
import torch
from PIL import Image
from transformers import AutoModel, AutoProcessor

# ── Paths (relative to this script) ─────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
ILLUSTRATIONS_DIR = BASE_DIR / "illustrations"
METADATA_PATH = BASE_DIR / "metadata_embedded.json"
IMG_EMB_PATH = BASE_DIR / "embeddings_image.npy"
TXT_EMB_PATH = BASE_DIR / "embeddings_text.npy"

SIGLIP_MODEL_ID = "google/siglip2-base-patch16-224"

# ── Load data ────────────────────────────────────────────────────────────────
print("Loading metadata…")
with open(METADATA_PATH) as f:
    metadata = json.load(f)

print(f"  {len(metadata)} items loaded")

print("Loading embeddings…")
img_embeddings = np.load(IMG_EMB_PATH)  # (N, 768) float32
txt_embeddings = np.load(TXT_EMB_PATH)  # (N, 768) float32
print(f"  image embeddings : {img_embeddings.shape}")
print(f"  text  embeddings : {txt_embeddings.shape}")

# Normalise once (should already be normalised, but just in case)
img_norms = np.linalg.norm(img_embeddings, axis=1, keepdims=True)
img_norms[img_norms == 0] = 1.0
img_embeddings = img_embeddings / img_norms

# ── Build index helpers ──────────────────────────────────────────────────────
# Map output_image filename → local path under illustrations/
def _resolve_image_path(item):
    """Return the local path for an illustration."""
    parent = item.get("parent_folder", "").replace("_", "").lower()
    fname = item.get("output_image", "")
    return str(ILLUSTRATIONS_DIR / parent / fname)


# Pre-compute resolved paths
image_paths = [_resolve_image_path(it) for it in metadata]

# Periodical titles for the filter dropdown
periodical_titles = sorted({it.get("periodical_title", "?") for it in metadata})

# Year range
all_years = sorted({it.get("year") for it in metadata if it.get("year")})
year_min, year_max = min(all_years), max(all_years)

# ── Load SigLIP model (for live query encoding) ─────────────────────────────
print(f"Loading SigLIP model ({SIGLIP_MODEL_ID})…")
device = "cuda" if torch.cuda.is_available() else "cpu"
processor = AutoProcessor.from_pretrained(SIGLIP_MODEL_ID)
model = AutoModel.from_pretrained(
    SIGLIP_MODEL_ID, torch_dtype=torch.float16
).to(device).eval()
print(f"  Device: {device}")


def _to_tensor(output):
    """Extract pooled embedding from model output."""
    if isinstance(output, torch.Tensor):
        return output.float()
    if hasattr(output, "pooler_output") and output.pooler_output is not None:
        return output.pooler_output.float()
    if hasattr(output, "last_hidden_state"):
        return output.last_hidden_state[:, 0].float()
    raise ValueError(f"Cannot extract tensor from {type(output)}")


def encode_text(text: str) -> np.ndarray:
    """Encode a single text query → (768,) unit vector."""
    inputs = processor(
        text=[text], return_tensors="pt",
        padding="max_length", truncation=True, max_length=64,
    ).to(device)
    with torch.no_grad():
        emb = _to_tensor(model.get_text_features(**inputs))
        emb = emb / emb.norm(dim=-1, keepdim=True)
    return emb.cpu().numpy().squeeze(0)


def encode_image(pil_img: Image.Image) -> np.ndarray:
    """Encode a single PIL image → (768,) unit vector."""
    inputs = processor(images=[pil_img.convert("RGB")], return_tensors="pt", padding=True).to(device)
    with torch.no_grad():
        emb = _to_tensor(model.get_image_features(**inputs))
        emb = emb / emb.norm(dim=-1, keepdim=True)
    return emb.cpu().numpy().squeeze(0)


# ── Search logic ─────────────────────────────────────────────────────────────
def search(
    query_text: str,
    query_image: Image.Image | None,
    search_mode: str,
    periodicals: list[str],
    year_lo: int,
    year_hi: int,
    top_k: int,
):
    """Run a similarity search and return a gallery + metadata table."""

    # 1. Build query embedding
    if search_mode == "Texte → Image" and query_text.strip():
        q_emb = encode_text(query_text.strip())
    elif search_mode == "Image → Image" and query_image is not None:
        q_emb = encode_image(query_image)
    elif search_mode == "Texte + Image (fusion)" and query_text.strip() and query_image is not None:
        t_emb = encode_text(query_text.strip())
        i_emb = encode_image(query_image)
        q_emb = 0.5 * t_emb + 0.5 * i_emb
        q_emb = q_emb / np.linalg.norm(q_emb)
    else:
        return [], "Veuillez entrer une requête texte et/ou une image selon le mode choisi."

    # 2. Cosine similarities (already normalised → dot product)
    sims = img_embeddings @ q_emb  # (N,)

    # 3. Apply filters
    mask = np.ones(len(metadata), dtype=bool)

    if periodicals:
        allowed = set(periodicals)
        for i, it in enumerate(metadata):
            if it.get("periodical_title") not in allowed:
                mask[i] = False

    y_lo, y_hi = int(year_lo), int(year_hi)
    for i, it in enumerate(metadata):
        y = it.get("year")
        if y is not None and (y < y_lo or y > y_hi):
            mask[i] = False

    # Zero-out filtered items
    filtered_sims = np.where(mask, sims, -1.0)

    # 4. Top-K
    top_k = int(top_k)
    top_idx = filtered_sims.argsort()[::-1][:top_k]

    # 5. Build results
    gallery_items = []
    details_rows = []
    for rank, idx in enumerate(top_idx):
        idx = int(idx)
        score = float(filtered_sims[idx])
        if score <= -1.0:
            break
        it = metadata[idx]
        img_path = image_paths[idx]

        caption = (
            f"#{rank+1}  score={score:.3f}\n"
            f"{it.get('periodical_title', '?')} "
            f"({it.get('year', '?')}) n°{it.get('issue_number', '?')} p.{it.get('page_number', '?')}"
        )

        if os.path.exists(img_path):
            gallery_items.append((img_path, caption))
        else:
            # Create a placeholder
            placeholder = Image.new("RGB", (224, 224), (40, 40, 40))
            gallery_items.append((placeholder, f"{caption}\n[image introuvable]"))

        details_rows.append({
            "Rang": rank + 1,
            "Score": f"{score:.4f}",
            "Périodique": it.get("periodical_title", ""),
            "Année": it.get("year", ""),
            "Numéro": it.get("issue_number", ""),
            "Page": it.get("page_number", ""),
            "Détection": it.get("detection_label", ""),
            "Légende": (it.get("caption_text") or "")[:120],
            "Fichier": it.get("output_image", ""),
        })

    # Format details as markdown table
    if details_rows:
        headers = list(details_rows[0].keys())
        md = "| " + " | ".join(headers) + " |\n"
        md += "| " + " | ".join(["---"] * len(headers)) + " |\n"
        for row in details_rows:
            md += "| " + " | ".join(str(row[h]) for h in headers) + " |\n"
    else:
        md = "Aucun résultat trouvé."

    return gallery_items, md


# ── Gradio UI ────────────────────────────────────────────────────────────────
TITLE = "🔍 SigLIP2 — Recherche dans les illustrations de presse historique"
# Count locally available images
_n_local = sum(1 for p in image_paths if os.path.exists(p))

DESCRIPTION = (
    "Recherche sémantique dans **{:,}** illustrations extraites de 5 périodiques "
    "historiques ({} – {}) à l'aide des embeddings "
    "[SigLIP2](https://huggingface.co/google/siglip2-base-patch16-224) (768d).  \n"
    "**{:,}** images disponibles localement sur {:,} indexées.\n\n"
    "**Modes** : texte → image, image → image, ou fusion texte+image."
).format(len(metadata), year_min, year_max, _n_local, len(metadata))

with gr.Blocks(
    title="SigLIP2 Search",
    theme=gr.themes.Soft(),
    css="""
    .gallery-caption { font-size: 0.8em !important; }
    footer { display: none !important; }
    """,
) as demo:
    gr.Markdown(f"# {TITLE}")
    gr.Markdown(DESCRIPTION)

    with gr.Row():
        # ── Left column: query controls ──────────────────────────────────
        with gr.Column(scale=1):
            search_mode = gr.Radio(
                choices=["Texte → Image", "Image → Image", "Texte + Image (fusion)"],
                value="Texte → Image",
                label="Mode de recherche",
            )
            query_text = gr.Textbox(
                label="Requête texte",
                placeholder="Ex : cow, nuclear plant, portrait, comic strip…",
                lines=1,
            )
            query_image = gr.Image(
                label="Image requête (pour modes Image / Fusion)",
                type="pil",
                height=200,
            )

            gr.Markdown("### Filtres")
            periodical_filter = gr.CheckboxGroup(
                choices=periodical_titles,
                label="Périodiques",
                value=[],  # empty = all
                info="Laisser vide pour tout inclure",
            )
            with gr.Row():
                year_lo_slider = gr.Slider(
                    minimum=year_min, maximum=year_max,
                    value=year_min, step=1,
                    label="Année min",
                )
                year_hi_slider = gr.Slider(
                    minimum=year_min, maximum=year_max,
                    value=year_max, step=1,
                    label="Année max",
                )
            top_k = gr.Slider(
                minimum=4, maximum=100, value=24, step=4,
                label="Nombre de résultats",
            )
            search_btn = gr.Button("🔍 Rechercher", variant="primary", size="lg")

        # ── Right column: results ────────────────────────────────────────
        with gr.Column(scale=3):
            gallery = gr.Gallery(
                label="Résultats",
                columns=4,
                height="auto",
                object_fit="contain",
                show_label=False,
            )
            details = gr.Markdown(label="Détails")

    # Wire events
    search_btn.click(
        fn=search,
        inputs=[query_text, query_image, search_mode, periodical_filter, year_lo_slider, year_hi_slider, top_k],
        outputs=[gallery, details],
    )
    # Also trigger on Enter in the text box
    query_text.submit(
        fn=search,
        inputs=[query_text, query_image, search_mode, periodical_filter, year_lo_slider, year_hi_slider, top_k],
        outputs=[gallery, details],
    )

if __name__ == "__main__":
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True,
    )
