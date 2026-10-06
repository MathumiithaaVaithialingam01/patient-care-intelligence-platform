"""Readmission model: baseline vs XGBoost, patient-grouped cross-validation.

Why grouped: a few patients have dozens of episodes. If the same patient is in
both train and test, the score looks better than it is. Each fold holds out
whole patients. Synthetic data, not for clinical use.
"""
import numpy as np
import pandas as pd
import psycopg2
from sklearn.metrics import (average_precision_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import StratifiedGroupKFold
from xgboost import XGBClassifier

SEED = 42
FEATURES = ["los_days", "n_stays_in_episode", "days_since_last_discharge",
            "prior_visits_12m", "prior_ed_12m", "prior_inpatient_12m",
            "n_chronic", "n_clinical_active", "age_at_discharge", "is_male"]

SQL = """SELECT patient_id, index_encounter_id, readmitted_30d, los_days,
                n_stays_in_episode, days_since_last_discharge,
                prior_visits_12m, prior_ed_12m, prior_inpatient_12m,
                n_chronic, n_clinical_active, age_at_discharge, gender
         FROM training_set ORDER BY index_encounter_id"""


def load():
    conn = psycopg2.connect()
    cur = conn.cursor()
    cur.execute(SQL)
    cols = [d[0] for d in cur.description]
    df = pd.DataFrame(cur.fetchall(), columns=cols)
    conn.close()
    df["is_male"] = (df["gender"] == "M").astype(int)
    for c in FEATURES + ["readmitted_30d"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def metrics(y, prob, pred):
    out = {"precision": precision_score(y, pred, zero_division=0),
           "recall": recall_score(y, pred, zero_division=0)}
    if y.nunique() == 2 and prob is not None:
        out["auc"] = roc_auc_score(y, prob)
        out["avg_prec"] = average_precision_score(y, prob)
    else:
        out["auc"] = out["avg_prec"] = float("nan")
    return out


def line(name, m):
    return (f"{name:<22} precision {m['precision']:.2f}  recall {m['recall']:.2f}"
            f"  AUC {m['auc']:.2f}  avg-precision {m['avg_prec']:.2f}")


def new_model(pos_weight):
    return XGBClassifier(n_estimators=200, max_depth=3, learning_rate=0.05,
                         subsample=0.8, colsample_bytree=0.8,
                         scale_pos_weight=pos_weight, eval_metric="logloss",
                         random_state=SEED, n_jobs=2)


def main():
    df = load()
    X, y, groups = df[FEATURES], df["readmitted_30d"], df["patient_id"]
    print(f"episodes {len(df)}, readmitted {int(y.sum())} ({100*y.mean():.1f}%), "
          f"patients {groups.nunique()}\n")

    # Baseline: no model, one rule. Readmission if 2+ inpatient stays in the past 12 months.
    baseline_pred = (df["prior_inpatient_12m"] >= 2).astype(int)
    baseline_prob = df["prior_inpatient_12m"].clip(upper=5) / 5.0

    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    oof = np.zeros(len(df))

    print("PER FOLD (each fold holds out whole patients)")
    for k, (tr, te) in enumerate(cv.split(X, y, groups), 1):
        neg, pos = (y.iloc[tr] == 0).sum(), (y.iloc[tr] == 1).sum()
        model = new_model(neg / max(pos, 1))
        model.fit(X.iloc[tr], y.iloc[tr])
        oof[te] = model.predict_proba(X.iloc[te])[:, 1]
        yt = y.iloc[te]
        print(f"fold {k}: test episodes {len(te)}, readmitted {int(yt.sum())}")
        print("  " + line("baseline", metrics(yt, baseline_prob.iloc[te], baseline_pred.iloc[te])))
        print("  " + line("xgboost", metrics(yt, oof[te], (oof[te] >= 0.5).astype(int))))

    print("\nALL FOLDS POOLED")
    print(line("baseline", metrics(y, baseline_prob, baseline_pred)))
    print(line("xgboost", metrics(y, oof, (oof >= 0.5).astype(int))))

    top10 = df.groupby("patient_id")["readmitted_30d"].sum().nlargest(10).index
    keep = ~groups.isin(top10)
    print(f"\nWITHOUT THE TOP 10 PATIENTS ({int(keep.sum())} episodes, "
          f"{int(y[keep].sum())} readmitted)")
    print(line("baseline", metrics(y[keep], baseline_prob[keep], baseline_pred[keep])))
    print(line("xgboost", metrics(y[keep], oof[keep], (oof[keep] >= 0.5).astype(int))))

    # Which features matter most (fit once on everything, for explanation only)
    final = new_model((y == 0).sum() / (y == 1).sum())
    final.fit(X, y)
    gain = final.get_booster().get_score(importance_type="gain")
    print("\nFEATURE IMPORTANCE (gain, higher = used more)")
    for name, val in sorted(gain.items(), key=lambda kv: -kv[1]):
        print(f"  {name:<28} {val:8.1f}")


if __name__ == "__main__":
    main()