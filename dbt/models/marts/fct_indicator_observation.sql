-- Grain: one row per country x indicator x year in the requested scope (dense).
-- PK: (country_iso3, indicator_code, year). FKs: dim_country, dim_indicator.
-- Rebuilt deterministically from the current raw snapshots -> re-runs never duplicate rows.
select
    country_iso3,
    indicator_code,
    year,
    value,
    observation_status,
    observation_status = 'reported'     as is_reported,
    source_obs_status,
    source_decimals,
    source_response_id,
    source_request_url,
    source_page,
    source_json_path,
    source_last_updated,
    ingestion_run_id,
    fetched_at
from {{ ref('int_observations_spined') }}
