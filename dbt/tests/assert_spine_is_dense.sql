-- The fact must contain exactly one row for every requested country x indicator x year.
with expected as (
    select
        (select count(*) from {{ source('raw', 'config_countries') }})
      * (select count(*) from {{ source('raw', 'config_indicators') }})
      * (select count(*) from {{ source('raw', 'config_years') }}) as n
),
actual as (select count(*) as n from {{ ref('fct_indicator_observation') }})
select expected.n as expected_rows, actual.n as actual_rows
from expected, actual
where expected.n <> actual.n
