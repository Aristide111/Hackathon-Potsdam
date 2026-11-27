"""Segment OCR block shards with SaT (sat-3l-sm) on GPU and embed all sentences with BGE-M3 in one pass."""
import argparse
import json
import os
import time

import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer
from wtpsplit import SaT


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entree", help="Input block shard JSONL (id, texte)")
    ap.add_argument("sortie", help="Output directory for phrases.jsonl, vecteurs.f32, ids.json, manifest.json")
    ap.add_argument("--revision", required=True)
    ap.add_argument("--sat-model", default="sat-3l-sm")
    ap.add_argument("--lot", type=int, default=128)
    ap.add_argument("--max", type=int, default=1024)
    ap.add_argument("--min-chars", type=int, default=25)
    a = ap.parse_args()

    os.makedirs(a.sortie, exist_ok=True)
    t0 = time.time()

    block_ids, block_texts = [], []
    with open(a.entree, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            d = json.loads(line)
            block_ids.append(d["id"])
            block_texts.append(d["texte"])
    print(f"Chargé {len(block_ids)} blocs depuis {a.entree}", flush=True)

    # 1. SaT GPU sentence segmentation
    sat = SaT(a.sat_model)
    sat.half().to("cuda")
    sent_ids, sent_texts = [], []
    phrases_path = os.path.join(a.sortie, "phrases.jsonl")
    with open(phrases_path, "w", encoding="utf-8") as pf:
        for i in range(0, len(block_texts), 512):
            b_ids = block_ids[i:i + 512]
            b_txts = block_texts[i:i + 512]
            batch_sents = sat.split(b_txts, batch_size=128)
            for bid, btxt, sents in zip(b_ids, b_txts, batch_sents):
                cursor = 0
                s_idx = 0
                for raw_s in sents:
                    s = raw_s.strip()
                    if len(s) < a.min_chars:
                        continue
                    pos = btxt.find(s, cursor)
                    if pos < 0:
                        pos = cursor
                    end_pos = pos + len(s)
                    cursor = end_pos
                    sid = f"{bid}:s{s_idx:03d}"
                    s_idx += 1
                    sent_ids.append(sid)
                    sent_texts.append(s)
                    pf.write(json.dumps({"id": sid, "block_id": bid, "start": pos, "end": end_pos, "texte": s}, ensure_ascii=False) + "\n")
    del sat
    torch.cuda.empty_cache()
    print(f"SaT terminé : {len(sent_ids)} phrases en {time.time() - t0:.1f}s", flush=True)

    # 2. BGE-M3 GPU embedding
    dev = "cuda"
    cap = torch.cuda.get_device_capability()[0]
    dtype = torch.bfloat16 if cap >= 8 else torch.float16
    tok = AutoTokenizer.from_pretrained("BAAI/bge-m3", revision=a.revision)
    mod = AutoModel.from_pretrained("BAAI/bge-m3", torch_dtype=dtype, revision=a.revision).to(dev).eval()
    print(f"BGE-M3 chargé ({torch.cuda.get_device_name()}, {dtype})", flush=True)

    ordre = sorted(range(len(sent_texts)), key=lambda i: len(sent_texts[i]))
    sortie = np.zeros((len(sent_texts), mod.config.hidden_size), dtype=np.float32)
    t1 = time.time()
    with torch.inference_mode():
        for k in range(0, len(ordre), a.lot):
            idx = ordre[k:k + a.lot]
            enc = tok([sent_texts[i] for i in idx], padding=True, truncation=True, max_length=a.max, return_tensors="pt").to(dev)
            cls = mod(**enc).last_hidden_state[:, 0]
            cls = torch.nn.functional.normalize(cls.float(), dim=-1).cpu().numpy()
            sortie[idx] = cls
            if (k // a.lot) % 200 == 0:
                print(f"  BGE-M3 {k + len(idx)}/{len(ordre)} en {time.time() - t1:.0f}s", flush=True)

    sortie.astype("<f4").tofile(os.path.join(a.sortie, "vecteurs.f32"))
    with open(os.path.join(a.sortie, "ids.json"), "w", encoding="utf-8") as fh:
        json.dump(sent_ids, fh)
    with open(os.path.join(a.sortie, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({
            "model": "BAAI/bge-m3",
            "revision": a.revision,
            "sat_model": a.sat_model,
            "pooling": "CLS",
            "normalized": True,
            "dtype": "<f4",
            "dimensions": mod.config.hidden_size,
            "count": len(sent_ids),
        }, fh)
    print(f"Terminé : {len(sent_ids)} phrases plongées en {time.time() - t0:.1f}s total", flush=True)


if __name__ == "__main__":
    main()
