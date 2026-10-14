import secrets
import boto3

REGION = "us-east-2"
name = "patientcare-demo-" + secrets.token_hex(4)

s3 = boto3.client("s3", region_name=REGION)
s3.create_bucket(
    Bucket=name,
    CreateBucketConfiguration={"LocationConstraint": REGION},
)
s3.put_public_access_block(
    Bucket=name,
    PublicAccessBlockConfiguration={
        "BlockPublicAcls": True,
        "IgnorePublicAcls": True,
        "BlockPublicPolicy": True,
        "RestrictPublicBuckets": True,
    },
)
with open("aws_demo/bucket_name.txt", "w") as f:
    f.write(name)
print("bucket created:", name)