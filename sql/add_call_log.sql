-- Added on 17 Oct 2026 for the call log and corrected-text saving.
-- Run once on the project database:
--   psql -p 5433 -d patientcare_test -f sql/add_call_log.sql
-- Needs the tables encounters, draft_plans and review_decisions to exist.

-- Every language-model call for a care-plan draft: prompt, answer, check result.
CREATE TABLE IF NOT EXISTS llm_calls (
    call_id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    index_encounter_id text NOT NULL REFERENCES encounters(encounter_id),
    draft_version      text NOT NULL,
    attempt            integer NOT NULL,
    model              text NOT NULL,
    system_prompt      text NOT NULL,
    user_prompt        text NOT NULL,
    raw_response       text NOT NULL,
    final_text         text NOT NULL,
    guard_flags        jsonb NOT NULL DEFAULT '[]'::jsonb,
    passed             boolean NOT NULL,
    created_at         timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_llm_calls_episode
    ON llm_calls (index_encounter_id, draft_version);

-- The corrected text a person saves when they edit a draft (empty for reject).
ALTER TABLE review_decisions
    ADD COLUMN IF NOT EXISTS final_plan_text text;
