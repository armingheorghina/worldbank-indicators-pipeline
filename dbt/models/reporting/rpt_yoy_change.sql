-- Q2: Year-over-year change per country x indicator x year.
-- Compared with the immediately preceding *calendar* year (no silent gap-bridging).
-- pct change is NULL (with a reason) when the prior value is missing or zero.
with f as (
    select * from {{ ref('fct_indicator_observation') }}
),

scope_start as (
    select min(year) as first_year from f
)

select
    cur.country_iso3,
    c.country_name,
    cur.indicator_code,
    i.indicator_short_name,
    i.unit,
    cur.year,
    cur.value                                               as value,
    prev.value                                              as prior_year_value,
    case when cur.is_reported and prev.is_reported
        then cur.value - prev.value end                     as abs_change,
    case when cur.is_reported and prev.is_reported and prev.value <> 0
        then round(100.0 * (cur.value - prev.value) / abs(prev.value), 4) end
                                                            as pct_change,
    case
        when cur.year = (select first_year from scope_start) then 'first_year_in_scope'
        when not cur.is_reported then 'current_missing'
        when prev.is_reported is distinct from true then 'prior_missing'
        when prev.value = 0 then 'prior_zero'
        else 'ok'
    end                                                     as yoy_status
from f as cur
left join f as prev
    on cur.country_iso3 = prev.country_iso3
    and cur.indicator_code = prev.indicator_code
    and prev.year = cur.year - 1
left join {{ ref('dim_country') }} as c on cur.country_iso3 = c.country_iso3
left join {{ ref('dim_indicator') }} as i on cur.indicator_code = i.indicator_code
order by cur.indicator_code, cur.country_iso3, cur.year
