-- Inpatient episodes and 30-day readmissions (checked on the 10-year window).
-- Stays that start less than 1 day after the previous one ends are transfers or
-- continuations, so they are merged into one episode.
-- Result on the loaded data: 725 episodes, 182 readmitted within 30 days (25.1%).
WITH s AS (
  SELECT patient_id, start_time, end_time,
         CASE WHEN start_time - LAG(end_time) OVER w < interval '1 day' THEN 0 ELSE 1 END AS new_ep
  FROM encounters
  WHERE encounter_class = 'inpatient'
  WINDOW w AS (PARTITION BY patient_id ORDER BY start_time)
), e AS (
  SELECT *, sum(new_ep) OVER (PARTITION BY patient_id ORDER BY start_time) AS ep FROM s
), episodes AS (
  SELECT patient_id, ep, min(start_time) AS start_time, max(end_time) AS end_time
  FROM e GROUP BY patient_id, ep
), nxt AS (
  SELECT *, LEAD(start_time) OVER (PARTITION BY patient_id ORDER BY start_time) AS next_start FROM episodes
)
SELECT count(*) AS episodes,
       count(*) FILTER (WHERE next_start - end_time <= interval '30 days') AS readmitted_30d
FROM nxt;
