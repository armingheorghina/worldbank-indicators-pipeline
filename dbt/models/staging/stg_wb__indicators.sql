-- Indicator metadata from the API. Grain: one row per indicator code.
with rows as (
    select resp.*, j.value as i
    from {{ ref('stg_wb__current_responses') }} as resp,
        json_each(resp.payload, '$[1]') as j
    where resp.entity_key like 'indicator:%'
)

select
    i ->> 'id'                                  as indicator_code,
    trim(i ->> 'name')                          as indicator_name,
    nullif(trim(i ->> 'unit'), '')              as source_unit,
    nullif(trim(i ->> '$.source.value'), '')    as source_database,
    nullif(trim(i ->> 'sourceNote'), '')        as description,
    nullif(trim(i ->> 'sourceOrganization'), '') as source_organization,
    source_response_id,
    source_request_url,
    ingestion_run_id,
    fetched_at
from rows
qualify row_number() over (partition by indicator_code order by fetched_at desc) = 1
