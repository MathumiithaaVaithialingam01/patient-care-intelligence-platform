-- One row per visit (encounter). Links to dim_patient and dim_provider.
select
    encounter_id,
    patient_id,
    provider_id,
    encounter_class,
    start_time,
    end_time,
    encounter_code,
    description,
    reason_code,
    reason_description,
    {{ dbt.datediff('start_time', 'end_time', 'second') }} / 3600.0 as duration_hours
from {{ source('raw', 'encounters') }}