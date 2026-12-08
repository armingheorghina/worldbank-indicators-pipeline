-- Q1: Which country-indicator-year combinations are missing or incomplete?
-- One row per spine cell that is NOT reported, with the reason and the completeness of its country-year.
with f as (
    select * from {{ ref('fct_indicator_observation') }}
),

country_year as (
    select
        country_iso3,
        year,
        count(*) filter (where is_reported)                  as indicators_reported,
        count(*)                                             as indicators_expected,
        string_agg(indicator_code, ', ' order by indicator_code)
            filter (where not is_reported)                   as indicators_missing
    from f
    group by country_iso3, year
)

select
    f.country_iso3,
    c.country_name,
    f.indicator_code,
    i.indicator_short_name,
    f.year,
    f.observation_status,
    case f.observation_status
        when 'null_in_source' then 'API returned the observation with a null value'
        when 'not_returned'   then 'API returned no observation for this country/year'
        when 'not_ingested'   then 'Indicator dataset has never been fetched successfully'
    end                                                     as missing_reason,
    cy.indicators_reported || '/' || cy.indicators_expected as country_year_completeness,
    cy.indicators_missing                                   as country_year_missing_indicators,
    f.source_request_url,
    f.ingestion_run_id
from f
inner join country_year as cy using (country_iso3, year)
left join {{ ref('dim_country') }} as c using (country_iso3)
left join {{ ref('dim_indicator') }} as i using (indicator_code)
where not f.is_reported
order by f.country_iso3, f.indicator_code, f.year
