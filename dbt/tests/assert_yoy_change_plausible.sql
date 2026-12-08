{{ config(severity='warn') }}
-- Soft check: flags implausible jumps (config max_abs_yoy_pct). Warn, not fail - could be real.
select y.country_iso3, y.indicator_code, y.year, y.pct_change, i.max_abs_yoy_pct
from {{ ref('rpt_yoy_change') }} as y
inner join {{ ref('dim_indicator') }} as i using (indicator_code)
where y.yoy_status = 'ok'
  and i.max_abs_yoy_pct is not null
  and abs(y.pct_change) > i.max_abs_yoy_pct
