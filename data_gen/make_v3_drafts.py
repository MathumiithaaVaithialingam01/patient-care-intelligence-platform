"""Create v3 drafts only (no reviews). They wait in the queue for a human reviewer.
v3 = v2 plus the chronic conditions and recent history taken from the discharge note.
Safe to re-run: existing drafts are skipped. Synthetic data, not for clinical use.
"""
import json
import re

import psycopg2

from simulate_reviews import WORDS

VERSION = "v3"

SQL = """
SELECT s.index_encounter_id, s.patient_id, s.risk_score, s.risk_band,
       s.top_reasons, n.note_id, n.note_text
FROM episode_scores s
JOIN clinical_notes n ON n.encounter_id = s.index_encounter_id
WHERE s.risk_band IN ('medium', 'high')
ORDER BY s.index_encounter_id
"""


def pick(note_text, label):
    """Take one line of the note, for example the chronic conditions line."""
    m = re.search(rf"^{label}: (.*)$", note_text, re.M)
    return m.group(1).rstrip(".") if m else "not recorded"


def main():
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(SQL)
    rows = cur.fetchall()

    added = 0
    for enc_id, pat_id, score, band, reasons, note_id, note_text in rows:
        why = "; ".join(
            f"{WORDS.get(r['feature'], r['feature'])} = {r['value']} ({r['effect']})"
            for r in reasons)
        chronic = pick(note_text, "Chronic conditions active at the time")
        history = pick(note_text, "History, 12 months before admission")
        plan = (f"[SIMULATED DRAFT v3] {band.title()}-risk patient (score {float(score):.2f}). "
                f"Main reasons: {why}. "
                f"From the discharge note, chronic conditions: {chronic}. "
                f"History: {history}. "
                f"Plan: book a follow-up within 7 days, review medicines for the "
                f"chronic conditions listed, check recent vitals. "
                f"Source: discharge note {note_id}.")
        cur.execute("""INSERT INTO draft_plans
                       (index_encounter_id, draft_version, patient_id, risk_score,
                        risk_band, plan_text, citations)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT DO NOTHING""",
                    (enc_id, VERSION, pat_id, score, band, plan,
                     json.dumps([{"note_id": note_id}])))
        added += cur.rowcount

    conn.commit()
    conn.close()
    print(f"version {VERSION}: drafts added {added} (no decisions, waiting for review)")


if __name__ == "__main__":
    main()