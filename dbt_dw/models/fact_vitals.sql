-- One row per vitals reading. The data is random by design (it only tests the pipeline).
-- is_abnormal is a simple rule flag, not a clinical judgement.
select
    patient_id,
    ts,
    heart_rate,
    spo2,
    device_id,
    (heart_rate > 100 or heart_rate < 50 or spo2 < 92) as is_abnormal
from {{ source('raw', 'raw_vitals') }}