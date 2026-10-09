"""Load the simulated vitals file into a raw table in Postgres.
Safe to re-run: the table is emptied first. Synthetic data, random by design.

Usage: python data_gen/load_vitals.py
"""
import csv
import io
import json
from pathlib import Path
import psycopg2
from pipeline_utils import retry

FILE = Path(__file__).resolve().parent.parent / "data" / "vitals" / "vitals.jsonl"

DDL = """
CREATE TABLE IF NOT EXISTS raw_vitals (
    patient_id text NOT NULL,
    ts         timestamptz NOT NULL,
    heart_rate numeric,
    spo2       numeric,
    device_id  text,
    PRIMARY KEY (patient_id, ts)
)
"""


@retry(tries=3, wait=2.0, step="load vitals into postgres")
def load_into_postgres(buf, expected):
    """Replace the table contents in one transaction.
    Safe to retry: if anything fails, nothing is saved."""
    buf.seek(0)
    conn = psycopg2.connect()
    try:
        cur = conn.cursor()
        cur.execute(DDL)
        cur.execute("TRUNCATE raw_vitals")
        cur.copy_expert("COPY raw_vitals (patient_id, ts, heart_rate, spo2, device_id) "
                        "FROM STDIN WITH (FORMAT csv)", buf)
        cur.execute("SELECT COUNT(*) FROM raw_vitals")
        in_table = cur.fetchone()[0]
        if in_table != expected:
            raise RuntimeError(f"row count mismatch: file {expected}, table {in_table}")
        conn.commit()
    finally:
        conn.close()


def main():
    if not FILE.exists():
        raise SystemExit(f"vitals file not found: {FILE} (run the simulator first)")

    buf = io.StringIO()
    writer = csv.writer(buf)
    n = 0
    with open(FILE) as f:
        for line in f:
            r = json.loads(line)
            writer.writerow([r["patient_id"], r["ts"], r["heart_rate"],
                             r["spo2"], r["device_id"]])
            n += 1

    load_into_postgres(buf, n)
    print(f"loaded {n} readings into raw_vitals")


if __name__ == "__main__":
    main()