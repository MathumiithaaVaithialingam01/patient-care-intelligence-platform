import os
import re
import time

import psycopg2
import streamlit as st

st.set_page_config(page_title="Care plan review", layout="wide")

VERSION = os.environ.get("DRAFT_VERSION", "v6")
REASONS = ["unsupported_claim", "wrong_priority", "too_generic",
           "missing_context", "other"]

st.markdown("""<style>
.block-container {padding-top: 2rem; max-width: 1200px;}
h1 {font-weight: 700; letter-spacing: -0.5px;}
div[data-testid="stMetricValue"] {font-size: 1.6rem;}
div[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 12px;}
</style>""", unsafe_allow_html=True)


def run(sql, params=(), fetch=False):
    """Connect, run one SQL statement, save, close. Returns rows if fetch=True."""
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(sql, params)
    result = cur.fetchall() if fetch else None
    conn.commit()
    conn.close()
    return result


def clean_plan(text):
    """Hide the draft tag on screen. The stored text is not changed."""
    return re.sub(r"^\[SIMULATED DRAFT[^\]]*\]\s*", "", text).strip()


def clean_note(text):
    return text.replace(" (simulated)", "")


st.title("Care plan review")

counts = run("""
    SELECT count(*) FILTER (WHERE r.decision_id IS NULL), count(r.decision_id)
    FROM draft_plans d
    LEFT JOIN review_decisions r USING (index_encounter_id, draft_version)
    WHERE d.draft_version = %s
""", (VERSION,), fetch=True)
waiting, done = counts[0]

with st.container(border=True):
    a, b, c, d = st.columns([2, 1, 1, 1])
    reviewer = a.text_input("Reviewer name", value="reviewer_you")
    b.metric("Round", VERSION)
    c.metric("Waiting", waiting)
    d.metric("Reviewed", done)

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
shown = clean_plan(plan)

# start a stopwatch when a new draft appears
if st.session_state.get("shown_for") != enc_id:
    st.session_state["shown_for"] = enc_id
    st.session_state["shown_at"] = time.time()

colour = {"high": ":red", "medium": ":orange"}.get(band, ":green")
st.markdown(f"### Episode {enc_id[:8]}  ·  {colour}[{band.title()} risk]"
            f"  ·  score {float(score):.2f}")

left, right = st.columns([3, 2])

with left:
    with st.container(border=True):
        st.markdown("**Draft care plan**")
        body, _, source = shown.partition(" Source:")
        for sentence in re.split(r"(?<=[.])\s+", body):
            st.write(sentence)
        if source:
            st.caption("Source:" + source)
    with st.container(border=True):
        st.markdown("**Why the model scored it this way**")
        for r in reasons:
            tone = ":red" if "raises" in str(r["effect"]) else ":green"
            st.markdown(f"- {r['feature']} = {r['value']}  {tone}[{r['effect']}]")

with right:
    with st.container(border=True):
        st.markdown("**Discharge note**")
        st.markdown("  \n".join(clean_note(note).splitlines()))

with st.container(border=True):
    st.markdown("**Your decision**")
    action = st.radio("Decision", ["approve", "edit", "reject"], horizontal=True,
                      key=f"action_{enc_id}", label_visibility="collapsed")
    reason = None
    edit_text = ""
    final_text = shown
    if action == "reject":
        reason = st.selectbox("Reason for rejecting", REASONS, key=f"reason_{enc_id}")
    if action == "edit":
        final_text = st.text_area("Corrected draft (edit the text below)", value=shown,
                                  height=200, key=f"final_{enc_id}")
        edit_text = st.text_area("In one line, what did you change and why?",
                                 key=f"edit_{enc_id}")
    submitted = st.button("Save decision", type="primary", key=f"save_{enc_id}")

if submitted:
    if not reviewer.strip():
        st.error("Please type a reviewer name.")
    elif action == "edit" and not edit_text.strip():
        st.error("Please say what you changed.")
    elif action == "edit" and final_text.strip() == shown.strip():
        st.error("The draft text is unchanged. Edit it above, or choose approve.")
    else:
        seconds = int(time.time() - st.session_state["shown_at"])
        run("""INSERT INTO review_decisions
               (index_encounter_id, draft_version, action, reject_reason,
                edit_summary, reviewer, seconds_to_decide, final_plan_text)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT DO NOTHING""",
            (enc_id, VERSION, action,
             reason if action == "reject" else None,
             edit_text.strip() if action == "edit" else None,
             reviewer.strip(), seconds,
             None if action == "reject" else final_text.strip()))
        st.rerun()