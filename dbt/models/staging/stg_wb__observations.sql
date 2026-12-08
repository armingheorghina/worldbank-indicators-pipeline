-- One row per observation returned by the API, typed and renamed. Grain: country x indicator x year.
with rows as (
    select
        resp.*,
        cast(j.key as integer)  as source_row_index,
        j.value                 as obs
    from {{ ref('stg_wb__current_responses') }} as resp,
        json_each(resp.payload, '$[1]') as j
    where resp.entity_key like 'observations:%'
)

select
    upper(obs ->> 'countryiso3code')                as country_iso3,
    obs ->> '$.indicator.id'                        as indicator_code,
    cast(obs ->> 'date' as integer)                 as year,
    cast(obs ->> 'value' as double)                 as value,          -- JSON null stays NULL
    nullif(trim(obs ->> 'unit'), '')                as source_unit,
    nullif(trim(obs ->> 'obs_status'), '')          as source_obs_status,
    cast(obs ->> 'decimal' as integer)              as source_decimals,
    source_response_id,
    source_request_url,
    source_page,
    source_row_index,
    '$[1][' || source_row_index || ']'              as source_json_path,
    try_cast(source_last_updated as date)           as source_last_updated,
    ingestion_run_id,
    fetched_at
from rows
-- Defensive dedup on the business key (the API should never return duplicates; a test asserts it).
qualify row_number() over (
    partition by country_iso3, indicator_code, year
    order by fetched_at desc, source_response_id
) = 1
