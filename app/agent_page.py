"""Agent page: run the care agent for one episode, read the draft, decide.
The agent pauses at the human step. Nothing is saved until you press Save.
Synthetic data, not for clinical use.

Start it in a terminal where the PG settings and GROQ_API_KEY are set:
  python -m streamlit run app/agent_page.py
"""
import re
import sys
import time
import uuid
from pathlib import Path

import psycopg2
import streamlit as st
from langgraph.types import Command

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))
from care_agent import VERSION, build_graph

st.set_page_config(page_title="Care agent", layout="wide")

REASONS = ["unsupported_claim", "wrong_priority", "too_generic",
           "missing_context", "other"]

BAND_LABEL = {"high": "🔴 High", "medium": "🟠 Medium", "low": "🟢 Low"}

LABELS = {
    "days_since_last_discharge": "Days since last discharge",
    "n_chronic": "Long-term conditions",
    "prior_ed_12m": "Emergency visits, past 12 months",
    "prior_visits_12m": "All visits, past 12 months",
    "prior_inpatient_12m": "Hospital stays, past 12 months",
    "los_days": "Length of stay (days)",
    "n_stays_in_episode": "Stays in this episode",
    "n_clinical_active": "Active clinical conditions",
    "age_at_discharge": "Age at discharge",
    "gender": "Gender",
}


def label(feature):
    return LABELS.get(feature, feature.replace("_", " ").capitalize())


def nice(value):
    if value is None:
        return "not recorded"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(number)) if number.is_integer() else f"{number:.1f}"


def plan_parts(plan):
    """Split the saved plan text into sentences and the source id (display only)."""
    text, source = plan, ""
    m = re.search(r"\s*Source: discharge note (\S+?)\.?$", text)
    if m:
        source = m.group(1)
        text = text[:m.start()]
    text = re.sub(r"^\[[^\]]*\]\s*", "", text)
    text = re.sub(r"^\w+-risk patient \(score [\d.]+\)\.\s*", "", text)
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text.strip())
    return sentences, source


def note_lines(note):
    """Turn the discharge note into short lines with a bold label (display only)."""
    head = "DISCHARGE NOTE (simulated). "
    lines = []
    for line in note.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith(head):
            lines.append("**Stay:** " + line[len(head):])
        elif ": " in line:
            key, value = line.split(": ", 1)
            lines.append(f"**{key}:** {value}")
        else:
            lines.append(line)
    return lines


def already_decided(enc_id):
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM review_decisions "
                "WHERE index_encounter_id = %s AND draft_version = %s",
                (enc_id, VERSION))
    found = cur.fetchone() is not None
    conn.close()
    return found


if "graph" not in st.session_state:
    st.session_state["graph"] = build_graph()
graph = st.session_state["graph"]

st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem; max-width: 1200px;}
    h1 {font-weight: 700; letter-spacing: -0.5px;}
    h4 {margin-top: 0.5rem;}
    div[data-testid="stMetricValue"] {font-size: 1.6rem;}
    div[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 12px;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Care Agent")
st.caption("Synthetic data, not for clinical use. The agent loads an episode, applies the "
           "risk gate, drafts a care plan with a language model, then pauses for you. "
           "Nothing is saved until you decide.")

with st.container(border=True):
    a, b, c = st.columns([2, 2, 1])
    reviewer = a.text_input("Reviewer name", value="reviewer_you")
    if st.session_state.pop("clear_prefix", False):
        st.session_state["prefix_box"] = ""
    prefix = b.text_input("Episode id starts with", key="prefix_box",
                          placeholder="for example e6c65e2e")
    c.markdown("<div style='height:1.8rem'></div>", unsafe_allow_html=True)
    run_clicked = c.button("Run agent", type="primary", use_container_width=True)

if run_clicked:
    if not prefix.strip():
        st.error("Please type the first letters of an episode id.")
    else:
        thread = {"configurable": {"thread_id": str(uuid.uuid4())}}
        with st.spinner("The agent is working..."):
            try:
                out = graph.invoke({"prefix": prefix.strip()}, thread)
            except Exception as e:
                st.session_state["out"] = None
                st.error(f"The agent stopped: {e}")
            else:
                st.session_state.update(thread=thread, out=out,
                                        shown_at=time.time(), msg=None)

if st.session_state.get("msg"):
    st.success(st.session_state["msg"])

out = st.session_state.get("out")
if not out:
    st.stop()

enc_id = out["enc_id"]
st.divider()
with st.container(border=True):
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Episode", enc_id[:8])
    c2.metric("Risk level", BAND_LABEL.get(out["band"], out["band"]))
    c3.metric("Risk score", f"{out['score']:.2f}")
    c4.metric("Reasons that raise risk", out["n_raising"])
    c5.metric("Risk gate", out["decision"].capitalize())
    st.caption(f"Draft version: {VERSION}. The score is a ranking, not a probability.")

if "__interrupt__" not in out:
    if out.get("error"):
        st.error(f"The draft failed: {out['error']}")
    else:
        st.warning("The risk gate skipped this episode: no draft, nothing saved.")
    st.stop()

if already_decided(enc_id):
    st.warning("This episode already has a decision for this version. "
               "Saving again would do nothing. Try another episode.")
    st.stop()

left, right = st.columns([3, 2])
with left:
    st.markdown("#### Draft care plan")
    sentences, source = plan_parts(out["plan"])
    with st.container(border=True):
        st.markdown("\n".join(f"- {s}" for s in sentences))
        st.caption(f"Source: discharge note {source}")
    st.markdown("#### Why the model scored it this way")
    for r in out["reasons"]:
        effect = str(r["effect"])
        colour = "red" if "raises" in effect else "green"
        st.markdown(f"- {label(r['feature'])}: **{nice(r['value'])}** "
                    f"→ :{colour}[{effect}]")
with right:
    st.markdown("#### Discharge note")
    with st.container(border=True):
        st.markdown("\n".join(f"- {line}" for line in note_lines(out["note_text"])))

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
        answer = {"action": action, "reviewer": reviewer.strip(),
                  "seconds": int(time.time() - st.session_state["shown_at"])}
        if action == "reject":
            answer["reject_reason"] = reason
        if action == "edit":
            answer["edit_summary"] = edit_text.strip()
        graph.invoke(Command(resume=answer), st.session_state["thread"])
        st.session_state["msg"] = f"Saved: {action} for episode {enc_id[:8]}."
        st.session_state["out"] = None
        st.session_state["clear_prefix"] = True
        st.rerun()