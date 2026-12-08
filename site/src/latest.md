---
title: Latest comparison
toc: false
---

<div class="page-head">
  <h1><span class="q">Q3</span>Latest comparison</h1>
  <p>How do the countries compare at the latest available year of each indicator? Countries can report up to different years, so you can rank each country at its own latest year, or all countries at the latest year they all report.</p>
</div>

```js
import {rows, fmt, BLUE, indicatorOptions} from "./components/util.js";
const latest = rows(await FileAttachment("data/wb/latest.parquet").parquet());
const indicators = rows(await FileAttachment("data/wb/indicators.parquet").parquet());
```

```js
const indicatorInput = Inputs.select(indicatorOptions(indicators), {label: "Indicator"});
const viewInput = Inputs.radio(["Each country's latest year", "Latest common year"], {label: "Compare at", value: "Each country's latest year"});
const indicator = Generators.input(indicatorInput);
const view_ = Generators.input(viewInput);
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

<div class="controls">${indicatorInput}${viewInput}</div>

<p class="chart-caption">${ind.indicator_name}, ${ind.unit}${common ? `, year ${commonYear ?? "n/a"}` : ""}</p>

```js
display(resize((width) => Plot.plot({
  width,
  height: 40 + data.length * 34,
  marginLeft: 120,
  marginRight: 90,
  x: {grid: true, label: null, tickFormat: fmt, ticks: 6},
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
  ? html`<div class="warning" label="Different reporting years">Reported up to an earlier year than the others: ${lagging.map((d) => `${d.country_name} (${d.latest_year})`).join(", ")}. Switch to <b>Latest common year</b> for a like-for-like comparison.</div>`
  : html`<div class="tip" label="Same reporting year">All countries report this indicator up to the same year, so both views match.</div>`);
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
