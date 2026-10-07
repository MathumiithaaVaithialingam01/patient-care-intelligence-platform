"""Create v4 drafts only (no reviews). They wait in the queue for a human reviewer.
v4 = v3 plus fixes from the v3 review: only reasons that raise risk are written
in the plan, plus the reason for admission and other active conditions when the
note has them. Safe to re-run: existing drafts are skipped.
Synthetic data, not for clinical use.
"""
import json
import re

import psycopg2

from simulate_reviews import WORDS

VERSION = "v4"

SQL = """
SELECT s.index_encounter_id, s.patient_id, s.risk_score, s.risk_band,
       s.top_reasons, n.note_id, n.note_text
FROM episode_scores s
JOIN clinical_notes n ON n.encounter_id = s.index_encounter_id
WHERE s.risk_band IN ('medium', 'high')
ORDER BY s.index_encounter_id
"""

EMPTY = ("not recorded", "none recorded", "none on record")


def pick(note_text, label):
    """Take one line of the note, for example the chronic conditions line."""
    m = re.search(rf"^{label}: (.*)$", note_text, re.M)
    return m.group(1).rstrip(".") if m else "not recorded"


def pick_if_present(note_text, label):
    """Same as pick, but returns None when the note has nothing useful there."""
    text = pick(note_text, label)
    return None if text.lower() in EMPTY else text


def raising_reasons(reasons):
    """Keep only reasons that raise risk and have a real value (not zero, not None)."""
    out = []
    for r in reasons:
        if "raises" not in str(r["effect"]):
            continue
        if r["value"] in (None, 0, 0.0):
            continue
        out.append(f"{WORDS.get(r['feature'], r['feature'])} = {r['value']}")
    return out


def main():
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(SQL)
    rows = cur.fetchall()

    added = 0
    for enc_id, pat_id, score, band, reasons, note_id, note_text in rows:
        why = raising_reasons(reasons)
        if why:
            why_text = "Main reasons that raise risk: " + "; ".join(why)
        else:
            why_text = "No clear reason raises risk (see the model reasons below the plan)"

        parts = [f"[SIMULATED DRAFT v4] {band.title()}-risk patient (score {float(score):.2f})",
                 why_text]

        admission = pick_if_present(note_text, "Reason for admission")
        if admission:
            parts.append(f"From the discharge note, reason for admission: {admission}")
        parts.append("Chronic conditions: " + pick(note_text, "Chronic conditions active at the time"))
        other = pick_if_present(note_text, "Other active clinical conditions")
        if other:
            parts.append(f"Other active conditions: {other}")
        parts.append("History: " + pick(note_text, "History, 12 months before admission"))
        parts.append("Plan: book a follow-up within 7 days, review medicines for the "
                     "chronic conditions listed, check recent vitals")
        parts.append(f"Source: discharge note {note_id}")
        plan = ". ".join(parts) + "."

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
    