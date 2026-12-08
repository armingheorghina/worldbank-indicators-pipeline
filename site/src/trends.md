---
title: Trends by country
toc: false
---

<div class="page-head">
  <h1>Trends by country</h1>
  <p>One panel per country, so the nine countries never compete for colour. A gap in a line is a year with no reported value, marked with a red cross on the axis.</p>
</div>

```js
import {rows, fmt, BLUE, indicatorOptions, STATUS_LABEL} from "./components/util.js";
const obs = rows(await FileAttachment("data/wb/observations.parquet").parquet());
const indicators = rows(await FileAttachment("data/wb/indicators.parquet").parquet());
```

```js
const indicatorInput = Inputs.select(indicatorOptions(indicators), {label: "Indicator"});
const scaleInput = Inputs.radio(["Independent", "Shared", "Indexed (first year = 100)"], {label: "Y scale", value: "Independent"});
const indicator = Generators.input(indicatorInput);
const scale = Generators.input(scaleInput);
```

```js
const ind = indicators.find((d) => d.indicator_code === indicator);
const data = obs.filter((d) => d.indicator_code === indicator);
const base = new Map(
  d3.groups(data.filter((d) => d.is_reported), (d) => d.country_iso3)
    .map(([k, v]) => [k, d3.least(v, (d) => d.year).value])
);
const indexed = scale.startsWith("Indexed");
const series = data.map((d) => ({...d, y: d.value == null ? null : indexed ? (100 * d.value) / base.get(d.country_iso3) : d.value}));
const shared = scale === "Shared" ? d3.extent(series, (d) => d.y) : indexed ? d3.extent(series, (d) => d.y) : undefined;
const byCountry = d3.groups(series, (d) => d.country_name).sort(([a], [b]) => d3.ascending(a, b));
const years = d3.extent(data, (d) => d.year);
```

<div class="controls">${indicatorInput}${scaleInput}</div>

<p class="chart-caption">${ind.indicator_name}, ${indexed ? "index (first reported year = 100)" : ind.unit}</p>

```js
function panel(name, values, width) {
  const missing = values.filter((d) => !d.is_reported);
  return Plot.plot({
    width,
    height: 170,
    marginLeft: 56,
    marginTop: 18,
    x: {domain: years, tickFormat: "d", ticks: 4, label: null},
    y: {domain: shared, nice: true, grid: true, label: null, tickFormat: indexed ? undefined : fmt, ticks: 4, zero: false},
    marks: [
      Plot.frame({anchor: "bottom", stroke: "var(--theme-foreground-faintest)"}),
      Plot.lineY(values, {x: "year", y: "y", stroke: BLUE, strokeWidth: 2}),
      Plot.dot(values.filter((d) => d.is_reported), {
        x: "year", y: "y", r: 3.5, fill: BLUE, stroke: "var(--theme-background)", strokeWidth: 1.5,
        channels: {Value: (d) => fmt(d.value), Status: (d) => STATUS_LABEL[d.observation_status]},
        tip: {format: {x: "d", y: false}}
      }),
      Plot.dot(missing, {x: "year", frameAnchor: "bottom", symbol: "times", r: 4, stroke: "#c4302f", strokeWidth: 2,
        channels: {Status: (d) => STATUS_LABEL[d.observation_status]}, tip: {format: {x: "d"}}})
    ]
  });
}
```

<div class="grid grid-cols-3">
${byCountry.map(([name, values]) => html`<div class="card"><h2>${name}</h2>${resize((width) => panel(name, values, width))}</div>`)}
</div>

<details>
<summary>Table</summary>

```js
const wide = d3.rollups(data, (v) => Object.fromEntries(v.map((d) => [d.year, d.value])), (d) => d.country_name)
  .map(([country, values]) => ({Country: country, ...values}));
const yearCols = d3.range(years[0], years[1] + 1).map(String);
display(Inputs.table(wide, {columns: ["Country", ...yearCols], format: Object.fromEntries(yearCols.map((y) => [y, fmt])), select: false}));
```

</details>
