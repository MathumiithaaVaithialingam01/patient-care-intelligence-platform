"""Make fake care-plan drafts and fake clinician reviews from the real episode scores.

Drafts exist only for medium and high risk episodes (the risk gate).
The reviewer is SIMULATED by simple rules that react to the draft itself:
a draft with no citation, or no stated reasons, is more likely to be edited or
rejected. The effect sizes come from these rules, so they show the pipeline
works. They are not evidence about real clinician behaviour.
Usage: python data_gen/simulate_reviews.py v1   (or v2)
Safe to re-run: existing drafts and decisions are skipped.
"""
import json
import random
import sys

import psycopg2

VERSION = sys.argv[1] if len(sys.argv) > 1 else "v1"
SEED = {"v1": 42, "v2": 43}.get(VERSION, 44)
REVIEWERS = ["reviewer_a", "reviewer_b", "reviewer_c"]

WORDS = {
    "days_since_last_discharge": "days since last discharge",
    "prior_inpatient_12m": "inpatient stays in past 12 months",
    "prior_visits_12m": "visits in past 12 months",
    "prior_ed_12m": "emergency visits in past 12 months",
    "n_chronic": "chronic conditions",
    "n_clinical_active": "active clinical conditions",
    "los_days": "length of stay (days)",
    "n_stays_in_episode": "stays in this episode",
    "age_at_discharge": "age",
    "is_male": "male sex",
}

SQL = """
SELECT s.index_encounter_id, s.patient_id, s.risk_score, s.risk_band,
       s.top_reasons, n.note_id
FROM episode_scores s
LEFT JOIN clinical_notes n ON n.encounter_id = s.index_encounter_id
WHERE s.risk_band IN ('medium', 'high')
ORDER BY s.index_encounter_id
"""


def write_draft(version, band, score, reasons, note_id):
    """v1 = generic template. v2 = states the reasons and cites the discharge note."""
    if version == "v1":
        text = (f"[SIMULATED DRAFT v1] Care plan for a {band}-risk patient. "
                "Follow up within 7 days, review medicines, check vitals.")
        return text, []
    why = "; ".join(f"{WORDS.get(r['feature'], r['feature'])} = {r['value']} ({r['effect']})"
                    for r in reasons)
    text = (f"[SIMULATED DRAFT v2] {band.title()}-risk patient (score {score:.2f}). "
            f"Main reasons: {why}. Plan: book a follow-up within 7 days, review "
            f"medicines for the active chronic conditions, check recent vitals. "
            f"Source: discharge note {note_id}.")
    return text, [{"note_id": note_id}]


def reviewer_odds(band, has_citation, has_reasons):
    reject, edit = 0.10, 0.18
    if not has_citation:
        reject, edit = reject + 0.08, edit + 0.04
    if not has_reasons:
        reject, edit = reject + 0.06, edit + 0.04
    if band == "high":
        reject += 0.03
    return {"approve": 1 - reject - edit, "edit": edit, "reject": reject}


def reject_reason(rng, has_citation, has_reasons):
    w = {"wrong_priority": 10, "missing_context": 15, "too_generic": 15,
         "unsupported_claim": 10, "other": 5}
    if not has_citation:
        w["unsupported_claim"] += 25
    if not has_reasons:
        w["too_generic"] += 20
        w["wrong_priority"] += 5
    return rng.choices(list(w), weights=list(w.values()))[0]


def main():
    rng = random.Random(SEED)
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(SQL)
    rows = cur.fetchall()

    drafts = decisions = 0
    for enc_id, pat_id, score, band, reasons, note_id in rows:
        plan, citations = write_draft(VERSION, band, float(score), reasons, note_id)
        has_citation = bool(citations)
        has_reasons = VERSION != "v1"

        cur.execute("""INSERT INTO draft_plans
                       (index_encounter_id, draft_version, patient_id, risk_score,
                        risk_band, plan_text, citations)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT DO NOTHING""",
                    (enc_id, VERSION, pat_id, score, band, plan, json.dumps(citations)))
        drafts += cur.rowcount

        odds = reviewer_odds(band, has_citation, has_reasons)
        action = rng.choices(list(odds), weights=list(odds.values()))[0]
        reason = reject_reason(rng, has_citation, has_reasons) if action == "reject" else None
        edit_summary = "[SIMULATED] Reviewer changed the follow-up wording." if action == "edit" else None

        cur.execute("""INSERT INTO review_decisions
                       (index_encounter_id, draft_version, action, reject_reason,
                        edit_summary, reviewer, seconds_to_decide)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT DO NOTHING""",
                    (enc_id, VERSION, action, reason, edit_summary,
                     rng.choice(REVIEWERS), int(rng.uniform(20, 240))))
        decisions += cur.rowcount

    conn.commit()
    conn.close()
    print(f"version {VERSION}: drafts added {drafts}, decisions added {decisions}")


if __name__ == "__main__":
    main()