"""Notes assistant page: ask about one patient's notes, with citations.

Run:  python -m streamlit run app/notes_page.py   (after: source env.sh)
Synthetic data only.
"""
import sys
from collections import Counter
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "notes_assistant"))
import answer  # noqa: E402
import search  # noqa: E402

st.set_page_config(page_title="Notes assistant", layout="wide")
st.title("Notes assistant (synthetic data)")
st.caption(
    "Answers come only from this patient's discharge notes. Every answer must cite "
    "its notes, and is checked before it is shown as verified."
)

search._load()
counts = Counter(n["patient_id"] for n in search._meta)
patients = [p for p, _ in counts.most_common()]
text_by_id = {n["note_id"]: n["note_text"] for n in search._meta}

patient_id = st.selectbox(
    "Patient",
    patients,
    format_func=lambda p: f"{p[:8]}...  ({counts[p]} notes)",
)
mode = st.radio(
    "What do you want?",
    ["Summarize the last 3 visits", "Ask a question"],
    horizontal=True,
)

if mode == "Ask a question":
    question = st.text_input(
        "Your question",
        placeholder="Was the patient ever admitted to a gynecology service?",
    )
    recent = False
else:
    question = "Summarize the last 3 visits."
    recent = True

if st.button("Get answer", type="primary") and question.strip():
    with st.spinner("Reading the notes..."):
        result = answer.answer(patient_id, question.strip(), recent=recent)
    if result["ok"]:
        st.success("Checks passed: " + result["reason"])
        st.markdown(result["answer"])
    else:
        st.warning(
            "Not verified: " + result["reason"] + ". A person should check the notes below."
        )
        with st.expander("Show the unverified answer"):
            st.markdown(result["answer"])
    st.subheader("Notes used")
    for s in result["sources"]:
        with st.expander(f"[{s['label']}]  {s['date']}  ({s['note_id'][:10]}...)"):
            st.text(text_by_id[s["note_id"]])