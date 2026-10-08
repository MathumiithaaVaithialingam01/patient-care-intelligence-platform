-- One row per patient. Descriptive columns only: no scores, no visit counts.
-- Race and ethnicity are here for the fairness check later. They are not model features.
select
    patient_id,
    birth_date,
    death_date,
    (death_date is not null) as is_deceased,
    gender,
    race,
    ethnicity,
    marital,
    city,
    zip
from {{ source('raw', 'patients') }}