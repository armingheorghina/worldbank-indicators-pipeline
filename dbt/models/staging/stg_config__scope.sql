-- Requested scope from the current configuration: dense country x indicator x year spine.
select
    c.country_iso3,
    i.indicator_code,
    y.year
from {{ source('raw', 'config_countries') }} as c
cross join {{ source('raw', 'config_indicators') }} as i
cross join {{ source('raw', 'config_years') }} as y
