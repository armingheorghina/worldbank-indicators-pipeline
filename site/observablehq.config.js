// Observable Framework config - https://observablehq.com/framework/config
import {readFileSync} from "node:fs";

// Country profile pages are generated for every country in the pipeline config (single source of truth).
const pipelineYaml = readFileSync(new URL("../config/pipeline.yaml", import.meta.url), "utf8");
const countries = pipelineYaml.match(/countries:\s*\[([^\]]+)\]/)[1].split(",").map((c) => c.trim().toUpperCase());

const REPO = "https://github.com/armingheorghina/worldbank-indicators-pipeline";

export default {
  title: "World Bank indicators",
  root: "src",
  theme: ["air", "near-midnight"], // follows the visitor's light/dark preference
  pages: [
    {name: "Trends by country", path: "/trends"},
    {name: "Latest comparison (Q3)", path: "/latest"},
    {name: "Income groups (Q4)", path: "/income-groups"},
    {name: "Year-over-year (Q2)", path: "/yoy"},
    {name: "Data quality & lineage (Q1)", path: "/data-quality"},
    {
      name: "Countries",
      collapsible: true,
      open: false,
      pages: countries.map((iso3) => ({name: iso3, path: `/countries/${iso3}`}))
    }
  ],
  dynamicPaths: countries.map((iso3) => `/countries/${iso3}`),
  // data loaders run with the pipeline's own locked Python environment (duckdb etc.)
  interpreters: {".py": ["uv", "run", "--frozen", "--project", "..", "python"]},
  head: '<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>🌍</text></svg>">',
  footer: `Data © <a href="https://data.worldbank.org/">World Bank</a>, CC BY 4.0 · Built by the <a href="${REPO}">worldbank-indicators-pipeline</a> (Python · DuckDB · dbt) and <a href="https://observablehq.com/framework/">Observable Framework</a>.`,
  search: true
};
