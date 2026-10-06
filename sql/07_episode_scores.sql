-- One risk score per inpatient episode, with the top reasons (SHAP).
-- Scores are out-of-fold: each episode is scored by a model that never saw that patient.
CREATE TABLE IF NOT EXISTS episode_scores (
    index_encounter_id  TEXT PRIMARY KEY REFERENCES encounters (encounter_id),
    patient_id          TEXT NOT NULL REFERENCES patients (patient_id),
    risk_score          NUMERIC(5, 4) NOT NULL CHECK (risk_score BETWEEN 0 AND 1),
    risk_band           TEXT NOT NULL CHECK (risk_band IN ('low', 'medium', 'high')),
    top_reasons         JSONB NOT NULL DEFAULT '[]',
    model_version       TEXT NOT NULL,
    scored_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);