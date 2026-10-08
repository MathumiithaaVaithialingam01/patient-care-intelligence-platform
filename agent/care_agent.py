"""Care agent: load -> risk gate -> draft -> PAUSE for a person -> save.
Nothing is saved until a person approves, edits or rejects the draft.
Synthetic data, not for clinical use.

Usage:  python agent/care_agent.py e6c65e2e     (first letters of an episode id)
"""
import json
import sys
import time
from pathlib import Path
from typing import TypedDict

import psycopg2
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, interrupt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "data_gen"))
from make_v4_drafts import SQL, raising_reasons
from make_v5_drafts import build_plan

MIN_RAISING = 2          # risk gate: draft only if at least this many reasons raise risk
VERSION = "agent1"       # draft_version used for plans made by the agent
REVIEWER = "author"
REJECT_REASONS = ["wrong_priority", "missing_context", "too_generic", "unsupported_claim"]


class State(TypedDict, total=False):
    prefix: str
    enc_id: str
    pat_id: str
    band: str
    score: float
    reasons: list
    note_id: str
    note_text: str
    n_raising: int
    decision: str      # "draft" or "skip"
    plan: str
    error: str
    review: dict       # what the person decided
    saved: bool


def load(state):
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(SQL)
    rows = cur.fetchall()
    conn.close()
    for enc_id, pat_id, score, band, reasons, note_id, note_text in rows:
        if str(enc_id).startswith(state["prefix"]):
            return {"enc_id": str(enc_id), "pat_id": pat_id, "band": band,
                    "score": float(score), "reasons": reasons,
                    "note_id": note_id, "note_text": note_text}
    raise ValueError(f"no medium/high episode starts with {state['prefix']}")


def gate(state):
    n = len(raising_reasons(state["reasons"]))
    return {"n_raising": n, "decision": "draft" if n >= MIN_RAISING else "skip"}


def draft(state):
    try:
        plan = build_plan(state["band"], state["score"], state["reasons"],
                          state["note_id"], state["note_text"])
        return {"plan": plan}
    except Exception as e:
        return {"error": str(e)}


def review(state):
    """The pause. The graph stops here until a person answers."""
    answer = interrupt({"plan": state["plan"]})
    return {"review": answer}


def save(state):
    r = state["review"]
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute("""INSERT INTO draft_plans
                   (index_encounter_id, draft_version, patient_id, risk_score,
                    risk_band, plan_text, citations)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT DO NOTHING""",
                (state["enc_id"], VERSION, state["pat_id"], state["score"],
                 state["band"], state["plan"],
                 json.dumps([{"note_id": state["note_id"]}])))
    cur.execute("""INSERT INTO review_decisions
                   (index_encounter_id, draft_version, action, reject_reason,
                    edit_summary, reviewer, seconds_to_decide)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT DO NOTHING""",
                (state["enc_id"], VERSION, r["action"], r.get("reject_reason"),
                r.get("edit_summary"), r.get("reviewer") or REVIEWER, r.get("seconds")))
    conn.commit()
    conn.close()
    return {"saved": True}


def after_gate(state):
    return "draft" if state["decision"] == "draft" else END


def after_draft(state):
    return END if state.get("error") else "review"


def build_graph():
    g = StateGraph(State)
    g.add_node("load", load)
    g.add_node("gate", gate)
    g.add_node("draft", draft)
    g.add_node("review", review)
    g.add_node("save", save)
    g.add_edge(START, "load")
    g.add_edge("load", "gate")
    g.add_conditional_edges("gate", after_gate, {"draft": "draft", END: END})
    g.add_conditional_edges("draft", after_draft, {"review": "review", END: END})
    g.add_edge("review", "save")
    g.add_edge("save", END)
    return g.compile(checkpointer=MemorySaver())


def ask_person():
    """Ask in the terminal. Returns the decision as a dict."""
    start = time.time()
    while True:
        action = input("approve / edit / reject: ").strip().lower()
        if action in ("approve", "edit", "reject"):
            break
    out = {"action": action}
    if action == "edit":
        out["edit_summary"] = input("Paste the edited plan (one line): ").strip()
    if action == "reject":
        while True:
            reason = input(f"reason {REJECT_REASONS}: ").strip()
            if reason in REJECT_REASONS:
                break
        out["reject_reason"] = reason
    out["seconds"] = int(time.time() - start)
    return out


if __name__ == "__main__":
    app = build_graph()
    cfg = {"configurable": {"thread_id": sys.argv[1]}}
    out = app.invoke({"prefix": sys.argv[1]}, cfg)
    print(f"episode {out['enc_id'][:8]} | {out['band']} | score {out['score']:.2f} "
          f"| reasons that raise risk: {out['n_raising']} | gate: {out['decision']}")
    if "__interrupt__" not in out:
        print(out.get("error") or "(skipped by the risk gate, no draft, nothing saved)")
    else:
        print("\n" + out["__interrupt__"][0].value["plan"] + "\n")
        answer = ask_person()
        final = app.invoke(Command(resume=answer), cfg)
        print("saved:", final.get("saved"), "| action:", answer["action"])