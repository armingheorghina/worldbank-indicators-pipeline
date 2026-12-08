-- Q3: How do the selected countries compare for the latest available year of each indicator?
-- Two views side by side:
--   * latest_*  : each country's own most recent reported value (may differ in year)
--   * common_*  : value at the latest year that ALL countries report (apples-to-apples)
with f as (
    select * from {{ ref('fct_indicator_observation') }}
),

latest_per_country as (
    select
        indicator_code,
        country_iso3,
        max(year) filter (where is_reported)                    as latest_year,
        arg_max(value, year) filter (where is_reported)         as latest_value
    from f
    group by indicator_code, country_iso3
),

common_year as (
    -- latest year in which every in-scope country has a reported value
    select indicator_code, max(year) as common_year
    from (
        select indicator_code, year
        from f
        group by indicator_code, year
        having bool_and(is_reported)
    )
    group by indicator_code
),

joined as (
    select
        l.*,
        cy.common_year,
        fc.value                                                as common_year_value,
        max(l.latest_year) over (partition by l.indicator_code) as indicator_latest_year
    from latest_per_country as l
    left join common_year as cy using (indicator_code)
    left join f as fc
        on fc.indicator_code = l.indicator_code
        and fc.country_iso3 = l.country_iso3
        and fc.year = cy.common_year
)

select
    j.indicator_code,
    i.indicator_short_name,
    i.unit,
    j.country_iso3,
    c.country_name,
    c.income_group_name,
    j.latest_year,
    j.latest_value,
    j.latest_year = j.indicator_latest_year                     as is_on_indicator_latest_year,
    rank() over (partition by j.indicator_code order by j.latest_value desc nulls last)
                                                                as latest_rank,
    round(100.0 * j.latest_value
        / nullif(max(j.latest_value) over (partition by j.indicator_code), 0), 2)
                                                                as latest_pct_of_leader,
    j.common_year,
    j.common_year_value,
    rank() over (partition by j.indicator_code order by j.common_year_value desc nulls last)
                                                                as common_year_rank
from joined as j
left join {{ ref('dim_country') }} as c using (country_iso3)
left join {{ ref('dim_indicator') }} as i using (indicator_code)
order by j.indicator_code, latest_rank
