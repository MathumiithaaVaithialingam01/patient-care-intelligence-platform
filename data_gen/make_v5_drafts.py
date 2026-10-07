"""Create v5 drafts: a language model writes the care plan from the discharge note.
Drafts wait in the queue for a human reviewer. Safe to re-run: finished drafts are
skipped. Synthetic data, not for clinical use.

Usage:
  python data_gen/make_v5_drafts.py dry e6c65e2e 4c72268a   # print only, save nothing
  python data_gen/make_v5_drafts.py reviewed                 # only the 20 episodes reviewed in v4
  python data_gen/make_v5_drafts.py                          # write all drafts
"""
import json
import re
import sys
import time
import unicodedata

import psycopg2

from llm_client import ask_model
from make_v4_drafts import SQL, raising_reasons

VERSION = "v5"

SYSTEM = (
    "You write a short draft care plan for a care coordinator after a hospital stay. "
    "A person will review your draft.\n"
    "Rules:\n"
    "- Use only facts that are in the discharge note and in the list of reasons. "
    "Do not invent medicines, doses, test results, dates or numbers.\n"
    "- If the reason for admission is not recorded, do not guess it.\n"
    "- Do not guess sex or gender. Say \"the patient\", not he or she.\n"
    "- Do not mention medicines, devices or treatments that are not in the note. "
    "Suggest reviews, visits and checks, not new treatments.\n"
    "- The reasons are given as names only. Take any numbers or dates from the note.\n"
    "- You may say the first follow-up should be within 7 days. Do not add any other "
    "numbers or time limits.\n"
    "- Say why this patient may return to hospital, using only the reasons given.\n"
    "- Suggest 2 to 4 concrete follow-up actions that fit the reason for admission "
    "and the conditions in the note.\n"
    "- Plain English, one paragraph, under 120 words. No headings, no bullet points, "
    "no markdown.\n"
    "- Do not write a source line or a title."
)


def unsupported_numbers(text, note_text):
    """Numbers in the model's answer that are not in the note (7 is allowed)."""
    allowed = set(re.findall(r"\d+(?:\.\d+)?", note_text)) | {"7"}
    return sorted(set(re.findall(r"\d+(?:\.\d+)?", text)) - allowed)


def build_plan(band, score, reasons, note_id, note_text):
    why = "; ".join(r.split(" = ")[0] for r in raising_reasons(reasons)) or "none clear"
    user = (f"Risk band: {band}. Score: {float(score):.2f} (a ranking, not a probability).\n"
            f"Reasons that raise risk (from the model): {why}\n\n"
            f"Discharge note:\n{note_text}")
    text = ask_model(SYSTEM, user)
    text = "".join(" " if unicodedata.category(c) == "Cf" else c for c in text)
    text = text.replace("\u2011", "-").replace("\u2010", "-").replace("**", "")
    text = re.sub(r"\s+", " ", text).strip()
    bad = unsupported_numbers(text, note_text)
    if bad:
        raise ValueError(f"numbers not in the note: {bad}")
    return (f"[SIMULATED DRAFT v5] {band.title()}-risk patient (score {float(score):.2f}). "
            f"{text} Source: discharge note {note_id}.")


def main():
    args = sys.argv[1:]
    dry = bool(args) and args[0] == "dry"
    only_reviewed = bool(args) and args[0] == "reviewed"
    prefixes = args[1:] if dry else []

    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(SQL)
    rows = cur.fetchall()
    cur.execute("SELECT index_encounter_id FROM draft_plans WHERE draft_version = %s",
                (VERSION,))
    done = {r[0] for r in cur.fetchall()}

    if only_reviewed:
        cur.execute("SELECT DISTINCT index_encounter_id FROM review_decisions "
                    "WHERE draft_version = 'v4'")
        keep = {r[0] for r in cur.fetchall()}
        rows = [r for r in rows if r[0] in keep]
    if dry:
        if prefixes:
            rows = [r for r in rows if any(str(r[0]).startswith(p) for p in prefixes)]
        else:
            rows = rows[:3]

    added = failed = 0
    for enc_id, pat_id, score, band, reasons, note_id, note_text in rows:
        if not dry and enc_id in done:
            continue
        try:
            plan = build_plan(band, score, reasons, note_id, note_text)
        except Exception as e:
            failed += 1
            print(f"FAILED {str(enc_id)[:8]}: {e}")
            continue
        if dry:
            print(f"--- {str(enc_id)[:8]} ({band}, score {float(score):.2f})\n{plan}\n")
            continue
        cur.execute("""INSERT INTO draft_plans
                       (index_encounter_id, draft_version, patient_id, risk_score,
                        risk_band, plan_text, citations)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT DO NOTHING""",
                    (enc_id, VERSION, pat_id, score, band, plan,
                     json.dumps([{"note_id": note_id}])))
        conn.commit()
        added += cur.rowcount
        if added % 5 == 0:
            print(f"  ...{added} saved")
        time.sleep(12)

    conn.close()
    if not dry:
        print(f"version {VERSION}: drafts added {added}, failed {failed}")


if __name__ == "__main__":
    main()