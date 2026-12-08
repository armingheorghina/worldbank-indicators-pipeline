-- Plausibility: reported values must lie inside the [valid_min, valid_max] range from config.
select f.country_iso3, f.indicator_code, f.year, f.value, i.valid_min, i.valid_max
from {{ ref('fct_indicator_observation') }} as f
inner join {{ ref('dim_indicator') }} as i using (indicator_code)
where f.is_reported
  and ((i.valid_min is not null and f.value < i.valid_min)
    or (i.valid_max is not null and f.value > i.valid_max))
