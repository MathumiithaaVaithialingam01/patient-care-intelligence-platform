"""Check the risk gate against what really happened (readmitted_30d).
Usage: python agent/check_gate.py
"""
import sys
from collections import defaultdict
from pathlib import Path

import psycopg2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "data_gen"))
from make_v4_drafts import SQL, raising_reasons

MIN_RAISING = 2   # keep the same as in care_agent.py

cur = psycopg2.connect().cursor()
cur.execute(SQL)
rows = cur.fetchall()
cur.execute("SELECT index_encounter_id, readmitted_30d FROM training_set")
label = dict(cur.fetchall())

count = defaultdict(int)
readm = defaultdict(int)
for r in rows:
    enc_id, band, reasons = r[0], r[3], r[4]
    gate = "drafted" if len(raising_reasons(reasons)) >= MIN_RAISING else "skipped"
    for key in ((gate, band), (gate, "all")):
        count[key] += 1
        readm[key] += int(label.get(enc_id) or 0)

print(f"{'gate':8} {'band':7} {'episodes':>8} {'readmitted':>10} {'rate':>6}")
for key in sorted(count):
    n, k = count[key], readm[key]
    print(f"{key[0]:8} {key[1]:7} {n:8d} {k:10d} {k / n:6.1%}")