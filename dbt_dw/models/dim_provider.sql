-- One row per provider (doctor or clinic).
select
    provider_id,
    organization_id,
    speciality,
    gender,
    city,
    zip
from {{ source('raw', 'providers') }}