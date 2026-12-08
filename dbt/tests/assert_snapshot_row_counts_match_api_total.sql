-- Re-verifies, inside the warehouse, that each current dataset snapshot contains exactly the number
-- of rows the API advertised in its paging metadata (no lost / duplicated pages).
with per_entity as (
    select
        entity_key,
        max(json_extract(payload, '$[0].total')::integer)   as advertised_total,
        sum(coalesce(json_array_length(payload, '$[1]'), 0)) as rows_received,
        count(*)                                             as pages_stored,
        max(json_extract(payload, '$[0].pages')::integer)   as pages_advertised
    from {{ ref('stg_wb__current_responses') }}
    group by entity_key
)
select * from per_entity
where advertised_total <> rows_received
   or pages_stored <> greatest(pages_advertised, 1)
