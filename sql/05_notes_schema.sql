-- One short fake discharge note per inpatient stay. Built from real rows,
-- so every statement in a note can be traced back to a table.
CREATE TABLE IF NOT EXISTS clinical_notes (
    note_id       TEXT PRIMARY KEY,
    encounter_id  TEXT NOT NULL UNIQUE REFERENCES encounters (encounter_id),
    patient_id    TEXT NOT NULL REFERENCES patients (patient_id),
    note_date     DATE NOT NULL,
    note_text     TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_notes_patient_date ON clinical_notes (patient_id, note_date);