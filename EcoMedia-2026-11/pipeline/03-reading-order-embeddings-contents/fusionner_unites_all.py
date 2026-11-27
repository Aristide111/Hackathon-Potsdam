"""Merge unites_cq + unites_lot1 + unites_lot2a + unites_lot2b into a single 100%-English index: units_all (490/490 issues)."""
import json
from pathlib import Path
import sqlite3

EXPECTED_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
EXPECTED_DIM = 1024

GENRE_EN = {
    "article": "article",
    "compte_rendu": "review",
    "notice": "notice",
    "courrier": "letter",
    "lettre": "letter",
    "chronique": "column",
    "entretien": "interview",
    "editorial": "editorial",
    "fiction": "fiction",
    "poeme": "poem",
    "publicite": "advertisement",
    "sommaire": "contents",
    "autre": "other",
}

REVUE_LANG = {
    "Coevolution_Quarterly": "en-US",
    "CoevolutionQuarterly": "en-US",
    "WholeEarth_Catalog": "en-US",
    "WholeEarthCatalog": "en-US",
    "Wholeearth_Review": "en-US",
    "WholeEarthReview": "en-US",
    "LaGueuleOuverte": "fr-FR",
    "Wechselwirkung": "de-DE",
}


def infer_lang(doc_id: str, lang: str | None) -> str:
    if lang in ("en-US", "fr-FR", "de-DE"):
        return lang
    if lang == "en":
        return "en-US"
    if lang == "fr":
        return "fr-FR"
    if lang == "de":
        return "de-DE"
    s = doc_id or ""
    for k, v in REVUE_LANG.items():
        if k.lower() in s.lower():
            return v
    return "en-US"


def main():
    idx_dir = Path("/path/to/ecomedia/EcoMedia - sommaires et plongements/index-bge-m3")
    parts = ["unites_cq", "unites_lot1", "unites_lot2a", "unites_lot2b"]

    vec_out = idx_dir / "units_all_vectors.f32"
    ids_out = idx_dir / "units_all_ids.json"
    db_out = idx_dir / "units_all_meta.sqlite"
    man_out = idx_dir / "units_all_manifest.json"

    tmp_vec = vec_out.with_suffix(".f32.tmp")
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
            text TEXT,
            extra_json TEXT
        )
    """)

    row_bytes = EXPECTED_DIM * 4
    all_ids = []
    seen = set()
    dups = 0
    docs_seen = set()
    batch = []
    part_summaries = []

    with tmp_vec.open("wb") as vout:
        for part in parts:
            vfile = idx_dir / f"{part}_vecteurs.f32"
            ifile = idx_dir / f"{part}_ids.json"
            dfile = idx_dir / f"{part}_meta.sqlite"
            ids = json.loads(ifile.read_text(encoding="utf-8"))

            src_conn = sqlite3.connect(dfile)
            cols = [r[1] for r in src_conn.execute("PRAGMA table_info(units)")]
            txt_col = "text" if "text" in cols else "texte"
            meta_by_row = {}
            for r in src_conn.execute(f"SELECT row_idx, id, document_id, version_pdf, page_pdf, language, genre, title, {txt_col}, extra_json FROM units"):
                meta_by_row[r[0]] = r
            src_conn.close()

            kept = 0
            with vfile.open("rb") as vin:
                for i, uid in enumerate(ids):
                    vec = vin.read(row_bytes)
                    if uid in seen:
                        dups += 1
                        continue
                    seen.add(uid)
                    new_idx = len(all_ids)
                    all_ids.append(uid)
                    vout.write(vec)
                    kept += 1

                    m = meta_by_row.get(i)
                    if m:
                        _, _, doc_id, ver_pdf, pg_pdf, lang, genre, title, text, extra_json = m
                        g_en = GENRE_EN.get(genre, genre) if genre else None
                        l_en = infer_lang(doc_id, lang)
                        if doc_id:
                            docs_seen.add(doc_id)
                        batch.append((new_idx, uid, doc_id, ver_pdf, pg_pdf, l_en, g_en, title, text, extra_json))
                        if len(batch) >= 5000:
                            conn.executemany("INSERT INTO units VALUES (?,?,?,?,?,?,?,?,?,?)", batch)
                            batch.clear()
            part_summaries.append({"source": part, "count": kept})

    if batch:
        conn.executemany("INSERT INTO units VALUES (?,?,?,?,?,?,?,?,?,?)", batch)
    conn.execute("CREATE INDEX idx_units_doc ON units(document_id, page_pdf)")
    conn.execute("CREATE INDEX idx_units_genre ON units(genre)")
    conn.commit()
    conn.close()

    tmp_vec.replace(vec_out)
    tmp_db.replace(db_out)
    ids_out.write_text(json.dumps(all_ids), encoding="utf-8")

    manifest = {
        "name": "units_all",
        "model": "BAAI/bge-m3",
        "revision": EXPECTED_REVISION,
        "dimensions": EXPECTED_DIM,
        "dtype": "<f4",
        "normalized": True,
        "count": len(all_ids),
        "unique_documents": len(docs_seen),
        "duplicates_skipped": dups,
        "bytes": len(all_ids) * row_bytes,
        "parts": part_summaries,
    }
    man_out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("FUSION units_all TERMINEE :", json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
