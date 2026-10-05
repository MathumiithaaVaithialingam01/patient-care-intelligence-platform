import os
import sys
import pandas as pd
from pathlib import Path

folder = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ["SYNTHEA_DIR"]).expanduser()

# Column names of the four core files
for name in ["patients", "encounters", "conditions", "providers"]:
    df = pd.read_csv(folder / f"{name}.csv", nrows=2)
    print(f"\n== {name}.csv columns ==")
    print(list(df.columns))

# Readmission check
e = pd.read_csv(folder / "encounters.csv")
e.columns = [c.upper() for c in e.columns]
e["START"] = pd.to_datetime(e["START"], utc=True)
e["STOP"] = pd.to_datetime(e["STOP"], utc=True)

print("\ntotal encounters:", len(e))
print("date range:", e["START"].min(), "to", e["START"].max())
print(e["ENCOUNTERCLASS"].value_counts())

ip = e[e["ENCOUNTERCLASS"].str.lower() == "inpatient"].sort_values(["PATIENT", "START"]).copy()
ip["NEXT_START"] = ip.groupby("PATIENT")["START"].shift(-1)
gap = (ip["NEXT_START"] - ip["STOP"]).dt.days

print("\ninpatient stays:", len(ip))
print("patients with an inpatient stay:", ip["PATIENT"].nunique())
print("readmitted within 30 days:", int(((gap >= 0) & (gap <= 30)).sum()))