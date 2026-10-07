import psycopg2
import streamlit as st

st.title("Care plan review (synthetic data)")

conn = psycopg2.connect()
cur = conn.cursor()
cur.execute("SELECT draft_version, count(*) FROM draft_plans GROUP BY 1 ORDER BY 1")
rows = cur.fetchall()
conn.close()

st.write("Drafts in the database, by version:")
for version, n in rows:
    st.write(f"{version}: {n} drafts")

st.divider()

version = st.selectbox("Draft version", ["v1", "v2"])

conn = psycopg2.connect()
cur = conn.cursor()
cur.execute("""
    SELECT d.index_encounter_id, d.risk_band, d.risk_score, d.plan_text, n.note_text
    FROM draft_plans d
    LEFT JOIN clinical_notes n ON n.encounter_id = d.index_encounter_id
    WHERE d.draft_version = %s
    ORDER BY d.risk_score DESC
    LIMIT 1
""", (version,))
row = cur.fetchone()
conn.close()

enc_id, band, score, plan, note = row
st.subheader(f"Episode {enc_id[:8]}  |  {band} risk  |  score {float(score):.2f}")
st.write("Draft care plan:")
st.info(plan)
st.write("Discharge note the draft is based on:")
st.text(note)