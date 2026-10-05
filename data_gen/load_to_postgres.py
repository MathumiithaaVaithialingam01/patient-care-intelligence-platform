"""Load Synthea CSVs into Postgres, keeping the last 10 years of encounters.

Connection comes from the standard PG* environment variables (PGHOST, PGPORT,
PGDATABASE, PGUSER, PGPASSWORD), so no credentials live in the code.
Safe to re-run: existing rows are skipped (ON CONFLICT DO NOTHING).
"""
import os
import sys
from pathlib import Path

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

SYNTHEA_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ["SYNTHEA_DIR"]).expanduser()


def read(name):
    # Everything as text, so ZIP codes and codes keep their leading zeros.
    return pd.read_csv(SYNTHEA_DIR / name, dtype=str)


def to_rows(df):
    # Blank cells become NULL in the database.
    return list(df.astype(object).where(df.notna(), None).itertuples(index=False, name=None))


def load(cur, table, cols, df):
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES %s ON CONFLICT DO NOTHING"
    execute_values(cur, sql, to_rows(df), page_size=5000)
    cur.execute(f"SELECT count(*) FROM {table}")
    print(f"{table}: {len(df)} rows sent, {cur.fetchone()[0]} now in table")


patients = read("patients.csv")
providers = read("providers.csv")
encounters = read("encounters.csv")
conditions = read("conditions.csv")

# Keep the last 10 years, counted back from the newest encounter in the data.
start = pd.to_datetime(encounters["START"], utc=True)
cutoff = start.max() - pd.DateOffset(years=10)
encounters = encounters[start >= cutoff]
conditions = conditions[conditions["ENCOUNTER"].isin(encounters["Id"])]
print(f"Cutoff {cutoff.date()}: {len(encounters)} encounters, {len(conditions)} conditions kept")

patients = patients.rename(columns={
    "Id": "patient_id", "BIRTHDATE": "birth_date", "DEATHDATE": "death_date",
    "GENDER": "gender", "RACE": "race", "ETHNICITY": "ethnicity",
    "MARITAL": "marital", "CITY": "city", "ZIP": "zip"})
providers = providers.rename(columns={
    "Id": "provider_id", "ORGANIZATION": "organization_id", "SPECIALITY": "speciality",
    "GENDER": "gender", "CITY": "city", "ZIP": "zip"})
encounters = encounters.rename(columns={
    "Id": "encounter_id", "PATIENT": "patient_id", "PROVIDER": "provider_id",
    "ENCOUNTERCLASS": "encounter_class", "START": "start_time", "STOP": "end_time",
    "CODE": "encounter_code", "DESCRIPTION": "description",
    "REASONCODE": "reason_code", "REASONDESCRIPTION": "reason_description"})
conditions = conditions.rename(columns={
    "PATIENT": "patient_id", "ENCOUNTER": "encounter_id", "CODE": "code",
    "DESCRIPTION": "description", "START": "start_date", "STOP": "stop_date"})

specs = [
    ("patients", ["patient_id", "birth_date", "death_date", "gender", "race", "ethnicity", "marital", "city", "zip"], patients),
    ("providers", ["provider_id", "organization_id", "speciality", "gender", "city", "zip"], providers),
    ("encounters", ["encounter_id", "patient_id", "provider_id", "encounter_class", "start_time", "end_time",
                    "encounter_code", "description", "reason_code", "reason_description"], encounters),
    ("conditions", ["patient_id", "encounter_id", "code", "description", "start_date", "stop_date"], conditions),
]

# One transaction: either every table loads, or nothing does.
with psycopg2.connect() as conn:
    with conn.cursor() as cur:
        for table, cols, df in specs:  # parents first, children last
            load(cur, table, cols, df[cols])