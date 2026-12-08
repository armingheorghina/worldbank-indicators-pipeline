{{ config(severity='warn') }}
-- Operational signal: if the latest run failed, marts are served from older snapshots for the
-- failed datasets. Warn so it is visible in the build output / alerting.
select run_id, status, error
from {{ source('raw', 'ingestion_runs') }}
qualify row_number() over (order by started_at desc) = 1
  and status <> 'succeeded'
