"""Copy the raw tables from local Postgres into Snowflake (CARE_DW.RAW).

Safe to re-run: each table is replaced, not added to.
Settings come from environment variables (see env.sh). No secrets in this file.
"""
import decimal
import json
import os
import sys

import pandas as pd
import psycopg2
import snowflake.connector
from cryptography.hazmat.primitives import serialization
from snowflake.connector.pandas_tools import write_pandas
from pipeline_utils import retry

TABLES = [
    "patients",
    "providers",
    "encounters",
    "episode_scores",
    "training_set",
    "raw_vitals",
]

@retry(tries=3, wait=2.0, step="connect to postgres")
def pg_connect():
    return psycopg2.connect(
        host=os.environ["PGHOST"],
        port=os.environ["PGPORT"],
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
    )

@retry(tries=3, wait=2.0, step="connect to snowflake")
def sf_connect():
    with open(os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"], "rb") as f:
        key = serialization.load_pem_private_key(f.read(), password=None)
    der = key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        private_key=der,
        role="ACCOUNTADMIN",
        warehouse="CARE_WH",
        database="CARE_DW",
        schema="RAW",
    )


def read_table(pg, name):
    cur = pg.cursor()
    cur.execute(f"SELECT * FROM public.{name}")
    cols = [c[0] for c in cur.description]
    df = pd.DataFrame(cur.fetchall(), columns=cols)
    cur.close()
    return df


def clean(df):
    """Make every column something Snowflake can store."""
    for col in df.columns:
        if df[col].dtype != object:
            continue
        sample = df[col].dropna()
        if sample.empty:
            continue
        first = sample.iloc[0]
        if isinstance(first, (dict, list)):
            df[col] = df[col].map(lambda v: None if v is None else json.dumps(v))
        elif isinstance(first, decimal.Decimal):
            df[col] = df[col].astype(float)
    df.columns = [c.upper() for c in df.columns]
    return df


@retry(tries=3, wait=2.0, step="load table")
def load_table(pg, sf, name):
    """Copy one table. Safe to retry, because each load replaces the table."""
    df = clean(read_table(pg, name))
    ok, _, _, _ = write_pandas(
        sf,
        df,
        table_name=name.upper(),
        database="CARE_DW",
        schema="RAW",
        auto_create_table=True,
        overwrite=True,
        quote_identifiers=False,
        use_logical_type=True,
    )
    cur = sf.cursor()
    cur.execute(f"SELECT COUNT(*) FROM CARE_DW.RAW.{name.upper()}")
    in_sf = cur.fetchone()[0]
    cur.close()
    if not ok or in_sf != len(df):
        raise RuntimeError(
            f"row count mismatch for {name}: postgres {len(df)}, snowflake {in_sf}"
        )
    return len(df), in_sf


def main():
    pg = pg_connect()
    sf = sf_connect()
    failed = []
    for name in TABLES:
        try:
            n_pg, n_sf = load_table(pg, sf, name)
            print(f"{name}: postgres {n_pg} rows, snowflake {n_sf} rows, OK")
        except Exception as e:  # keep going so one bad table does not hide the rest
            print(
                f"{name}: FAILED after retries ({type(e).__name__}: {e})"
                " - see logs/failures.log"
            )
            failed.append(name)
    pg.close()
    sf.close()
    if failed:
        print("Problems with:", ", ".join(failed))
        sys.exit(1)
    print("All tables loaded.")


if __name__ == "__main__":
    main()