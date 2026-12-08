-- Cross-indicator consistency: for every indicator declared as derived (config `derived_from`),
-- value must equal numerator / denominator within `consistency_tolerance` (relative).
-- e.g. GDP per capita ~= GDP / population.
with f as (select * from {{ ref('fct_indicator_observation') }}),
i as (select * from {{ ref('dim_indicator') }} where derived_numerator_code is not null)

select
    d.country_iso3,
    d.year,
    i.indicator_code,
    d.value                         as reported_value,
    n.value / d2.value              as implied_value,
    abs(d.value - n.value / d2.value) / abs(d.value) as relative_diff
from i
inner join f as d  on d.indicator_code = i.indicator_code
inner join f as n  on n.indicator_code = i.derived_numerator_code
                  and n.country_iso3 = d.country_iso3 and n.year = d.year
inner join f as d2 on d2.indicator_code = i.derived_denominator_code
                  and d2.country_iso3 = d.country_iso3 and d2.year = d.year
where d.is_reported and n.is_reported and d2.is_reported
  and d2.value <> 0 and d.value <> 0
  and abs(d.value - n.value / d2.value) / abs(d.value) > {{ var('consistency_tolerance') }}
