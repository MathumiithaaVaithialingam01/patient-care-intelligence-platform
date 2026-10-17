"""Create v5 drafts: a language model writes the care plan from the discharge note.
Drafts wait in the queue for a human reviewer. Safe to re-run: finished drafts are
skipped. Synthetic data, not for clinical use.

Usage:
  python data_gen/make_v5_drafts.py dry e6c65e2e 4c72268a   # print only, save nothing
  python data_gen/make_v5_drafts.py reviewed                 # only the 20 episodes reviewed in v4
  python data_gen/make_v5_drafts.py                          # write all drafts
"""
import json
import os
import re
import sys
import time
import unicodedata

import psycopg2

from llm_client import ask_model, MODEL
from make_v4_drafts import SQL, raising_reasons

VERSION = os.environ.get("DRAFT_VERSION", "v6")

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
    "- The only time limit you may write is \"within 7 days\" for the first follow-up. "
    "Do not write any other time limit, and do not say how long the stay lasted.\n"
    "- Name conditions exactly as the note lists them. Do not describe how a condition "
    "is changing.\n"
    "- Report the reason for admission only from the \"Reason for admission\" line. If it "
    "says \"not recorded\", say the reason was not recorded. Conditions listed as chronic "
    "or active are background only. Never say the admission was \"for\" or \"related to\" "
    "one of them.\n"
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


WATCH_STEMS = ("suspect", "recurr", "relaps", "progress", "metasta")
TIME_PHRASE = re.compile(
    r"\b(?:one|two|three|four|five|six|eight|nine|ten|eleven|twelve|a|an|next|few|"
    r"several|couple of)\s+(?:day|days|week|weeks|month|months|year|years)\b", re.I)


def unsupported_words(text, note_text):
    """Words in the answer that the note does not support: condition words such as
    'recurrence', and time limits written as words such as 'a week'."""
    low_text, low_note = text.lower(), note_text.lower()
    bad = [s for s in WATCH_STEMS if s in low_text and s not in low_note]
    bad += [m.group(0) for m in TIME_PHRASE.finditer(text)
            if m.group(0).lower() not in low_note]
    return bad



def build_plan(band, score, reasons, note_id, note_text, calls=None):
    why = "; ".join(r.split(" = ")[0] for r in raising_reasons(reasons)) or "none clear"
    user = (f"Risk band: {band}. Score: {float(score):.2f} (a ranking, not a probability).\n"
            f"Reasons that raise risk (from the model): {why}\n\n"
            f"Discharge note:\n{note_text}")
    extra = ""
    for attempt in range(3):
        text = ask_model(SYSTEM, user + extra)
        raw = text
        text = "".join(" " if unicodedata.category(c) == "Cf" else c for c in text)
        text = text.replace("\u2011", "-").replace("\u2010", "-").replace("**", "")
        text = re.sub(r"\s+", " ", text).strip()
        bad = unsupported_numbers(text, note_text) + unsupported_words(text, note_text)
        if calls is not None:
            calls.append({"attempt": attempt + 1, "user": user + extra, "raw": raw,
                          "final": text, "flags": bad, "passed": not bad})
        if not bad:
            break
        extra = (f"\n\nYour last draft was rejected because it contained {bad}, which "
                 "the note does not support. Write the draft again without them, and "
                 "do not mention how long the stay lasted.")
    else:
        raise ValueError(f"still not clean after 3 tries: {bad}. Draft: {text}")
    return (f"[SIMULATED DRAFT v6] {band.title()}-risk patient (score {float(score):.2f}). "
            f"{text} Source: discharge note {note_id}.")


def save_calls(cur, enc_id, calls):
    """Save every model call made for one episode: prompt, raw answer, guard result."""
    for c in calls:
        cur.execute("""INSERT INTO llm_calls
                       (index_encounter_id, draft_version, attempt, model,
                        system_prompt, user_prompt, raw_response, final_text,
                        guard_flags, passed)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (enc_id, VERSION, c["attempt"], MODEL, SYSTEM, c["user"],
                     c["raw"], c["final"], json.dumps(c["flags"]), c["passed"]))


def main():
    args = sys.argv[1:]
    dry = bool(args) and args[0] == "dry"
    only_reviewed = bool(args) and args[0] == "reviewed"
    only_ids = bool(args) and args[0] == "ids"
    if only_ids and VERSION == "v6":
        sys.exit("Set DRAFT_VERSION first, for example: DRAFT_VERSION=v6_new")
    prefixes = args[1:] if (dry or only_ids) else []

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
    if only_ids:
        rows = [r for r in rows if any(str(r[0]).startswith(p) for p in prefixes)]
    if dry:
        if prefixes:
            rows = [r for r in rows if any(str(r[0]).startswith(p) for p in prefixes)]
        else:
            rows = rows[:3]

    added = failed = 0
    for enc_id, pat_id, score, band, reasons, note_id, note_text in rows:
        if not dry and enc_id in done:
            continue
        calls = []
        try:
            plan = build_plan(band, score, reasons, note_id, note_text, calls)
        except Exception as e:
            failed += 1
            print(f"FAILED {str(enc_id)[:8]}: {e}")
            if not dry:
                save_calls(cur, enc_id, calls)
                conn.commit()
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
        inserted = cur.rowcount
        save_calls(cur, enc_id, calls)
        conn.commit()
        added += inserted
        if added % 5 == 0:
            print(f"  ...{added} saved")
        time.sleep(12)

    conn.close()
    if not dry:
        print(f"version {VERSION}: drafts added {added}, failed {failed}")


if __name__ == "__main__":
    main()