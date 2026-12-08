-- Grain: one row per indicator in scope. PK: indicator_code.
-- Combines API metadata (name, description, source) with config semantics (unit, aggregation rule).
select
    cfg.indicator_code,
    cfg.short_name                                  as indicator_short_name,
    coalesce(api.indicator_name, cfg.indicator_code) as indicator_name,
    coalesce(cfg.unit, api.source_unit)             as unit,
    cfg.aggregation                                 as aggregation_method,
    cfg.weight_code                                 as aggregation_weight_code,
    cfg.numerator_code                              as derived_numerator_code,
    cfg.denominator_code                            as derived_denominator_code,
    cfg.valid_min,
    cfg.valid_max,
    cfg.max_abs_yoy_pct,
    api.source_database,
    api.source_organization,
    api.description,
    api.source_response_id,
    api.source_request_url,
    api.ingestion_run_id
from {{ ref('stg_config__indicators') }} as cfg
left join {{ ref('stg_wb__indicators') }} as api
    on cfg.indicator_code = api.indicator_code
