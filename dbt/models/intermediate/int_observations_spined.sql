-- Dense spine (every requested country x indicator x year) left-joined to what the API returned.
-- Missing data is kept as an explicit, classified row - never dropped and never coerced to 0.
with spine as (
    select * from {{ ref('stg_config__scope') }}
),

obs as (
    select * from {{ ref('stg_wb__observations') }}
),

ingested_datasets as (
    -- one row per indicator that has a current observations snapshot (any number of pages)
    select
        split_part(entity_key, ':', 2)      as indicator_code,
        any_value(ingestion_run_id)         as ingestion_run_id,   -- one run per snapshot
        max(source_last_updated)            as source_last_updated,
        arg_min(source_request_url, source_page) as first_page_request_url
    from {{ ref('stg_wb__current_responses') }}
    where entity_key like 'observations:%'
    group by 1
)

select
    spine.country_iso3,
    spine.indicator_code,
    spine.year,
    obs.value,
    case
        when ds.indicator_code is null then 'not_ingested'      -- dataset never fetched successfully
        when obs.country_iso3 is null then 'not_returned'       -- API returned no row for this key
        when obs.value is null then 'null_in_source'            -- API returned the row with value null
        else 'reported'
    end                                                     as observation_status,
    obs.source_unit,
    obs.source_obs_status,
    obs.source_decimals,
    obs.source_response_id,
    -- for gaps: the request that was made but did not return the row
    coalesce(obs.source_request_url, ds.first_page_request_url) as source_request_url,
    obs.source_page,
    obs.source_json_path,
    coalesce(obs.source_last_updated, try_cast(ds.source_last_updated as date))
                                                            as source_last_updated,
    coalesce(obs.ingestion_run_id, ds.ingestion_run_id)     as ingestion_run_id,
    obs.fetched_at
from spine
left join obs
    on spine.country_iso3 = obs.country_iso3
    and spine.indicator_code = obs.indicator_code
    and spine.year = obs.year
left join ingested_datasets as ds
    on spine.indicator_code = ds.indicator_code
