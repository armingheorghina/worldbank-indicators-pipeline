-- Companion to Q1: completeness per country x indicator over the requested year range.
select
    f.country_iso3,
    c.country_name,
    f.indicator_code,
    i.indicator_short_name,
    count(*)                                                    as years_expected,
    count(*) filter (where f.is_reported)                       as years_reported,
    round(100.0 * count(*) filter (where f.is_reported) / count(*), 1) as completeness_pct,
    min(f.year) filter (where f.is_reported)                    as first_reported_year,
    max(f.year) filter (where f.is_reported)                    as latest_reported_year,
    string_agg(cast(f.year as varchar), ', ' order by f.year)
        filter (where not f.is_reported)                        as missing_years
from {{ ref('fct_indicator_observation') }} as f
left join {{ ref('dim_country') }} as c using (country_iso3)
left join {{ ref('dim_indicator') }} as i using (indicator_code)
group by all
order by f.country_iso3, f.indicator_code
