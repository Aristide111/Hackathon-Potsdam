#!/usr/bin/env python3
"""
embed_local.py — SigLIP multimodal embeddings + Florence-2 captions/keywords
for historical press illustrations. Designed for MacBook Pro (MPS/CPU).

Quick test (no Florence-2, 10 images):
    python embed_local.py --input metadata.json --output metadata_embedded.json \\
        --dry-run --skip-florence

Full run:
    python embed_local.py --input metadata.json --output metadata_embedded.json \\
        --device mps --batch-size 16

Resume after interruption:
    python embed_local.py --input metadata.json --output metadata_embedded.json \\
        --device mps --resume

NOTE on file size: 53k items × 2 vectors × 768 floats ≈ 1.2 GB of JSON embeddings.
Use --embed-mode npy to save embeddings in separate .npy files instead (recommended).

Requirements:
    pip install torch transformers pillow tqdm numpy yake einops timm
"""
import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from tqdm import tqdm
from transformers import AutoModel, AutoModelForCausalLM, AutoProcessor

SIGLIP_MODEL_ID = "google/siglip2-base-patch16-224"
FLORENCE_MODEL_ID = "microsoft/Florence-2-base"
SIGLIP_DIM = 768
CHECKPOINT_EVERY = 500


# ── Helpers ───────────────────────────────────────────────────────────────────

def build_metadata_text(item: dict) -> str:
    fields = [
        ("periodical_title", "periodical"),
        ("year", "year"),
        ("issue_number", "issue"),
        ("page_number", "page"),
        ("detection_label", "detection"),
    ]
    parts = []
    for key, label in fields:
        val = item.get(key)
        if val is not None:
            parts.append(f"{label}: {val}")
    if item.get("caption_text"):
        parts.append(f"caption: {item['caption_text']}")
    return "; ".join(parts)


def load_image(path: str):
    try:
        return Image.open(path).convert("RGB")
    except Exception:
        return None


def remap_path(original: str, image_root: str | None) -> str:
    if not image_root:
        return original
    p = Path(original)
    for i, part in enumerate(p.parts):
        if part.lower() == "illustrations":
            relative = Path(*p.parts[i + 1:])
            return str(Path(image_root) / relative)
    return str(Path(image_root) / p.name)


def extract_keywords_yake(text: str, top_k: int = 16) -> list[dict]:
    try:
        import yake
        extractor = yake.KeywordExtractor(lan="en", n=3, dedupLim=0.7, top=top_k)
        raw = extractor.extract_keywords(text)
        if not raw:
            return []
        max_s = max(s for _, s in raw) or 1.0
        return [{"term": kw, "score": round(1.0 - s / max_s, 3)} for kw, s in raw]
    except ImportError:
        # fallback: simple word extraction without yake
        words = list(dict.fromkeys(re.findall(r"\b[A-Za-z]{4,}\b", text.lower())))
        return [{"term": w, "score": None} for w in words[:top_k]]


def score_keywords_siglip(
    keywords: list[dict],
    image_emb: list,
    model,
    processor,
    device: str,
    top_k: int = 8,
) -> list[dict]:
    if not keywords or image_emb is None:
        return keywords
    terms = [k["term"] for k in keywords]
    inputs = processor(
        text=terms,
        return_tensors="pt",
        padding="max_length",
        truncation=True,
        max_length=64,
    ).to(device)
    with torch.no_grad():
        text_embs = model.get_text_features(**inputs)
        text_embs = text_embs / text_embs.norm(dim=-1, keepdim=True)
    img_t = torch.tensor(image_emb, device=device, dtype=torch.float32).unsqueeze(0)
    sims = (img_t @ text_embs.T).squeeze(0).cpu().float().numpy()
    scored = [
        {"term": terms[i], "score": round(float(sims[i]), 4)} for i in range(len(terms))
    ]
    return sorted(scored, key=lambda x: x["score"], reverse=True)[:top_k]


# ── SigLIP ────────────────────────────────────────────────────────────────────

class SigLIPPipeline:
    def __init__(self, model_id: str, device: str):
        self.device = device
        self.processor = AutoProcessor.from_pretrained(model_id)
        self.model = AutoModel.from_pretrained(model_id).to(device).eval()

    def encode_images(self, images: list, batch_size: int = 16) -> np.ndarray:
        out = []
        for i in range(0, len(images), batch_size):
            batch = images[i : i + batch_size]
            inputs = self.processor(images=batch, return_tensors="pt", padding=True).to(
                self.device
            )
            with torch.no_grad():
                embs = self.model.get_image_features(**inputs)
                embs = embs / embs.norm(dim=-1, keepdim=True)
            out.append(embs.cpu().float().numpy())
        return np.concatenate(out, axis=0)

    def encode_texts(self, texts: list, batch_size: int = 64) -> np.ndarray:
        out = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            inputs = self.processor(
                text=batch,
                return_tensors="pt",
                padding="max_length",
                truncation=True,
                max_length=64,
            ).to(self.device)
            with torch.no_grad():
                embs = self.model.get_text_features(**inputs)
                embs = embs / embs.norm(dim=-1, keepdim=True)
            out.append(embs.cpu().float().numpy())
        return np.concatenate(out, axis=0)


# ── Florence-2 ────────────────────────────────────────────────────────────────

class FlorencePipeline:
    def __init__(self, model_id: str, device: str):
        self.model_id = model_id
        # Florence-2 has known MPS instabilities → run on CPU on Apple Silicon
        self.device = "cpu" if device == "mps" else device
        if self.device != device:
            print("  Florence-2: CPU fallback (MPS not fully supported)")
        self.processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True)
        self.model = AutoModelForCausalLM.from_pretrained(
            model_id, trust_remote_code=True, torch_dtype=torch.float32
        ).to(self.device).eval()

    def caption(self, image: Image.Image, task: str = "<MORE_DETAILED_CAPTION>") -> str:
        inputs = self.processor(text=task, images=image, return_tensors="pt").to(
            self.device
        )
        with torch.no_grad():
            gen_ids = self.model.generate(
                input_ids=inputs["input_ids"],
                pixel_values=inputs["pixel_values"],
                max_new_tokens=256,
                num_beams=3,
                do_sample=False,
            )
        raw = self.processor.batch_decode(gen_ids, skip_special_tokens=False)[0]
        parsed = self.processor.post_process_generation(
            raw, task=task, image_size=(image.width, image.height)
        )
        return parsed.get(task, "").strip()


# ── Device resolution ─────────────────────────────────────────────────────────

def resolve_device(choice: str) -> str:
    if choice == "auto":
        if torch.backends.mps.is_available():
            return "mps"
        if torch.cuda.is_available():
            return "cuda"
        return "cpu"
    return choice


# ── Main ──────────────────────────────────────────────────────────────────────

def parse_args():
    p = argparse.ArgumentParser(description="SigLIP + Florence-2 image embedder (local)")
    p.add_argument("--input", required=True, help="Path to input metadata.json")
    p.add_argument("--output", required=True, help="Path to output JSON")
    p.add_argument(
        "--device",
        default="auto",
        choices=["auto", "mps", "cuda", "cpu"],
        help="Compute device (default: auto)",
    )
    p.add_argument(
        "--batch-size",
        type=int,
        default=16,
        help="SigLIP image batch size (default: 16 for MPS, try 8 if OOM)",
    )
    p.add_argument(
        "--embed-mode",
        default="inline",
        choices=["inline", "npy"],
        help="inline: embeddings in JSON (large); npy: separate .npy files (recommended)",
    )
    p.add_argument("--skip-florence", action="store_true", help="Skip caption generation")
    p.add_argument("--resume", action="store_true", help="Skip already-processed items")
    p.add_argument(
        "--dry-run", action="store_true", help="Process only first 10 items"
    )
    p.add_argument("--top-keywords", type=int, default=8)
    p.add_argument(
        "--image-root",
        default=None,
        help="Override image directory (e.g. for path remapping)",
    )
    return p.parse_args()


def main():
    args = parse_args()
    device = resolve_device(args.device)
    print(f"Device: {device}")

    # Load metadata
    with open(args.input) as f:
        items = json.load(f)

    if args.dry_run:
        items = items[:10]
        print("Dry run: 10 items only")

    # Resume: load existing output
    existing: dict[str, dict] = {}
    if args.resume and Path(args.output).exists():
        with open(args.output) as f:
            existing = {it["id"]: it for it in json.load(f)}
        print(f"Resume: {len(existing)} items already processed")

    # npy mode: pre-allocate arrays
    npy_img_embs: list[np.ndarray | None] = []
    npy_txt_embs: list[np.ndarray | None] = []

    # Load models
    print(f"Loading SigLIP ({SIGLIP_MODEL_ID})…")
    siglip = SigLIPPipeline(SIGLIP_MODEL_ID, device)

    florence: FlorencePipeline | None = None
    if not args.skip_florence:
        print(f"Loading Florence-2 ({FLORENCE_MODEL_ID})…")
        print(
            "  Note: Florence-2 on CPU is ~3-5 sec/image. "
            "For 53k images use --skip-florence locally and run Colab version."
        )
        try:
            florence = FlorencePipeline(FLORENCE_MODEL_ID, device)
        except Exception as e:
            print(f"  Florence-2 load failed: {e} — skipping captions")

    results: list[dict] = []
    checkpoint_path = args.output + ".ckpt.json"

    for idx, item in enumerate(tqdm(items, desc="Embedding")):
        # Resume: reuse existing result
        if args.resume and item["id"] in existing:
            prev = existing[item["id"]]
            results.append(prev)
            if args.embed_mode == "npy":
                npy_img_embs.append(
                    np.array(prev["image_embedding"]) if prev.get("image_embedding") else None
                )
                npy_txt_embs.append(
                    np.array(prev["metadata_text_embedding"])
                    if prev.get("metadata_text_embedding")
                    else None
                )
            continue

        enriched = dict(item)
        enriched["index_id"] = idx
        enriched["siglip_model"] = SIGLIP_MODEL_ID
        enriched["siglip_dim"] = SIGLIP_DIM

        # Load image
        img_path = remap_path(item.get("output_image_path", ""), args.image_root)
        img = load_image(img_path)

        # ── SigLIP image embedding ──────────────────────────────────────────
        img_emb: np.ndarray | None = None
        if img is not None:
            try:
                img_emb = siglip.encode_images([img], batch_size=1)[0]
                enriched["embedding_status"] = "ok"
            except Exception as e:
                enriched["embedding_status"] = f"error: {e}"
        else:
            enriched["embedding_status"] = "image_not_found"

        # ── SigLIP metadata text embedding ─────────────────────────────────
        meta_text = build_metadata_text(item)
        enriched["metadata_text"] = meta_text
        txt_emb: np.ndarray | None = None
        try:
            txt_emb = siglip.encode_texts([meta_text])[0]
        except Exception as e:
            print(f"\n  text embed error ({item['id']}): {e}")

        # Store embeddings inline or in npy accumulator
        if args.embed_mode == "inline":
            enriched["image_embedding"] = img_emb.tolist() if img_emb is not None else None
            enriched["metadata_text_embedding"] = (
                txt_emb.tolist() if txt_emb is not None else None
            )
        else:
            npy_img_embs.append(img_emb)
            npy_txt_embs.append(txt_emb)
            # Keep None placeholders in JSON; lookup by index_id in .npy
            enriched["image_embedding"] = None
            enriched["metadata_text_embedding"] = None

        # ── Florence-2 caption + keywords ───────────────────────────────────
        if florence is not None and img is not None:
            try:
                caption = florence.caption(img)
                enriched["florence_model"] = FLORENCE_MODEL_ID
                enriched["open_caption"] = caption
                enriched["caption_status"] = "ok"

                raw_kws = extract_keywords_yake(caption, top_k=args.top_keywords * 2)
                if img_emb is not None:
                    kws = score_keywords_siglip(
                        raw_kws,
                        img_emb.tolist(),
                        siglip.model,
                        siglip.processor,
                        device,
                        top_k=args.top_keywords,
                    )
                else:
                    kws = raw_kws[: args.top_keywords]
                enriched["open_keywords"] = kws
                enriched["keywords_status"] = "ok"
            except Exception as e:
                enriched["open_caption"] = None
                enriched["open_keywords"] = []
                enriched["caption_status"] = f"error: {e}"
                enriched["keywords_status"] = f"error: {e}"
        else:
            enriched["florence_model"] = FLORENCE_MODEL_ID
            enriched["open_caption"] = None
            enriched["open_keywords"] = []
            status = "skipped" if florence is None else "image_not_found"
            enriched["caption_status"] = status
            enriched["keywords_status"] = status

        enriched["embedded_at"] = datetime.now(timezone.utc).isoformat()
        results.append(enriched)

        # Checkpoint
        if len(results) % CHECKPOINT_EVERY == 0:
            with open(checkpoint_path, "w") as f:
                json.dump(results, f, ensure_ascii=False)

    # ── Save final output ──────────────────────────────────────────────────
    with open(args.output, "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    if Path(checkpoint_path).exists():
        os.remove(checkpoint_path)

    # Save .npy files if requested
    if args.embed_mode == "npy":
        out_dir = Path(args.output).parent
        n = len(results)

        img_array = np.zeros((n, SIGLIP_DIM), dtype=np.float32)
        txt_array = np.zeros((n, SIGLIP_DIM), dtype=np.float32)
        for i, (ie, te) in enumerate(zip(npy_img_embs, npy_txt_embs)):
            if ie is not None:
                img_array[i] = ie
            if te is not None:
                txt_array[i] = te

        img_npy = out_dir / "embeddings_image.npy"
        txt_npy = out_dir / "embeddings_text.npy"
        np.save(img_npy, img_array)
        np.save(txt_npy, txt_array)
        print(f"Embeddings → {img_npy}, {txt_npy}")

    ok_emb = sum(1 for r in results if r.get("embedding_status") == "ok")
    ok_cap = sum(1 for r in results if r.get("caption_status") == "ok")
    print(
        f"\nDone — embeddings: {ok_emb}/{len(results)} ok | "
        f"captions: {ok_cap}/{len(results)} ok"
    )
    print(f"Output: {args.output}")


if __name__ == "__main__":
    main()
