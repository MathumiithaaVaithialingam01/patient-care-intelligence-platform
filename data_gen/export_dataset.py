"""Export reviewed drafts as a JSONL file: one line per reviewed draft, with the
prompt, the model's draft and the human's decision (and corrected text if edited).
Only drafts made after the call log existed have a saved prompt, so older rounds
are not included. Synthetic data. Too small, and reviewed by one non-clinician,
to train a model on; this shows the format.

Usage: python data_gen/export_dataset.py
"""
import json
import os

import psycopg2

OUT = "exports/review_dataset.jsonl"

SQL = """
    SELECT r.index_encounter_id, r.draft_version, r.action, r.reject_reason,
           r.edit_summary, r.reviewer, r.final_plan_text, d.plan_text,
           c.model, c.system_prompt, c.user_prompt
    FROM review_decisions r
    JOIN draft_plans d USING (index_encounter_id, draft_version)
    JOIN llm_calls c ON c.index_encounter_id = r.index_encounter_id
                    AND c.draft_version = r.draft_version
                    AND c.passed
    ORDER BY r.decided_at
"""


def main():
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(SQL)
    cols = [c[0] for c in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    conn.close()

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    counts = {"approve": 0, "edit": 0, "reject": 0}
    with open(OUT, "w") as f:
        for r in rows:
            record = {
                "episode": r["index_encounter_id"],
                "round": r["draft_version"],
                "model": r["model"],
                "prompt": {"system": r["system_prompt"], "user": r["user_prompt"]},
                "model_draft": r["plan_text"],
                "decision": r["action"],
                "human_final": r["final_plan_text"],
                "reject_reason": r["reject_reason"],
                "edit_summary": r["edit_summary"],
                "reviewer": r["reviewer"],
            }
            f.write(json.dumps(record) + "\n")
            counts[r["action"]] += 1
    print(f"wrote {len(rows)} lines to {OUT}: {counts}")


if __name__ == "__main__":
    main()