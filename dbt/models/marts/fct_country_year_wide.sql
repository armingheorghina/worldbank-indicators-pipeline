-- Convenience analyst table. Grain: one row per country x year, one column per configured indicator.
{%- set indicators = [] -%}
{%- if execute -%}
  {%- set indicators = run_query("select indicator_code, short_name from " ~ source('raw', 'config_indicators') ~ " order by short_name").rows -%}
{%- endif %}
{{ config(contract={'enforced': false}) }}
select
    f.country_iso3,
    c.country_name,
    c.income_group_name,
    f.year,
    {%- for ind in indicators %}
    max(f.value) filter (where f.indicator_code = '{{ ind[0] }}') as {{ ind[1] }},
    {%- endfor %}
    count(*) filter (where f.is_reported)   as indicators_reported,
    count(*)                                as indicators_expected
from {{ ref('fct_indicator_observation') }} as f
left join {{ ref('dim_country') }} as c using (country_iso3)
group by all
