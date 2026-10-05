"""Simulate wearable vitals (heart rate, SpO2) for the 30 days after hospital discharge.

Writes one JSON object per line. Each record has the shape planned for DynamoDB:
partition key = patient_id, sort key = ts. For now it goes to a local file; later the
same records can be written to DynamoDB or S3 without changing the generator.

Baselines depend on chronic conditions known at discharge (from the condition ontology):
- chronic cardiovascular condition: higher resting heart rate
- chronic respiratory condition: lower oxygen saturation
Vitals are simulated, not real, so any pattern in them is built in by this script.

Connection comes from the standard PG* environment variables.
Re-running gives identical output (fixed seed).
"""
import argparse
import json
from datetime import timedelta, timezone
from pathlib import Path

import numpy as np
import psycopg2

SEED = 42

EPISODE_SQL = """
WITH s AS (
  SELECT patient_id, start_time, end_time,
         CASE WHEN start_time - LAG(end_time) OVER w < interval '1 day' THEN 0 ELSE 1 END AS new_ep
  FROM encounters
  WHERE encounter_class = 'inpatient'
  WINDOW w AS (PARTITION BY patient_id ORDER BY start_time)
), e AS (
  SELECT *, sum(new_ep) OVER (PARTITION BY patient_id ORDER BY start_time) AS ep FROM s
), episodes AS (
  SELECT patient_id, ep, min(start_time) AS start_time, max(end_time) AS end_time
  FROM e GROUP BY patient_id, ep
), nxt AS (
  SELECT *, LEAD(start_time) OVER (PARTITION BY patient_id ORDER BY start_time) AS next_start FROM episodes
)
SELECT n.patient_id, n.end_time, n.next_start,
  EXISTS (SELECT 1 FROM conditions c JOIN condition_ontology o ON o.code = c.code
          WHERE c.patient_id = n.patient_id AND o.is_chronic = 'Y'
            AND o.category = 'cardiovascular' AND c.start_date <= n.end_time::date) AS cardio,
  EXISTS (SELECT 1 FROM conditions c JOIN condition_ontology o ON o.code = c.code
          WHERE c.patient_id = n.patient_id AND o.is_chronic = 'Y'
            AND o.category = 'respiratory_ent' AND c.start_date <= n.end_time::date) AS resp
FROM nxt n
WHERE n.end_time < (SELECT max(start_time) FROM encounters) - interval '30 days'
ORDER BY random()
LIMIT %(n)s
"""


def simulate(ep, rng, interval_min, days):
    """Yield one reading dict per interval for one discharge episode."""
    start = ep["end_time"].astimezone(timezone.utc)
    end = start + timedelta(days=days)
    if ep["next_start"] is not None:          # monitoring stops if the patient returns
        end = min(end, ep["next_start"].astimezone(timezone.utc))
    steps = int((end - start).total_seconds() // (interval_min * 60))
    if steps <= 0:
        return
    device = f"dev-{int(rng.integers(0, 2**32)):08x}"

    hr_base = rng.normal(72 + (10 if ep["cardio"] else 0), 6)
    sp_base = rng.normal(97.5 - (2.5 if ep["resp"] else 0), 0.6)
    hr_noise = sp_noise = 0.0
    abnormal_left, kind = 0, None
    per_day = 24 * 60 // interval_min

    for i in range(1, steps + 1):
        ts = start + timedelta(minutes=interval_min * i)
        hour = ts.hour + ts.minute / 60
        hr_noise = 0.9 * hr_noise + rng.normal(0, 1.5)       # slowly drifting noise
        sp_noise = 0.9 * sp_noise + rng.normal(0, 0.25)
        hr = hr_base + 5 * np.sin((hour - 9) / 24 * 2 * np.pi) + hr_noise
        sp = sp_base + sp_noise

        if abnormal_left == 0 and rng.random() < (0.15 + 0.1 * (ep["cardio"] or ep["resp"])) / per_day:
            abnormal_left = int(rng.integers(60, 240) // interval_min) or 1   # 1 to 4 hours
            kind = "hr" if rng.random() < 0.5 else "spo2"
        if abnormal_left > 0:
            if kind == "hr":
                hr += rng.uniform(30, 50)
            else:
                sp -= rng.uniform(5, 10)
            abnormal_left -= 1

        yield {
            "patient_id": ep["patient_id"],
            "ts": ts.isoformat().replace("+00:00", "Z"),
            "heart_rate": int(np.clip(round(hr), 35, 190)),
            "spo2": int(np.clip(round(sp), 80, 100)),
            "device_id": device,
        }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=100, help="how many discharge episodes to simulate")
    ap.add_argument("--interval-min", type=int, default=15, help="minutes between readings")
    ap.add_argument("--days", type=int, default=30, help="days of monitoring after discharge")
    ap.add_argument("--out", default="data/vitals/vitals.jsonl")
    args = ap.parse_args()

    with psycopg2.connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT setseed(0.42)")           # same sample every run
        cur.execute(EPISODE_SQL, {"n": args.episodes})
        cols = [d[0] for d in cur.description]
        episodes = [dict(zip(cols, r)) for r in cur.fetchall()]

    rng = np.random.default_rng(SEED)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    with out.open("w") as f:
        for ep in episodes:
            for rec in simulate(ep, rng, args.interval_min, args.days):
                f.write(json.dumps(rec) + "\n")
                rows += 1
    print(f"{len(episodes)} episodes, {rows} readings -> {out} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()