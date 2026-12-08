-- Grain: one row per country in scope. PK: country_iso3.
-- income_group reflects the World Bank's *current* classification (SCD type 1).
select
    cfg.country_iso3,
    c.country_iso2,
    c.country_name,
    c.region_code,
    c.region_name,
    c.income_group_code,
    c.income_group_name,
    c.lending_type_code,
    c.lending_type_name,
    c.capital_city,
    c.latitude,
    c.longitude,
    c.source_response_id,
    c.source_request_url,
    c.ingestion_run_id
from {{ source('raw', 'config_countries') }} as cfg
left join {{ ref('stg_wb__countries') }} as c
    on cfg.country_iso3 = c.country_iso3
