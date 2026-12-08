-- The *current* snapshot of every dataset: all pages of the latest complete fetch per entity_key.
-- A dataset whose latest fetch failed keeps serving its previous complete snapshot.
with latest as (
    select
        entity_key,
        arg_max(run_id, fetched_at) as run_id
    from {{ source('raw', 'entity_snapshots') }}
    group by entity_key
)

select
    s.entity_key,
    s.run_id                as ingestion_run_id,
    s.page                  as source_page,
    s.fetched_at,
    s.request_url           as source_request_url,
    r.response_id           as source_response_id,
    r.source_last_updated,
    r.payload
from {{ source('raw', 'entity_snapshots') }} as s
inner join latest as l
    on s.entity_key = l.entity_key and s.run_id = l.run_id
inner join {{ source('raw', 'api_responses') }} as r
    on s.response_id = r.response_id
