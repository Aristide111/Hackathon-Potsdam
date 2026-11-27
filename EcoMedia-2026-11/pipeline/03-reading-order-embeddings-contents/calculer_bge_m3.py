"""Batch BGE-M3 embeddings on a CC-IN2P3 GPU.

Input: JSONL (id, text).
Outputs: vecteurs.f32 (little-endian float32, n x 1024, L2-normalized) and ids.json (same order),
to be retrieved and assembled locally. Dense BGE-M3 embedding: normalized [CLS] token vector.
Usage: python calculer_bge_m3.py input.jsonl output_dir [--lot 64] [--max 1024]
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

ap = argparse.ArgumentParser()
ap.add_argument("entree")
ap.add_argument("sortie")
ap.add_argument("--lot", type=int, default=64)
ap.add_argument("--max", type=int, default=1024)
ap.add_argument("--modele", default="BAAI/bge-m3")
ap.add_argument("--revision", required=True)
a = ap.parse_args()
os.makedirs(a.sortie, exist_ok=True)

ids, textes = [], []
with open(a.entree, encoding="utf-8") as f:
    for l in f:
        d = json.loads(l)
        ids.append(d["id"]); textes.append(d["texte"])
print(f"{len(ids)} passages", flush=True)

dev = "cuda" if torch.cuda.is_available() else "cpu"
cap = torch.cuda.get_device_capability()[0] if dev == "cuda" else 0
dtype = torch.bfloat16 if cap >= 8 else torch.float16 if dev == "cuda" else torch.float32
tok = AutoTokenizer.from_pretrained(a.modele, revision=a.revision)
mod = AutoModel.from_pretrained(a.modele, torch_dtype=dtype, revision=a.revision).to(dev).eval()
print(f"carte : {torch.cuda.get_device_name() if dev == 'cuda' else 'cpu'}, {dtype}", flush=True)

# sort by length to fill the batches; the original order is restored when writing
ordre = sorted(range(len(textes)), key=lambda i: len(textes[i]))
sortie = np.zeros((len(textes), mod.config.hidden_size), dtype=np.float32)
t0 = time.time()
with torch.inference_mode():
    for k in range(0, len(ordre), a.lot):
        idx = ordre[k:k + a.lot]
        enc = tok([textes[i] for i in idx], padding=True, return_tensors="pt")
        if enc["input_ids"].shape[1] > a.max:
            raise ValueError(f"Unit exceeds the {a.max}-token pilot budget; split {ids[idx[-1]]}")
        enc = enc.to(dev)
        cls = mod(**enc).last_hidden_state[:, 0]
        cls = torch.nn.functional.normalize(cls.float(), dim=-1).cpu().numpy()
        sortie[idx] = cls
        if (k // a.lot) % 200 == 0:
            print(f"{k + len(idx)}/{len(ordre)} en {time.time() - t0:.0f} s", flush=True)
sortie.astype("<f4").tofile(os.path.join(a.sortie, "vecteurs.f32"))
json.dump(ids, open(os.path.join(a.sortie, "ids.json"), "w"))
with open(os.path.join(a.sortie, "manifest.json"), "w", encoding="utf-8") as stream:
    json.dump(dict(model=a.modele, revision=a.revision, pooling="CLS", normalized=True,
                   dtype="<f4", dimensions=mod.config.hidden_size, count=len(ids)), stream)
print(f"terminé : {len(ids)} vecteurs en {time.time() - t0:.0f} s", flush=True)
