-- Q4: How do the indicators compare across income groups, by year?
-- Aggregation per indicator comes from config (dim_indicator.aggregation_method):
--   sum            -> sum of country values                       (population, GDP)
--   mean           -> simple average
--   weighted_mean  -> sum(value * weight) / sum(weight)            (life expectancy, weight = population)
--   ratio          -> sum(numerator) / sum(denominator)            (GDP per capita = sum GDP / sum population)
-- Only countries with all required inputs contribute; coverage columns make partial groups visible.
with f as (
    select f.*, c.income_group_code, c.income_group_name
    from {{ ref('fct_indicator_observation') }} as f
    inner join {{ ref('dim_country') }} as c using (country_iso3)
),

inputs as (
    select
        f.income_group_code,
        f.income_group_name,
        f.year,
        f.country_iso3,
        i.indicator_code,
        i.aggregation_method,
        f.value,
        w.value  as weight_value,
        n.value  as numerator_value,
        d.value  as denominator_value,
        case i.aggregation_method
            when 'weighted_mean' then f.value is not null and w.value is not null
            when 'ratio'         then n.value is not null and d.value is not null
            else f.value is not null
        end      as contributes
    from f
    inner join {{ ref('dim_indicator') }} as i using (indicator_code)
    left join f as w
        on w.country_iso3 = f.country_iso3 and w.year = f.year
        and w.indicator_code = i.aggregation_weight_code
    left join f as n
        on n.country_iso3 = f.country_iso3 and n.year = f.year
        and n.indicator_code = i.derived_numerator_code
    left join f as d
        on d.country_iso3 = f.country_iso3 and d.year = f.year
        and d.indicator_code = i.derived_denominator_code
),

agg as (
    select
        income_group_code,
        income_group_name,
        indicator_code,
        aggregation_method,
        year,
        count(distinct country_iso3)                                as countries_in_group,
        count(distinct country_iso3) filter (where contributes)     as countries_contributing,
        sum(value) filter (where contributes)                       as sum_value,
        avg(value) filter (where contributes)                       as mean_value,
        sum(value * weight_value) filter (where contributes)
            / nullif(sum(weight_value) filter (where contributes), 0) as weighted_mean_value,
        sum(numerator_value) filter (where contributes)
            / nullif(sum(denominator_value) filter (where contributes), 0) as ratio_value,
        min(value) filter (where value is not null)                 as min_country_value,
        max(value) filter (where value is not null)                 as max_country_value,
        string_agg(country_iso3, ', ' order by country_iso3)        as countries
    from inputs
    group by all
)

select
    a.income_group_code,
    a.income_group_name,
    a.indicator_code,
    i.indicator_short_name,
    i.unit,
    a.year,
    a.aggregation_method,
    case a.aggregation_method
        when 'sum'           then a.sum_value
        when 'mean'          then a.mean_value
        when 'weighted_mean' then a.weighted_mean_value
        when 'ratio'         then a.ratio_value
    end                                                   as group_value,
    a.min_country_value,
    a.max_country_value,
    a.countries_in_group,
    a.countries_contributing,
    a.countries_contributing = a.countries_in_group       as is_complete,
    a.countries
from agg as a
left join {{ ref('dim_indicator') }} as i using (indicator_code)
order by a.indicator_code, a.year, a.income_group_code
