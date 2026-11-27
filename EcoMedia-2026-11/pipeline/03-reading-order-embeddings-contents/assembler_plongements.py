"""Assemble BGE-M3 shards retrieved from CC-IN2P3, verify integrity, and build SQLite metadata index."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

EXPECTED_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
EXPECTED_DIM = 1024


def assemble_group(name, shard_dirs, meta_files, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    vec_out = out_dir / f"{name}_vecteurs.f32"
    ids_out = out_dir / f"{name}_ids.json"
    db_out = out_dir / f"{name}_meta.sqlite"
    man_out = out_dir / f"{name}_manifest.json"

    all_ids = []
    seen = set()
    dups_skipped = 0
    total_bytes = 0
    shard_summaries = []

    tmp_vec = vec_out.with_suffix(".f32.tmp")
    row_bytes = EXPECTED_DIM * 4
    with tmp_vec.open("wb") as vstream:
        for sdir in shard_dirs:
            mfile = sdir / "manifest.json"
            ifile = sdir / "ids.json"
            vfile = sdir / "vecteurs.f32"
            if not (mfile.exists() and ifile.exists() and vfile.exists()):
                raise FileNotFoundError(f"Sortie incomplète dans {sdir}")
            man = json.loads(mfile.read_text(encoding="utf-8"))
            if man.get("revision") != EXPECTED_REVISION:
                raise ValueError(f"Révision inattendue dans {sdir}: {man.get('revision')}")
            if man.get("dimensions") != EXPECTED_DIM or man.get("dtype") != "<f4":
                raise ValueError(f"Format inattendu dans {sdir}: {man}")
            ids = json.loads(ifile.read_text(encoding="utf-8"))
            expected_bytes = len(ids) * row_bytes
            actual_bytes = vfile.stat().st_size
            if actual_bytes != expected_bytes:
                raise ValueError(f"Taille incohérente dans {sdir}: {actual_bytes} != {expected_bytes}")
            kept_in_shard = 0
            with vfile.open("rb") as src:
                for uid in ids:
                    vec = src.read(row_bytes)
                    if uid in seen:
                        dups_skipped += 1
                        continue
                    seen.add(uid)
                    all_ids.append(uid)
                    vstream.write(vec)
                    total_bytes += row_bytes
                    kept_in_shard += 1
            shard_summaries.append({"shard": sdir.name, "count": kept_in_shard, "bytes": kept_in_shard * row_bytes})
    if dups_skipped:
        print(f"Note {name}: {dups_skipped} vecteurs doublons ignorés à l'assemblage")

    tmp_vec.replace(vec_out)
    ids_out.write_text(json.dumps(all_ids), encoding="utf-8")

    # Build fast SQLite metadata lookup indexed by row_idx and id
    id_to_row = {uid: idx for idx, uid in enumerate(all_ids)}
    tmp_db = db_out.with_suffix(".sqlite.tmp")
    if tmp_db.exists():
        tmp_db.unlink()
    conn = sqlite3.connect(tmp_db)
    conn.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;")
    conn.execute("""
        CREATE TABLE units (
            row_idx INTEGER PRIMARY KEY,
            id TEXT UNIQUE,
            document_id TEXT,
            version_pdf TEXT,
            page_pdf INTEGER,
            language TEXT,
            genre TEXT,
            title TEXT,
            texte TEXT,
            extra_json TEXT
        )
    """)
    matched = 0
    batch = []
    for mfile in meta_files:
        if not mfile.exists():
            continue
        with mfile.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                rec = json.loads(line)
                uid = rec.get("id")
                row_idx = id_to_row.get(uid)
                if row_idx is None:
                    continue
                extra = {k: v for k, v in rec.items() if k not in ("id", "document_id", "version_pdf", "page_pdf", "language", "genre", "title", "texte")}
                batch.append((
                    row_idx, uid, rec.get("document_id"), rec.get("version_pdf"),
                    rec.get("page_pdf"), rec.get("language"), rec.get("genre"),
                    rec.get("title"), rec.get("texte"), json.dumps(extra, ensure_ascii=False),
                ))
                matched += 1
                if len(batch) >= 5000:
                    conn.executemany("INSERT OR REPLACE INTO units VALUES (?,?,?,?,?,?,?,?,?,?)", batch)
                    batch.clear()
    if batch:
        conn.executemany("INSERT OR REPLACE INTO units VALUES (?,?,?,?,?,?,?,?,?,?)", batch)
    conn.execute("CREATE INDEX idx_units_doc ON units(document_id, page_pdf)")
    conn.execute("CREATE INDEX idx_units_genre ON units(genre)")
    conn.commit()
    conn.close()
    tmp_db.replace(db_out)

    manifest = {
        "name": name,
        "model": "BAAI/bge-m3",
        "revision": EXPECTED_REVISION,
        "dimensions": EXPECTED_DIM,
        "dtype": "<f4",
        "normalized": True,
        "count": len(all_ids),
        "metadata_matched": matched,
        "bytes": total_bytes,
        "shards": shard_summaries,
    }
    man_out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Assemblage {name} terminé :", json.dumps(manifest, ensure_ascii=False))
    if matched != len(all_ids):
        print(f"AVERTISSEMENT {name}: {len(all_ids) - matched} vecteurs sans métadonnée", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sorties", type=Path, required=True, help="Dossier local contenant les sous-dossiers sorties rapatriés")
    ap.add_argument("--index", type=Path, required=True, help="Dossier de sortie index-bge-m3")
    ap.add_argument("--mode", choices=["blocs", "coevolution_unites", "unites_lot1", "unites_lot2a", "unites_lot2b", "pages", "phrases", "all"], default="all")
    args = ap.parse_args()

    som = Path(__file__).resolve().parent
    if args.mode in ("blocs", "all"):
        shards = sorted(p for p in args.sorties.glob("lot*_shard_*") if p.is_dir())
        if shards:
            metas = [
                som / "plongements-blocs/lot1_unites.jsonl",
                som / "plongements-blocs/lot2_unites.jsonl",
            ]
            assemble_group("blocs", shards, metas, args.index)
        else:
            print("Aucune tranche lot*_shard_* trouvée dans", args.sorties)

    if args.mode in ("coevolution_unites", "all"):
        cq_dir = args.sorties / "coevolution_unites"
        if cq_dir.is_dir():
            assemble_group(
                "unites_cq",
                [cq_dir],
                [som / "plongements-unites-coevolution/coevolution_unites_full.jsonl"],
                args.index,
            )
        else:
            print("Dossier coevolution_unites absent dans", args.sorties)

    if args.mode in ("unites_lot1", "all"):
        u1_shards = sorted(p for p in args.sorties.glob("unites_lot1_shard_*") if p.is_dir())
        if u1_shards:
            assemble_group("unites_lot1", u1_shards, [som / "plongements-unites_lot1/unites_lot1_full.jsonl"], args.index)

    if args.mode in ("unites_lot2a", "all"):
        u2_shards = sorted(p for p in args.sorties.glob("unites_lot2a_shard_*") if p.is_dir())
        if u2_shards:
            assemble_group("unites_lot2a", u2_shards, [som / "plongements-unites_lot2a/unites_lot2a_full.jsonl"], args.index)

    if args.mode in ("unites_lot2b", "all"):
        u2b_shards = sorted(p for p in args.sorties.glob("unites_lot2b_shard_*") if p.is_dir())
        if u2b_shards:
            assemble_group("unites_lot2b", u2b_shards, [som / "plongements-unites_lot2b/unites_lot2b_full.jsonl"], args.index)

    if args.mode in ("pages", "all"):
        p_shards = sorted(p for p in args.sorties.glob("pages_shard_*") if p.is_dir())
        if p_shards:
            assemble_group("pages", p_shards, [som / "plongements-pages-phrases/pages/pages_unites.jsonl"], args.index)

    if args.mode in ("phrases", "all"):
        s_shards = sorted(p for p in args.sorties.glob("phrases_shard_*") if p.is_dir())
        if s_shards:
            metas = [s / "phrases.jsonl" for s in s_shards if (s / "phrases.jsonl").exists()]
            if not metas:
                metas = [som / "plongements-pages-phrases/phrases/phrases_unites.jsonl"]
            assemble_group("phrases", s_shards, metas, args.index)


if __name__ == "__main__":
    main()
