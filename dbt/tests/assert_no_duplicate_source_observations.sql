-- The API must not return the same country x indicator x year twice within one snapshot
-- (staging deduplicates defensively; this test makes such a source anomaly visible).
select
    upper(j.value ->> 'countryiso3code') as country_iso3,
    j.value ->> '$.indicator.id'         as indicator_code,
    j.value ->> 'date'                   as year,
    count(*)                             as n
from {{ ref('stg_wb__current_responses') }} as r,
    json_each(r.payload, '$[1]') as j
where r.entity_key like 'observations:%'
group by all
having count(*) > 1
