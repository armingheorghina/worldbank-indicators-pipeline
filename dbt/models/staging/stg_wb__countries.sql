-- Country metadata. Grain: one row per country (ISO3).
with rows as (
    select resp.*, j.value as c
    from {{ ref('stg_wb__current_responses') }} as resp,
        json_each(resp.payload, '$[1]') as j
    where resp.entity_key = 'countries'
)

select
    upper(c ->> 'id')                                   as country_iso3,
    upper(c ->> 'iso2Code')                             as country_iso2,
    trim(c ->> 'name')                                  as country_name,
    nullif(trim(c ->> '$.region.id'), '')               as region_code,
    nullif(trim(c ->> '$.region.value'), '')            as region_name,
    nullif(trim(c ->> '$.incomeLevel.id'), '')          as income_group_code,
    nullif(trim(c ->> '$.incomeLevel.value'), '')       as income_group_name,
    nullif(trim(c ->> '$.lendingType.id'), '')          as lending_type_code,
    nullif(trim(c ->> '$.lendingType.value'), '')       as lending_type_name,
    nullif(trim(c ->> 'capitalCity'), '')               as capital_city,
    try_cast(nullif(c ->> 'latitude', '') as double)    as latitude,
    try_cast(nullif(c ->> 'longitude', '') as double)   as longitude,
    source_response_id,
    source_request_url,
    ingestion_run_id,
    fetched_at
from rows
qualify row_number() over (partition by country_iso3 order by fetched_at desc) = 1
