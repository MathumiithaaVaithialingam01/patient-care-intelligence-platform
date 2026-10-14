import boto3

bucket = open("aws_demo/bucket_name.txt").read().strip()
s3 = boto3.client("s3")

objs = s3.list_objects_v2(Bucket=bucket, Prefix="exports/").get("Contents", [])
print("files in bucket:", len(objs))
for o in objs:
    print(" ", o["Key"], o["Size"], "bytes")

latest = sorted(objs, key=lambda o: o["LastModified"])[-1]["Key"]
body = s3.get_object(Bucket=bucket, Key=latest)["Body"].read().decode()
lines = [l for l in body.split("\n") if l]
print("latest file:", latest)
print("rows in file:", len(lines))
print("first row:", lines[0])

with open("aws_demo/latest_export.jsonl", "w") as f:
    f.write(body)
print("saved to aws_demo/latest_export.jsonl")