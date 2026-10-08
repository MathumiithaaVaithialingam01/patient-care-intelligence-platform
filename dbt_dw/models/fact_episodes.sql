-- One row per hospital stay (episode): features + real outcome + risk score.
select
    t.index_encounter_id as episode_id,
    t.patient_id,
    t.admit_time,
    t.discharge_time,
    t.readmitted_30d,
    t.los_days,
    t.n_stays_in_episode,
    t.days_since_last_discharge,
    t.prior_visits_12m,
    t.prior_ed_12m,
    t.prior_inpatient_12m,
    t.n_chronic,
    t.n_clinical_active,
    t.age_at_discharge,
    s.risk_score,
    s.risk_band,
    s.top_reasons,
    s.model_version
from {{ source('raw', 'training_set') }} t
join {{ source('raw', 'episode_scores') }} s
  on s.index_encounter_id = t.index_encounter_id