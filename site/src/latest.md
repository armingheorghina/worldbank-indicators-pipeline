---
title: Latest comparison
toc: false
---

# Latest comparison · Q3

How do the selected countries compare for the latest available year of each indicator? Countries can report up to different years, so this page shows two views: each country's **own latest value**, and the **latest year that all countries report**, for a like-for-like ranking.

```js
import {rows, fmt, BLUE, indicatorOptions} from "./components/util.js";
const latest = rows(await FileAttachment("data/wb/latest.parquet").parquet());
const indicators = rows(await FileAttachment("data/wb/indicators.parquet").parquet());
```

```js
const indicator = view(Inputs.select(indicatorOptions(indicators), {label: "Indicator"}));
const view_ = view(Inputs.radio(["Each country's latest year", "Latest common year"], {label: "Compare at", value: "Each country's latest year"}));
```

```js
const ind = indicators.find((d) => d.indicator_code === indicator);
const common = view_ === "Latest common year";
const data = latest
  .filter((d) => d.indicator_code === indicator)
  .map((d) => ({...d, v: common ? d.common_year_value : d.latest_value, yr: common ? d.common_year : d.latest_year}));
const lagging = data.filter((d) => !d.is_on_indicator_latest_year && d.latest_year != null);
const commonYear = data[0]?.common_year;
```

<p class="muted">${ind.indicator_name} · ${ind.unit}${common ? html` · year <b>${commonYear ?? "n/a"}</b>` : ""}</p>

```js
display(resize((width) => Plot.plot({
  width,
  height: 40 + data.length * 34,
  marginLeft: 120,
  marginRight: 90,
  x: {grid: true, label: null, tickFormat: fmt},
  y: {label: null},
  marks: [
    Plot.barX(data, {
      y: "country_name", x: "v", fill: BLUE, sort: {y: "-x"}, insetTop: 6, insetBottom: 6, rx: 4,
      channels: {Year: "yr", Rank: (d) => (common ? d.common_year_rank : d.latest_rank)},
      tip: {format: {x: fmt, y: true, Year: "d"}}
    }),
    Plot.text(data, {
      y: "country_name", x: "v", text: (d) => `${fmt(d.v)}${!common && !d.is_on_indicator_latest_year ? ` (${d.yr})` : ""}`,
      textAnchor: "start", dx: 6, fill: "currentColor"
    }),
    Plot.ruleX([0])
  ]
})));
```

```js
display(lagging.length && !common
  ? html`<div class="note">Reported up to an earlier year than the others: ${lagging.map((d) => `${d.country_name} (${d.latest_year})`).join(", ")}. Switch to <b>Latest common year</b> for a like-for-like comparison.</div>`
  : html`<div class="tip">All countries report this indicator up to the same year.</div>`);
```

```js
display(Inputs.table(data, {
  columns: ["latest_rank", "country_name", "income_group_name", "latest_year", "latest_value", "latest_pct_of_leader", "common_year", "common_year_value", "common_year_rank"],
  header: {latest_rank: "Rank", country_name: "Country", income_group_name: "Income group", latest_year: "Latest year", latest_value: "Latest value", latest_pct_of_leader: "% of leader", common_year: "Common year", common_year_value: "Value at common year", common_year_rank: "Rank at common year"},
  format: {latest_value: fmt, common_year_value: fmt, latest_pct_of_leader: (d) => (d == null ? "–" : `${d.toFixed(1)}%`), latest_year: (d) => d, common_year: (d) => d},
  sort: "latest_rank",
  select: false
}));
```
