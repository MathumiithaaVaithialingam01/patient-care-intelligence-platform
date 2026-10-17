import pandas as pd
import psycopg2
import streamlit as st
import altair as alt

st.set_page_config(page_title="Review results", layout="wide")
HIDDEN = ["v1", "v2", "agent1"]  # v1, v2: simulated reviewers; agent1: agent-page test


def query(sql, params=()):
    """Run one SELECT and return the result as a table."""
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(sql, params)
    cols = [c[0] for c in cur.description]
    rows = cur.fetchall()
    conn.close()
    return pd.DataFrame(rows, columns=cols)


st.title("Review results")
st.caption("What happened to the AI drafts after a person looked at them. "
           "Override = the person edited or rejected the draft. "
           "Rounds v1 and v2 (simulated reviewers, pipeline test) and agent1 "
           "(agent test) are not shown.")

rounds = query("""
    SELECT draft_version AS version,
           count(*) AS reviewed,
           count(*) FILTER (WHERE action = 'approve') AS approved,
           count(*) FILTER (WHERE action = 'edit') AS edited,
           count(*) FILTER (WHERE action = 'reject') AS rejected,
           round(100.0 * count(*) FILTER (WHERE action <> 'approve') / count(*), 0)
               AS override_pct,
           round(avg(seconds_to_decide), 0) AS avg_seconds
    FROM review_decisions
    WHERE draft_version <> ALL(%s)
    GROUP BY draft_version
    ORDER BY draft_version
""", (HIDDEN,))
if rounds.empty:
    st.info("No decisions yet.")
    st.stop()
rounds = rounds.astype({"override_pct": float, "avg_seconds": float})

st.subheader("Override rate by round")
chart = alt.Chart(rounds).mark_bar().encode(
    x=alt.X("version:N", title="Round", axis=alt.Axis(labelAngle=0)),
    y=alt.Y("override_pct:Q", title="Override rate (%)",
            scale=alt.Scale(domain=[0, 100])),
    tooltip=["version", "override_pct"],
)
st.altair_chart(chart, use_container_width=True)
st.dataframe(rounds, hide_index=True, use_container_width=True)

st.subheader("Why drafts were rejected")
reasons = query("""
    SELECT draft_version AS version, reject_reason AS reason, count(*) AS n
    FROM review_decisions
    WHERE action = 'reject' AND draft_version <> ALL(%s)
    GROUP BY 1, 2 ORDER BY 1, 3 DESC
""", (HIDDEN,))
if reasons.empty:
    st.info("No rejections yet.")
else:
    st.dataframe(reasons.pivot(index="reason", columns="version", values="n")
                 .fillna(0).astype(int), use_container_width=True)

st.subheader("Override rate by risk band")
version = st.selectbox("Round", rounds["version"].tolist(),
                       index=len(rounds) - 1)
by_band = query("""
    SELECT d.risk_band AS band,
           count(*) AS reviewed,
           count(*) FILTER (WHERE r.action <> 'approve') AS overridden
    FROM review_decisions r
    JOIN draft_plans d USING (index_encounter_id, draft_version)
    WHERE r.draft_version = %s
    GROUP BY 1 ORDER BY 1
""", (version,))
st.dataframe(by_band, hide_index=True, use_container_width=True)

st.subheader("What the code check caught (from the call log)")
calls = query("""
    SELECT draft_version AS version,
           count(DISTINCT index_encounter_id) AS drafts,
           count(*) AS model_calls,
           count(*) FILTER (WHERE NOT passed) AS failed_checks
    FROM llm_calls GROUP BY 1 ORDER BY 1
""")
if calls.empty:
    st.info("No logged calls yet. New drafts are logged from now on.")
else:
    st.dataframe(calls, hide_index=True, use_container_width=True)
    flags = query("""
        SELECT f AS flagged_word, count(*) AS times
        FROM llm_calls, jsonb_array_elements_text(guard_flags) AS f
        GROUP BY 1 ORDER BY 2 DESC
    """)
    st.dataframe(flags, hide_index=True, use_container_width=True)