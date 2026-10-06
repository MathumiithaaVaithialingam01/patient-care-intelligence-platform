-- What the agent drafted, one row per episode and draft version.
CREATE TABLE IF NOT EXISTS draft_plans (
    index_encounter_id  TEXT NOT NULL REFERENCES encounters (encounter_id),
    draft_version       TEXT NOT NULL,
    patient_id          TEXT NOT NULL REFERENCES patients (patient_id),
    risk_score          NUMERIC(5, 4) NOT NULL CHECK (risk_score BETWEEN 0 AND 1),
    risk_band           TEXT NOT NULL CHECK (risk_band IN ('low', 'medium', 'high')),
    plan_text           TEXT NOT NULL,
    citations           JSONB NOT NULL DEFAULT '[]',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (index_encounter_id, draft_version)
);

-- What the clinician did with each draft. This is the audit log.
CREATE TABLE IF NOT EXISTS review_decisions (
    decision_id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    index_encounter_id  TEXT NOT NULL,
    draft_version       TEXT NOT NULL,
    action              TEXT NOT NULL CHECK (action IN ('approve', 'edit', 'reject')),
    reject_reason       TEXT CHECK (reject_reason IN
                          ('unsupported_claim', 'wrong_priority', 'too_generic', 'missing_context', 'other')),
    edit_summary        TEXT,
    reviewer            TEXT NOT NULL,
    seconds_to_decide   INTEGER CHECK (seconds_to_decide >= 0),
    decided_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (index_encounter_id, draft_version),
    FOREIGN KEY (index_encounter_id, draft_version)
        REFERENCES draft_plans (index_encounter_id, draft_version),
    CHECK (action <> 'reject' OR reject_reason IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_decisions_action_version ON review_decisions (draft_version, action);
CREATE INDEX IF NOT EXISTS idx_decisions_decided ON review_decisions (decided_at);