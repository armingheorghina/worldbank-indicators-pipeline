"""`wbp` command line: ingest -> transform (dbt build incl. tests) -> export."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

import typer

from wbp.config import PipelineConfig
from wbp.export import export_reports
from wbp.ingest import run_ingestion
from wbp.replay import replay_transport
from wbp.transform import run_dbt

app = typer.Typer(add_completion=False, help="World Bank indicators pipeline.")
log = logging.getLogger("wbp")

ConfigOpt = Annotated[Path, typer.Option("--config", "-c", help="Pipeline config YAML.")]
CountriesOpt = Annotated[
    list[str] | None, typer.Option("--country", help="Extra ISO3 country (repeatable).")
]
IndicatorsOpt = Annotated[
    list[str] | None, typer.Option("--indicator", help="Extra indicator code (repeatable).")
]
ReplayOpt = Annotated[
    Path | None,
    typer.Option("--replay", help="Replay recorded API responses from this dir (no network)."),
]


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        force=True,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


def _load(
    config: Path,
    countries: list[str] | None,
    indicators: list[str] | None,
    start_year: int | None,
    end_year: int | None,
) -> PipelineConfig:
    return PipelineConfig.load(config).with_overrides(
        add_countries=countries,
        add_indicators=indicators,
        start_year=start_year,
        end_year=end_year,
    )


@app.command()
def run(
    config: ConfigOpt = Path("config/pipeline.yaml"),
    country: CountriesOpt = None,
    indicator: IndicatorsOpt = None,
    start_year: Annotated[int | None, typer.Option()] = None,
    end_year: Annotated[int | None, typer.Option()] = None,
    replay: ReplayOpt = None,
    skip_ingest: Annotated[
        bool, typer.Option(help="Rebuild models from the existing raw layer only.")
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Full pipeline: ingest from the API, build + test the models, export report CSVs."""
    _setup_logging(verbose)
    cfg = _load(config, country, indicator, start_year, end_year)
    ingest_ok = True
    if not skip_ingest:
        transport = replay_transport(replay) if replay else None
        result = run_ingestion(cfg, transport=transport, data_mode="replay" if replay else "live")
        ingest_ok = result.succeeded
    if not run_dbt(cfg.storage.warehouse_path):
        log.error("dbt build failed (model error or data-quality test failure)")
        raise typer.Exit(code=2)
    export_reports(cfg.storage.warehouse_path, cfg.storage.reports_dir)
    if not ingest_ok:
        log.error("some datasets failed to ingest; previous snapshots were used for them")
        raise typer.Exit(code=1)
    log.info("pipeline finished successfully")


@app.command()
def ingest(
    config: ConfigOpt = Path("config/pipeline.yaml"),
    country: CountriesOpt = None,
    indicator: IndicatorsOpt = None,
    start_year: Annotated[int | None, typer.Option()] = None,
    end_year: Annotated[int | None, typer.Option()] = None,
    replay: ReplayOpt = None,
) -> None:
    """Only fetch from the API into the raw layer."""
    _setup_logging(False)
    cfg = _load(config, country, indicator, start_year, end_year)
    result = run_ingestion(
        cfg,
        transport=replay_transport(replay) if replay else None,
        data_mode="replay" if replay else "live",
    )
    raise typer.Exit(code=0 if result.succeeded else 1)


@app.command()
def transform(config: ConfigOpt = Path("config/pipeline.yaml")) -> None:
    """Only run `dbt build` (models + data-quality tests)."""
    _setup_logging(False)
    cfg = PipelineConfig.load(config)
    raise typer.Exit(code=0 if run_dbt(cfg.storage.warehouse_path) else 2)


@app.command()
def export(config: ConfigOpt = Path("config/pipeline.yaml")) -> None:
    """Only export the reporting views to CSV."""
    _setup_logging(False)
    cfg = PipelineConfig.load(config)
    export_reports(cfg.storage.warehouse_path, cfg.storage.reports_dir)


if __name__ == "__main__":
    app()
