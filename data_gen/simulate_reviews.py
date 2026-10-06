"""Make fake AI drafts and fake clinician reviews, to test the review loop.

All of this is SIMULATED. Risk scores are random for now (the real model
comes later) and the reviewer choices follow rules written in this file.
Safe to re-run: existing rows are skipped.
"""
import json
import random
import sys

import psycopg2

N_DRAFTS = int(sys.argv[1]) if len(sys.argv) > 1 else 300
VERSION = "v1"
SEED = 42

REVIEWERS = ["reviewer_a", "reviewer_b", "reviewer_c"]
REJECT_REASONS = ["unsupported_claim", "too_generic", "wrong_priority",
                  "missing_context", "other"]
REJECT_WEIGHTS = [35, 30, 15, 15, 5]

# Chance of each action, by risk band. High-risk drafts get rejected more.
ACTION_ODDS = {
    "low":    {"approve": 0.70, "edit": 0.22, "reject": 0.08},
    "medium": {"approve": 0.55, "edit": 0.27, "reject": 0.18},
    "high":   {"approve": 0.40, "edit": 0.28, "reject": 0.32},
}


def band(score):
    if score < 0.33:
        return "low"
    if score < 0.66:
        return "medium"
    return "high"


def main():
    rng = random.Random(SEED)
    conn = psycopg2.connect()  # uses PGHOST, PGPORT, PGDATABASE, PGUSER...
    cur = conn.cursor()

    cur.execute("""SELECT encounter_id, patient_id FROM encounters
                   WHERE encounter_class = 'inpatient'
                   ORDER BY encounter_id""")
    stays = cur.fetchall()
    chosen = rng.sample(stays, min(N_DRAFTS, len(stays)))

    drafts, decisions = 0, 0
    for enc_id, pat_id in chosen:
        score = round(rng.betavariate(2, 4), 4)
        b = band(score)
        plan = (f"[SIMULATED DRAFT] Care plan for a {b}-risk patient. "
                "Follow up within 7 days, review medicines, check vitals.")
        citations = json.dumps([{"encounter_id": enc_id}])

        cur.execute("""INSERT INTO draft_plans
                       (index_encounter_id, draft_version, patient_id,
                        risk_score, risk_band, plan_text, citations)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT DO NOTHING""",
                    (enc_id, VERSION, pat_id, score, b, plan, citations))
        drafts += cur.rowcount

        odds = ACTION_ODDS[b]
        action = rng.choices(list(odds), weights=list(odds.values()))[0]
        reason = None
        edit_summary = None
        if action == "reject":
            reason = rng.choices(REJECT_REASONS, weights=REJECT_WEIGHTS)[0]
        if action == "edit":
            edit_summary = "[SIMULATED] Reviewer changed the follow-up wording."
        seconds = int(rng.uniform(20, 240))

        cur.execute("""INSERT INTO review_decisions
                       (index_encounter_id, draft_version, action,
                        reject_reason, edit_summary, reviewer,
                        seconds_to_decide)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT DO NOTHING""",
                    (enc_id, VERSION, action, reason, edit_summary,
                     rng.choice(REVIEWERS), seconds))
        decisions += cur.rowcount

    conn.commit()
    cur.close()
    conn.close()
    print(f"drafts added: {drafts}, decisions added: {decisions}")


if __name__ == "__main__":
    main()