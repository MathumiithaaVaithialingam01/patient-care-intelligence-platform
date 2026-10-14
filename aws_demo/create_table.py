import boto3
from botocore.exceptions import ClientError

TABLE = "patientcare_vitals"
ddb = boto3.client("dynamodb")

try:
    ddb.create_table(
        TableName=TABLE,
        KeySchema=[
            {"AttributeName": "patient_id", "KeyType": "HASH"},
            {"AttributeName": "ts", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "patient_id", "AttributeType": "S"},
            {"AttributeName": "ts", "AttributeType": "S"},
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    print("creating table...")
    ddb.get_waiter("table_exists").wait(TableName=TABLE)
except ClientError as e:
    if e.response["Error"]["Code"] == "ResourceInUseException":
        print("table already exists")
    else:
        raise

info = ddb.describe_table(TableName=TABLE)["Table"]
print("status:", info["TableStatus"])
print("billing:", info["BillingModeSummary"]["BillingMode"])
print("keys:", [k["AttributeName"] for k in info["KeySchema"]])