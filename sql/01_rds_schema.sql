-- Patients: one row per patient.
-- Sensitive-looking columns (SSN, names, addresses) and lifetime totals
-- (healthcare expenses/coverage, which include the future) are left out on purpose.
CREATE TABLE IF NOT EXISTS patients (
    patient_id  TEXT PRIMARY KEY,
    birth_date  DATE NOT NULL,
    death_date  DATE,
    gender      TEXT NOT NULL,
    race        TEXT NOT NULL,
    ethnicity   TEXT NOT NULL,
    marital     TEXT,
    city        TEXT,
    zip         TEXT,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Providers: one row per clinician. Name, address and lifetime totals left out.
CREATE TABLE IF NOT EXISTS providers (
    provider_id      TEXT PRIMARY KEY,
    organization_id  TEXT,
    speciality       TEXT NOT NULL,
    gender           TEXT NOT NULL,
    city             TEXT,
    zip              TEXT,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Encounters: one row per visit or stay.
-- Cost and payer columns are left out because no layer of the project uses them.
CREATE TABLE IF NOT EXISTS encounters (
    encounter_id        TEXT PRIMARY KEY,
    patient_id          TEXT NOT NULL REFERENCES patients (patient_id),
    provider_id         TEXT NOT NULL REFERENCES providers (provider_id),
    encounter_class     TEXT NOT NULL,
    start_time          TIMESTAMPTZ NOT NULL,
    end_time            TIMESTAMPTZ NOT NULL,
    encounter_code      TEXT,
    description         TEXT,
    reason_code         TEXT,
    reason_description  TEXT,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (end_time >= start_time)
);

CREATE INDEX IF NOT EXISTS idx_encounters_patient_start ON encounters (patient_id, start_time);
CREATE INDEX IF NOT EXISTS idx_encounters_class_start   ON encounters (encounter_class, start_time);
CREATE INDEX IF NOT EXISTS idx_encounters_updated       ON encounters (updated_at);

-- Conditions: one row per diagnosis or finding for a patient.
-- stop_date is NULL while the condition is still active (blank in the source).
-- Many rows are social findings (employment, stress), not diseases; we keep the
-- description so the category map can separate them later.
CREATE TABLE IF NOT EXISTS conditions (
    patient_id    TEXT NOT NULL REFERENCES patients (patient_id),
    encounter_id  TEXT NOT NULL REFERENCES encounters (encounter_id),
    code          TEXT NOT NULL,
    description   TEXT NOT NULL,
    start_date    DATE NOT NULL,
    stop_date     DATE,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (patient_id, code, start_date),
    CHECK (stop_date IS NULL OR stop_date >= start_date)
);

CREATE INDEX IF NOT EXISTS idx_conditions_patient ON conditions (patient_id);
CREATE INDEX IF NOT EXISTS idx_conditions_encounter ON conditions (encounter_id);