"""Search one patient's notes with FAISS.

search_notes(patient_id, question, k) returns the k closest notes of that
patient, each with its note_id, date, text and a similarity score.
Test:  python notes_assistant/search.py   (after: source env.sh)
"""
import json
from collections import Counter
from pathlib import Path

import faiss
import numpy as np
from fastembed import TextEmbedding

MODEL_NAME = "BAAI/bge-small-en-v1.5"  # must match build_index.py
INDEX_DIR = Path(__file__).resolve().parent / "index"

_index = None
_meta = None
_model = None


def _load():
    global _index, _meta, _model
    if _index is None:
        _index = faiss.read_index(str(INDEX_DIR / "notes.faiss"))
        _meta = json.loads((INDEX_DIR / "notes_meta.json").read_text())
        _model = TextEmbedding(model_name=MODEL_NAME)


def search_notes(patient_id, question, k=3):
    """Closest notes of ONE patient. Never returns another patient's notes."""
    _load()
    vec = np.array(list(_model.query_embed(question)), dtype="float32")
    faiss.normalize_L2(vec)
    # only 928 notes, so search all of them and keep this patient's
    scores, ids = _index.search(vec, _index.ntotal)
    found = []
    for score, i in zip(scores[0], ids[0]):
        note = _meta[i]
        if note["patient_id"] == patient_id:
            found.append({**note, "score": round(float(score), 3)})
        if len(found) == k:
            break
    return found


if __name__ == "__main__":
    _load()
    counts = Counter(n["patient_id"] for n in _meta)
    patient_id, n_notes = counts.most_common(1)[0]
    question = "What was the reason for admission?"
    print(f"patient {patient_id[:8]}... has {n_notes} notes")
    print(f"question: {question}")
    for r in search_notes(patient_id, question, k=3):
        print(f"  {r['score']}  {r['note_date']}  {r['note_id'][:10]}...  {r['note_text'][:90]!r}")