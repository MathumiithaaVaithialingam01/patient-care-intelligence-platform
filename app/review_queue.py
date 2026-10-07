import time

import psycopg2
import streamlit as st

st.set_page_config(page_title="Care plan review", layout="wide")

VERSION = "v3"
REASONS = ["unsupported_claim", "wrong_priority", "too_generic",
           "missing_context", "other"]


def run(sql, params=(), fetch=False):
    """Connect, run one SQL statement, save, close. Returns rows if fetch=True."""
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(sql, params)
    result = cur.fetchall() if fetch else None
    conn.commit()
    conn.close()
    return result


st.title("Care plan review queue (synthetic data)")
reviewer = st.text_input("Reviewer name", value="reviewer_you")

counts = run("""
    SELECT count(*) FILTER (WHERE r.decision_id IS NULL), count(r.decision_id)
    FROM draft_plans d
    LEFT JOIN review_decisions r USING (index_encounter_id, draft_version)
    WHERE d.draft_version = %s
""", (VERSION,), fetch=True)
waiting, done = counts[0]
c1, c2, c3 = st.columns(3)
c1.metric("Draft version", VERSION)
c2.metric("Waiting", waiting)
c3.metric("Reviewed", done)

rows = run("""
    SELECT d.index_encounter_id, d.risk_band, d.risk_score, d.plan_text,
           s.top_reasons, n.note_text
    FROM draft_plans d
    LEFT JOIN review_decisions r USING (index_encounter_id, draft_version)
    JOIN episode_scores s ON s.index_encounter_id = d.index_encounter_id
    JOIN clinical_notes n ON n.encounter_id = d.index_encounter_id
    WHERE d.draft_version = %s AND r.decision_id IS NULL
        ORDER BY EXISTS (
        SELECT 1 FROM draft_plans d2
        JOIN review_decisions r2 USING (index_encounter_id, draft_version)
        WHERE d2.patient_id = d.patient_id AND d2.draft_version = d.draft_version
    ), md5(d.index_encounter_id)
    LIMIT 1
""", (VERSION,), fetch=True)

if not rows:
    st.success("The queue is empty. Every draft has a decision.")
    st.stop()

enc_id, band, score, plan, reasons, note = rows[0]

# start a stopwatch when a new draft appears
if st.session_state.get("shown_for") != enc_id:
    st.session_state["shown_for"] = enc_id
    st.session_state["shown_at"] = time.time()

st.divider()
st.subheader(f"Episode {enc_id[:8]}  |  {band} risk  |  score {float(score):.2f}")

left, right = st.columns([3, 2])

with left:
    st.write("Draft care plan:")
    st.info(plan)
    st.write("Why the model scored it this way:")
    for r in reasons:
        st.write(f"- {r['feature']} = {r['value']} ({r['effect']})")

with right:
    st.write("Discharge note the draft is based on:")
    with st.container(border=True):
        st.text(note)

st.divider()
st.markdown("#### Your decision")
action = st.radio("Decision", ["approve", "edit", "reject"], horizontal=True,
                  key=f"action_{enc_id}", label_visibility="collapsed")
reason = None
edit_text = ""
if action == "reject":
    reason = st.selectbox("Reason for rejecting", REASONS, key=f"reason_{enc_id}")
if action == "edit":
    edit_text = st.text_area("What did you change?", key=f"edit_{enc_id}")
submitted = st.button("Save decision", key=f"save_{enc_id}")

if submitted:
    if not reviewer.strip():
        st.error("Please type a reviewer name.")
    elif action == "edit" and not edit_text.strip():
        st.error("Please say what you changed.")
    else:
        seconds = int(time.time() - st.session_state["shown_at"])
        run("""INSERT INTO review_decisions
               (index_encounter_id, draft_version, action, reject_reason,
                edit_summary, reviewer, seconds_to_decide)
               VALUES (%s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT DO NOTHING""",
            (enc_id, VERSION, action,
             reason if action == "reject" else None,
             edit_text.strip() if action == "edit" else None,
             reviewer.strip(), seconds))
        st.rerun()