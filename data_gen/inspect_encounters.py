import os
import pandas as pd

folder = os.environ["SYNTHEA_DIR"]

e = pd.read_csv(f"{folder}/encounters.csv")
p = pd.read_csv(f"{folder}/patients.csv", usecols=["Id"])
pr = pd.read_csv(f"{folder}/providers.csv", usecols=["Id"])

e["START"] = pd.to_datetime(e["START"], utc=True)
e["STOP"] = pd.to_datetime(e["STOP"], utc=True)

print("rows, columns:", e.shape)
print("\nblank values per column:")
print(e.isna().sum())

print("\nsample rows:")
cols = ["Id", "START", "STOP", "PATIENT", "PROVIDER", "ENCOUNTERCLASS", "CODE", "DESCRIPTION", "REASONCODE", "REASONDESCRIPTION"]
print(e[cols].head(3).to_string())

print("\nduplicate encounter ids:", e["Id"].duplicated().sum())
print("encounters with a patient not in patients.csv:", (~e["PATIENT"].isin(p["Id"])).sum())
print("encounters with a provider not in providers.csv:", (~e["PROVIDER"].isin(pr["Id"])).sum())
print("stays that end before they start:", (e["STOP"] < e["START"]).sum())

print("\nencounters per year (last 12 years):")
print(e["START"].dt.year.value_counts().sort_index().tail(12))

ip = e[e["ENCOUNTERCLASS"].str.lower() == "inpatient"]
days = (ip["STOP"] - ip["START"]).dt.total_seconds() / 86400
print("\ninpatient length of stay, in days:")
print(days.describe())