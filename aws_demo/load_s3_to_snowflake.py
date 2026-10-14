import json
import os

import boto3
import pandas as pd
import snowflake.connector
from cryptography.hazmat.primitives import serialization
from snowflake.connector.pandas_tools import write_pandas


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


# 1. the file the Lambda wrote to S3
rows = [json.loads(l) for l in open("aws_demo/latest_export.jsonl") if l.strip()]
df = pd.DataFrame(rows)[["patient_id", "ts", "heart_rate", "spo2", "device_id"]]
df.columns = [c.upper() for c in df.columns]
n_file = len(df)

# 2. how many rows DynamoDB itself holds
table = boto3.resource("dynamodb").Table("patientcare_vitals")
n_ddb, kw = 0, {"Select": "COUNT"}
while True:
    r = table.scan(**kw)
    n_ddb += r["Count"]
    if "LastEvaluatedKey" not in r:
        break
    kw["ExclusiveStartKey"] = r["LastEvaluatedKey"]

# 3. load into Snowflake and count there
conn = sf_connect()
write_pandas(conn, df, "VITALS_FROM_S3", auto_create_table=True, overwrite=True, schema="RAW")
cur = conn.cursor()
cur.execute(
    "SELECT COUNT(*), COUNT(DISTINCT PATIENT_ID || '|' || TS), "
    "MIN(HEART_RATE), MAX(HEART_RATE) FROM CARE_DW.RAW.VITALS_FROM_S3"
)
n_sf, n_unique, lo, hi = cur.fetchone()

print("DynamoDB rows:", n_ddb)
print("S3 file rows:", n_file)
print("Snowflake rows:", n_sf)
print("Snowflake unique (patient, time) pairs:", n_unique)
print("heart rate range:", lo, "to", hi)
print("MATCH" if n_ddb == n_file == n_sf == n_unique else "MISMATCH, look closer")
conn.close()