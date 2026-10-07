"""Simulate wearable vitals (heart rate, oxygen saturation) for every scored episode.
Window: 14 days before admission until discharge, one reading every 30 minutes.
The readings are random. They do NOT depend on the risk score or on readmission,
so they carry no real signal: they exist to test the data pipeline.
Output: data/vitals/vitals.jsonl, one reading per line, key = patient_id + ts.
Synthetic data, not for clinical use.

Usage:
  python data_gen/simulate_vitals.py 5     # only the first 5 episodes (test)
  python data_gen/simulate_vitals.py       # all episodes
"""
import json
import math
import random
import sys
from datetime import timedelta, timezone
from pathlib import Path

import psycopg2

SEED = 42
STEP_MIN = 30
DAYS_BEFORE = 14
OUT = Path("data/vitals/vitals.jsonl")

SQL = """
SELECT s.index_encounter_id, s.patient_id, e.start_time, e.end_time
FROM episode_scores s
JOIN encounters e ON e.encounter_id = s.index_encounter_id
ORDER BY s.patient_id, e.start_time
"""


def patient_baseline(patient_id):
    """Each patient has a steady normal level and one watch."""
    r = random.Random(f"{SEED}-{patient_id}")
    return r.gauss(75, 8), r.gauss(97, 1.0), f"watch-{r.randrange(10**6):06d}"


def readings(rng, hr_base, spo2_base, start, end):
    """Yield (time, heart_rate, spo2). Short abnormal bursts happen at random."""
    t = start
    burst_left = 0
    while t <= end:
        hour = t.hour + t.minute / 60
        daily = 4 * math.sin((hour - 6) / 24 * 2 * math.pi)  # a little higher by day
        hr = hr_base + daily + rng.gauss(0, 4)
        spo2 = spo2_base + rng.gauss(0, 0.7)
        if burst_left == 0 and rng.random() < 0.004:
            burst_left = rng.randint(2, 6)
        if burst_left > 0:
            hr += 30
            spo2 -= 6
            burst_left -= 1
        yield t, int(round(hr)), int(round(min(100, max(80, spo2))))
        t += timedelta(minutes=STEP_MIN)


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None

    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(SQL)
    rows = cur.fetchall()
    conn.close()
    if limit:
        rows = rows[:limit]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    seen = set()  # (patient_id, ts): overlapping episodes must not repeat a reading
    n = 0
    with OUT.open("w") as f:
        for enc_id, pat_id, start, end in rows:
            hr_base, spo2_base, device = patient_baseline(pat_id)
            rng = random.Random(f"{SEED}-{enc_id}")
            first = (start - timedelta(days=DAYS_BEFORE)).astimezone(timezone.utc)
            first = first.replace(minute=first.minute // STEP_MIN * STEP_MIN,
                                  second=0, microsecond=0)  # same 30-minute grid
            last = end.astimezone(timezone.utc)
            for t, hr, spo2 in readings(rng, hr_base, spo2_base, first, last):
                key = (pat_id, t)
                if key in seen:
                    continue
                seen.add(key)
                f.write(json.dumps({"patient_id": pat_id, "ts": t.isoformat(),
                                    "heart_rate": hr, "spo2": spo2,
                                    "device_id": device}) + "\n")
                n += 1

    print(f"wrote {n} readings for {len(rows)} episodes to {OUT}")


if __name__ == "__main__":
    main()