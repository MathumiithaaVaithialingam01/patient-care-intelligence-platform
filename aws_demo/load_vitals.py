import json
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

TABLE = "patientcare_vitals"
LIMIT = 2000
SRC = "data/vitals/vitals.jsonl"

table = boto3.resource("dynamodb").Table(TABLE)

first_patient = None
n = 0
with table.batch_writer() as batch, open(SRC) as f:
    for line in f:
        if n >= LIMIT:
            break
        row = json.loads(line, parse_float=Decimal)
        first_patient = first_patient or row["patient_id"]
        batch.put_item(Item=row)
        n += 1

print("written:", n)
resp = table.query(KeyConditionExpression=Key("patient_id").eq(first_patient))
print("read back for first patient:", resp["Count"], "readings")
print("sample:", resp["Items"][0])