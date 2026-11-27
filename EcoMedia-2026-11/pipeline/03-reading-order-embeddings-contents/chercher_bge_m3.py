"""Fast local semantic search on assembled BGE-M3 EcoMedia indexes (blocks or CoEvolution units)."""
import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
from urllib.request import Request, urlopen

import numpy as np


def embed_query_albert(text):
    secret = subprocess.check_output(
        ["security", "find-generic-password", "-s", "recherche-shs", "-a", "albert", "-w"],
        text=True,
    ).strip()
    req = Request(
        "https://albert.api.etalab.gouv.fr/v1/embeddings",
        data=json.dumps({"model": "embeddings-small", "input": text}).encode(),
        headers={"Authorization": "Bearer " + secret, "Content-Type": "application/json"},
    )
    with urlopen(req, timeout=30) as resp:
        vec = np.array(json.load(resp)["data"][0]["embedding"], dtype=np.float32)
    return vec / max(1e-12, float(np.linalg.norm(vec)))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("query", help="Texte de recherche (FR/DE/EN)")
    ap.add_argument("--index", type=Path, default=Path(__file__).resolve().parent / "index-bge-m3")
    ap.add_argument("--corpus", choices=["blocs", "unites_cq"], default="blocs")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--lang", help="Filtrer par langue (fr-FR, de-DE, en-US)")
    args = ap.parse_args()

    vec_path = args.index / f"{args.corpus}_vecteurs.f32"
    db_path = args.index / f"{args.corpus}_meta.sqlite"
    man = json.loads((args.index / f"{args.corpus}_manifest.json").read_text())
    dim = man["dimensions"]
    count = man["count"]

    matrix = np.memmap(vec_path, dtype="<f4", mode="r", shape=(count, dim))
    q = embed_query_albert(args.query)
    if q.shape[0] != dim:
        raise SystemExit(f"Dimension requête ({q.shape[0]}) != index ({dim}). Utiliser BAAI/bge-m3.")

    scores = matrix @ q
    top_idx = np.argpartition(scores, -min(args.top * 4, count))[-min(args.top * 4, count):]
    top_idx = top_idx[np.argsort(scores[top_idx])[::-1]]

    conn = sqlite3.connect(db_path)
    shown = 0
    for idx in top_idx:
        row = conn.execute(
            "SELECT document_id, page_pdf, language, genre, title, texte FROM units WHERE row_idx = ?",
            (int(idx),),
        ).fetchone()
        if not row:
            continue
        doc_id, page_pdf, lang, genre, title, texte = row
        if args.lang and lang != args.lang:
            continue
        shown += 1
        snippet = (texte or "").replace("\n", " ")[:220]
        print(f"{shown:2d}. [{scores[idx]:.4f}] {doc_id} p.{page_pdf} ({lang or '-'} / {genre or '-'}) {title or ''}")
        print(f"    {snippet}")
        if shown >= args.top:
            break
    conn.close()


if __name__ == "__main__":
    main()
