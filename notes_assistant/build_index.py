"""Build a FAISS search index over the clinical notes.

One note = one chunk. Each vector is matched back to its note_id,
patient_id and note_date so answers can cite real notes.
Run:  python notes_assistant/build_index.py   (after: source env.sh)
"""
import json
import os
from pathlib import Path

import faiss
import numpy as np
import psycopg2
from fastembed import TextEmbedding

MODEL_NAME = "BAAI/bge-small-en-v1.5"  # small, free, runs on the laptop
INDEX_DIR = Path(__file__).resolve().parent / "index"


def load_notes():
    conn = psycopg2.connect(
        host=os.environ["PGHOST"],
        port=os.environ["PGPORT"],
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                "select note_id, patient_id, note_date, note_text "
                "from clinical_notes order by patient_id, note_date, note_id"
            )
            return cur.fetchall()
    finally:
        conn.close()


def main():
    rows = load_notes()
    print(f"read {len(rows)} notes from postgres")

    model = TextEmbedding(model_name=MODEL_NAME)
    texts = [r[3] for r in rows]
    vectors = np.array(list(model.embed(texts)), dtype="float32")
    faiss.normalize_L2(vectors)  # so inner product = cosine similarity

    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)

    meta = [
        {"note_id": r[0], "patient_id": r[1], "note_date": str(r[2]), "note_text": r[3]}
        for r in rows
    ]

    INDEX_DIR.mkdir(exist_ok=True)
    faiss.write_index(index, str(INDEX_DIR / "notes.faiss"))
    (INDEX_DIR / "notes_meta.json").write_text(json.dumps(meta))

    assert index.ntotal == len(rows), "vector count does not match note count"
    print(f"indexed {index.ntotal} notes, {vectors.shape[1]} numbers per note, OK")


if __name__ == "__main__":
    main()