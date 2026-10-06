"""Score every episode out-of-fold and save the score plus top 3 reasons.

Each episode is scored by a model trained on other patients only, so the score
is an honest estimate, not a memorised one. Reasons come from SHAP.
Synthetic data, not for clinical use. Safe to re-run.
"""
import json

import numpy as np
import pandas as pd
import psycopg2
import shap
from sklearn.model_selection import StratifiedGroupKFold

from train_readmission import FEATURES, SEED, load, new_model

MODEL_VERSION = "xgb_v1_oof"
LOW_MAX, MEDIUM_MAX = 0.33, 0.66


def band(score):
    return "low" if score < LOW_MAX else "medium" if score < MEDIUM_MAX else "high"


def top_reasons(shap_row, value_row, k=3):
    order = np.argsort(-np.abs(shap_row))[:k]
    reasons = []
    for i in order:
        val = value_row.iloc[i]
        reasons.append({
            "feature": FEATURES[i],
            "value": None if pd.isna(val) else round(float(val), 2),
            "effect": "raises risk" if shap_row[i] > 0 else "lowers risk",
            "shap": round(float(shap_row[i]), 3),
        })
    return reasons


def main():
    df = load()
    X, y, groups = df[FEATURES], df["readmitted_30d"], df["patient_id"]
    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)

    scores = np.zeros(len(df))
    reasons = [None] * len(df)
    for tr, te in cv.split(X, y, groups):
        neg, pos = (y.iloc[tr] == 0).sum(), (y.iloc[tr] == 1).sum()
        model = new_model(neg / max(pos, 1))
        model.fit(X.iloc[tr], y.iloc[tr])
        scores[te] = model.predict_proba(X.iloc[te])[:, 1]
        sv = shap.TreeExplainer(model).shap_values(X.iloc[te])
        for j, row_idx in enumerate(te):
            reasons[row_idx] = top_reasons(sv[j], X.iloc[row_idx])

    conn = psycopg2.connect()
    cur = conn.cursor()
    for i in range(len(df)):
        s = round(float(scores[i]), 4)
        cur.execute("""INSERT INTO episode_scores
                       (index_encounter_id, patient_id, risk_score, risk_band,
                        top_reasons, model_version)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON CONFLICT (index_encounter_id) DO UPDATE
                          SET risk_score = EXCLUDED.risk_score,
                              risk_band = EXCLUDED.risk_band,
                              top_reasons = EXCLUDED.top_reasons,
                              model_version = EXCLUDED.model_version,
                              scored_at = now()""",
                    (df["index_encounter_id"].iloc[i], df["patient_id"].iloc[i],
                     s, band(s), json.dumps(reasons[i]), MODEL_VERSION))
    conn.commit()
    conn.close()
    print(f"episodes scored: {len(df)}")


if __name__ == "__main__":
    main()