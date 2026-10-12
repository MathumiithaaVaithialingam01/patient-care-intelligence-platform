"""Answer a question about ONE patient from their notes, with citations.

Run a test:  python notes_assistant/answer.py   (after: source env.sh)
Needs GROQ_API_KEY set in the terminal (never in code).
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "data_gen"))
from llm_client import ask_model  # noqa: E402

import search  # noqa: E402

NO_ANSWER = "The notes do not say."

SYSTEM = f"""You help a care coordinator read one patient's discharge notes.
Rules:
- Use ONLY the numbered notes you are given. Do not use outside knowledge.
- Put the note number in square brackets, like [2], at the end of every bullet and every sentence. An answer with no [number] is not allowed.
- If the notes do not contain the answer, reply exactly: {NO_ANSWER}
- 'not recorded' or 'none on record' in a note means the note has no information. Do not guess.
- Report the admission reason only from the 'Reason for admission' line. If it says 'not recorded', say the reason was not recorded. Conditions listed as chronic or active are background only. Never say an admission was 'for' or 'related to' one of them.
- Keep the answer short and in plain English."""


def recent_notes(patient_id, k):
    search._load()
    mine = [n for n in search._meta if n["patient_id"] == patient_id]
    mine.sort(key=lambda n: n["note_date"])
    return mine[-k:]


def check_citations(answer, n_notes):
    """Return (ok, reason). Every [n] must be a note we actually gave."""
    if NO_ANSWER in answer:
        return True, "model said the notes do not say"
    cited = set()
    for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", answer):
        cited.update(int(x) for x in re.split(r"\s*,\s*", group))
    if not cited:
        return False, "no citation in the answer"
    bad = sorted(c for c in cited if c < 1 or c > n_notes)
    if bad:
        return False, f"cites notes that were not provided: {bad}"
    return True, "all citations are real"

def check_numbers(answer, question, notes):
    """Every number or date in the answer must appear in the notes (or the question)."""
    clean = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", " ", answer)  # drop [1] citations
    clean = re.sub(r"(?m)^\s*\d+\.\s", "", clean)  # drop list numbering like "1. "
    clean = re.sub(r"\b[Vv]isit\s+\d+\b", " ", clean)  # drop labels like "Visit 2"
    for dash in ("\u2010", "\u2011", "\u2012", "\u2013", "\u2014"):
        clean = clean.replace(dash, "-")  # the model sometimes writes fancy hyphens
    source = " ".join(n["note_text"] for n in notes) + " " + question
    missing = []
    for token in re.findall(r"\d+(?:-\d+)*", clean):
        if not re.search(r"(?<![\d-])" + re.escape(token) + r"(?![\d-])", source):
            missing.append(token)
    if missing:
        return False, f"numbers not found in the notes: {missing}"
    return True, "all numbers are in the notes"


def answer(patient_id, question, recent=False, k=3):
    notes = recent_notes(patient_id, k) if recent else search.search_notes(patient_id, question, k)
    if not notes:
        return {"answer": NO_ANSWER, "sources": [], "ok": True, "reason": "patient has no notes"}
    numbered = "\n\n".join(
        f"[{i}] (note_id {n['note_id']}, date {n['note_date']})\n{n['note_text']}"
        for i, n in enumerate(notes, start=1)
    )
    text = ask_model(SYSTEM, f"Notes:\n\n{numbered}\n\nQuestion: {question}")
    ok, reason = check_citations(text, len(notes))
    if ok and NO_ANSWER not in text:
        n_ok, n_reason = check_numbers(text, question, notes)
        ok, reason = n_ok, "all citations are real; " + n_reason
    sources = [{"label": i, "note_id": n["note_id"], "date": n["note_date"]} for i, n in enumerate(notes, start=1)]
    return {"answer": text.strip(), "sources": sources, "ok": ok, "reason": reason}


if __name__ == "__main__":
    search._load()
    patient_id = Counter(n["patient_id"] for n in search._meta).most_common(1)[0][0]
    tests = [
        ("Summarize the last 3 visits.", True),
        ("Was the patient ever admitted for a drug-related reason?", False),
        ("What medications is the patient taking?", False),
    ]
    for question, recent in tests:
        r = answer(patient_id, question, recent=recent)
        print(f"\nQ: {question}")
        print(f"A: {r['answer']}")
        print(f"guard: {'PASS' if r['ok'] else 'FLAGGED'} ({r['reason']})")