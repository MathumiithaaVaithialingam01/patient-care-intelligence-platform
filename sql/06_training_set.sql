-- Training set: one row per inpatient episode.
-- Label: readmitted_30d. Features: only facts known at discharge (point-in-time).
-- Episodes ending in the last 30 days of the data are left out: we cannot see
-- their outcome (censoring). Rebuilt from scratch every run.
DROP TABLE IF EXISTS training_set;

CREATE TABLE training_set AS
WITH stays AS (
    SELECT encounter_id, patient_id, start_time, end_time
    FROM encounters
    WHERE encounter_class = 'inpatient'
),
flagged AS (
    -- a stay starts a new episode unless it begins less than 1 day after the last one ended
    SELECT *,
           CASE WHEN LAG(end_time) OVER w IS NULL
                  OR start_time - LAG(end_time) OVER w >= interval '1 day'
                THEN 1 ELSE 0 END AS new_episode
    FROM stays
    WINDOW w AS (PARTITION BY patient_id ORDER BY start_time)
),
numbered AS (
    SELECT *,
           SUM(new_episode) OVER (PARTITION BY patient_id ORDER BY start_time
                                  ROWS UNBOUNDED PRECEDING) AS episode_no
    FROM flagged
),
episodes AS (
    SELECT patient_id, episode_no,
           min(start_time) AS admit_time,
           max(end_time)   AS discharge_time,
           count(*)        AS n_stays_in_episode,
           (array_agg(encounter_id ORDER BY end_time DESC))[1] AS index_encounter_id
    FROM numbered
    GROUP BY patient_id, episode_no
),
linked AS (
    SELECT *,
           LEAD(admit_time)      OVER w AS next_admit_time,
           LAG(discharge_time)   OVER w AS prev_discharge_time
    FROM episodes
    WINDOW w AS (PARTITION BY patient_id ORDER BY admit_time)
),
data_end AS (
    SELECT max(end_time) AS ts FROM encounters
)
SELECT
    ep.index_encounter_id,
    ep.patient_id,
    ep.admit_time,
    ep.discharge_time,
    (ep.next_admit_time IS NOT NULL
       AND ep.next_admit_time <= ep.discharge_time + interval '30 days')::int AS readmitted_30d,

    -- features known at discharge
    round((extract(epoch FROM ep.discharge_time - ep.admit_time) / 86400)::numeric, 1) AS los_days,
    ep.n_stays_in_episode,
    CASE WHEN ep.prev_discharge_time IS NULL THEN NULL
         ELSE ep.admit_time::date - ep.prev_discharge_time::date END AS days_since_last_discharge,
    h.prior_visits_12m,
    h.prior_ed_12m,
    h.prior_inpatient_12m,
    c.n_chronic,
    c.n_clinical_active,
    extract(year FROM age(ep.discharge_time::date, pt.birth_date))::int AS age_at_discharge,
    pt.gender
FROM linked ep
CROSS JOIN data_end d
JOIN patients pt ON pt.patient_id = ep.patient_id
LEFT JOIN LATERAL (
    SELECT count(*) AS prior_visits_12m,
           count(*) FILTER (WHERE p.encounter_class = 'emergency') AS prior_ed_12m,
           count(*) FILTER (WHERE p.encounter_class = 'inpatient') AS prior_inpatient_12m
    FROM encounters p
    WHERE p.patient_id = ep.patient_id
      AND p.start_time < ep.admit_time
      AND p.start_time >= ep.admit_time - interval '12 months'
) h ON true
LEFT JOIN LATERAL (
    SELECT count(DISTINCT cd.code) FILTER (WHERE o.is_chronic = 'Y')  AS n_chronic,
           count(DISTINCT cd.code) FILTER (WHERE o.is_clinical = 'Y') AS n_clinical_active
    FROM conditions cd
    JOIN condition_ontology o ON o.code = cd.code
    WHERE cd.patient_id = ep.patient_id
      AND cd.start_date <= ep.discharge_time::date
      AND (cd.stop_date IS NULL OR cd.stop_date >= ep.discharge_time::date)
) c ON true
WHERE ep.discharge_time <= d.ts - interval '30 days'
  AND (pt.death_date IS NULL OR pt.death_date > ep.discharge_time::date);

ALTER TABLE training_set ADD PRIMARY KEY (index_encounter_id);