---
toc: false
---

```js
import {rows, fmt, pct, BLUE, STATUS_LABEL} from "../components/util.js";
const iso3 = observable.params.iso3;
const countries = rows(await FileAttachment("../data/wb/countries.parquet").parquet());
const country = countries.find((d) => d.country_iso3 === iso3);
const obs = rows(await FileAttachment("../data/wb/observations.parquet").parquet()).filter((d) => d.country_iso3 === iso3);
const yoy = rows(await FileAttachment("../data/wb/yoy.parquet").parquet()).filter((d) => d.country_iso3 === iso3);
const latest = rows(await FileAttachment("../data/wb/latest.parquet").parquet()).filter((d) => d.country_iso3 === iso3);
```

# ${country.country_name}

<p class="muted">${country.country_iso3} · ${country.region_name} · <b>${country.income_group_name}</b> · capital ${country.capital_city} · lending type ${country.lending_type_name}</p>

```js
const byIndicator = d3.groups(obs, (d) => d.indicator_code);
const years = d3.extent(obs, (d) => d.year);
function card([code, values], width) {
  const first = values[0];
  const l = latest.find((d) => d.indicator_code === code);
  const lastYoy = yoy.filter((d) => d.indicator_code === code && d.yoy_status === "ok").sort((a, b) => b.year - a.year)[0];
  return html`<div class="card">
    <h2>${first.indicator_name}</h2>
    <div class="big">${fmt(l?.latest_value)} <span class="muted small">${first.unit ?? ""} · ${l?.latest_year ?? ""}</span></div>
    <div class="muted small">${lastYoy ? `${pct(lastYoy.pct_change)} vs ${lastYoy.year - 1}` : ""}${l?.latest_rank ? ` · rank ${l.latest_rank} of ${countries.length}` : ""}</div>
    ${Plot.plot({
      width, height: 140, marginLeft: 56,
      x: {domain: years, tickFormat: "d", ticks: 4, label: null},
      y: {grid: true, nice: true, zero: false, tickFormat: fmt, ticks: 4, label: null},
      marks: [
        Plot.lineY(values, {x: "year", y: "value", stroke: BLUE, strokeWidth: 2}),
        Plot.dot(values.filter((d) => d.is_reported), {x: "year", y: "value", r: 3.5, fill: BLUE, stroke: "var(--theme-background)", strokeWidth: 1.5,
          channels: {Value: (d) => fmt(d.value)}, tip: {format: {x: "d", y: false}}}),
        Plot.dot(values.filter((d) => !d.is_reported), {x: "year", frameAnchor: "bottom", symbol: "times", r: 4, stroke: "#c4302f", strokeWidth: 2})
      ]
    })}
  </div>`;
}
```

<div class="grid grid-cols-2">
${byIndicator.map((g) => resize((width) => card(g, width)))}
</div>

## Values and lineage

```js
display(Inputs.table(obs, {
  columns: ["indicator_short_name", "year", "value", "observation_status", "source_request_url", "source_json_path"],
  header: {indicator_short_name: "Indicator", year: "Year", value: "Value", observation_status: "Status", source_request_url: "API request", source_json_path: "JSON path"},
  format: {
    value: fmt,
    year: (d) => d,
    observation_status: (d) => STATUS_LABEL[d],
    source_request_url: (u) => (u ? html`<a href="${u}" target="_blank" rel="noopener">open ↗</a>` : "–")
  },
  sort: "year",
  reverse: true,
  rows: 14,
  select: false
}));
```

<style>
.big { font-size: 1.8rem; font-weight: 700; font-variant-numeric: tabular-nums; }
.small { font-size: 0.85rem; font-weight: 400; }
.card h2 { color: var(--theme-foreground-muted); }
</style>
