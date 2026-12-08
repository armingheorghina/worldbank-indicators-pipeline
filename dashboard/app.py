"""Optional Streamlit dashboard over the marts / reporting views (read-only).

make run        # build the warehouse first
make dashboard  # then open http://localhost:8501
"""

from __future__ import annotations

from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

WAREHOUSE = Path(__file__).resolve().parents[1] / "data" / "warehouse.duckdb"
BLUE = "#257de0"
GROUP_COLORS = {  # fixed entity -> colour (validated palette slots 1-3); never re-assigned by rank
    "High income": "#257de0",
    "Upper middle income": "#f47230",
    "Lower middle income": "#00b894",
}

st.set_page_config(page_title="World Bank indicators", layout="wide")


@st.cache_data
def load(sql: str) -> pd.DataFrame:
    with duckdb.connect(str(WAREHOUSE), read_only=True) as con:
        return con.execute(sql).df()


if not WAREHOUSE.exists():
    st.error("Warehouse not found - run `make run` first.")
    st.stop()

indicators = load(
    "select indicator_code, indicator_short_name, indicator_name, unit from marts.dim_indicator order by 2"
)
labels = dict(zip(indicators.indicator_name, indicators.indicator_code, strict=True))

st.title("Country indicators 2018-2024")
runs = load(
    "select run_id, status, finished_at from raw.ingestion_runs order by started_at desc limit 1"
)
facts = load(
    "select count(*) filter (where is_reported) as reported, count(*) as expected from marts.fct_indicator_observation"
)
c1, c2, c3 = st.columns(3)
c1.metric("Observations reported", f"{facts.reported[0]} / {facts.expected[0]}")
c2.metric("Coverage", f"{100 * facts.reported[0] / facts.expected[0]:.1f}%")
c3.metric(
    "Latest ingestion run",
    runs.status[0] if len(runs) else "n/a",
    help=runs.run_id[0] if len(runs) else None,
)

# filters in one row above the charts
name = st.selectbox("Indicator", list(labels), index=0)
code = labels[name]
unit = indicators.set_index("indicator_code").unit[code] or ""

tab_trend, tab_latest, tab_groups, tab_quality = st.tabs(
    ["Trend by country", "Latest comparison", "Income groups", "Data completeness"]
)

with tab_trend:
    df = load(
        f"""select country_name, year, value, observation_status
            from marts.fct_indicator_observation f join marts.dim_country using (country_iso3)
            where indicator_code = '{code}' order by country_name, year"""
    )
    st.caption(
        f"{name} ({unit}). One panel per country, independent y-scales; gaps = missing data."
    )
    chart = (
        alt.Chart(df)
        .mark_line(color=BLUE, strokeWidth=2, point=alt.OverlayMarkDef(size=40, color=BLUE))
        .encode(
            x=alt.X("year:O", title=None),
            y=alt.Y("value:Q", title=None, scale=alt.Scale(zero=False)),
            tooltip=[
                "country_name",
                "year",
                alt.Tooltip("value:Q", format=",.2f"),
                "observation_status",
            ],
        )
        .properties(width=220, height=130)
        .facet(facet=alt.Facet("country_name:N", title=None), columns=3)
        .resolve_scale(y="independent")
    )
    st.altair_chart(chart)
    with st.expander("Table"):
        st.dataframe(df.pivot(index="country_name", columns="year", values="value"))

with tab_latest:
    df = load(
        f"""select country_name, latest_year, latest_value, latest_rank, common_year, common_year_value
            from reporting.rpt_latest_comparison where indicator_code = '{code}' order by latest_rank"""
    )
    st.caption(f"Latest reported value per country - {name} ({unit}).")
    bars = (
        alt.Chart(df)
        .mark_bar(color=BLUE, cornerRadiusEnd=4, height=16)
        .encode(
            y=alt.Y("country_name:N", sort="-x", title=None),
            x=alt.X("latest_value:Q", title=unit),
            tooltip=[
                "country_name",
                "latest_year",
                alt.Tooltip("latest_value:Q", format=",.2f"),
                "latest_rank",
            ],
        )
    )
    text = bars.mark_text(align="left", dx=4, color="#666666").encode(
        text=alt.Text("latest_value:Q", format=",.3~s")
    )
    st.altair_chart((bars + text).properties(height=320), width="stretch")
    st.dataframe(df, hide_index=True)

with tab_groups:
    df = load(
        f"""select income_group_name, year, group_value, aggregation_method, countries_contributing,
                   countries_in_group, is_complete
            from reporting.rpt_income_group_by_year where indicator_code = '{code}' order by year"""
    )
    method = df.aggregation_method.iloc[0] if len(df) else ""
    st.caption(f"{name} by World Bank income group (aggregation: {method}).")
    chart = (
        alt.Chart(df)
        .mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=60))
        .encode(
            x=alt.X("year:O", title=None),
            y=alt.Y("group_value:Q", title=unit, scale=alt.Scale(zero=False)),
            color=alt.Color(
                "income_group_name:N",
                title="Income group",
                scale=alt.Scale(domain=list(GROUP_COLORS), range=list(GROUP_COLORS.values())),
                legend=alt.Legend(orient="top"),
            ),
            tooltip=[
                "income_group_name",
                "year",
                alt.Tooltip("group_value:Q", format=",.2f"),
                "countries_contributing",
                "countries_in_group",
            ],
        )
        .properties(height=340)
    )
    st.altair_chart(chart, width="stretch")
    st.dataframe(df, hide_index=True)

with tab_quality:
    st.caption("Completeness per country x indicator (all indicators).")
    st.dataframe(
        load(
            "select * from reporting.rpt_completeness_summary order by completeness_pct, country_iso3"
        ),
        hide_index=True,
    )
    missing = load("select * from reporting.rpt_missing_data")
    st.subheader(f"Missing country-indicator-years: {len(missing)}")
    st.dataframe(missing, hide_index=True)
