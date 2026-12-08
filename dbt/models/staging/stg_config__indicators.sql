-- Indicator semantics declared in config/pipeline.yaml (unit, aggregation rule, DQ thresholds).
select * from {{ source('raw', 'config_indicators') }}
