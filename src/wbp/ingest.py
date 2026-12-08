"""Ingestion orchestration: config -> API -> raw layer."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx

from wbp.client import ApiPage, WorldBankClient, WorldBankError
from wbp.config import PipelineConfig
from wbp.raw_store import RawStore

log = logging.getLogger(__name__)


def new_run_id() -> str:
    """Sortable, unique run id: UTC timestamp + random suffix."""
    return f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"


@dataclass
class IngestResult:
    run_id: str
    entities_ok: list[str] = field(default_factory=list)
    entities_failed: dict[str, str] = field(default_factory=dict)
    new_responses: int = 0

    @property
    def succeeded(self) -> bool:
        return not self.entities_failed


def run_ingestion(
    cfg: PipelineConfig, transport: httpx.BaseTransport | None = None
) -> IngestResult:
    """Fetch every configured dataset and persist it to the raw layer.

    Each dataset (countries, indicator metadata, indicator observations) is
    fetched and committed independently: one failing indicator does not discard
    the others, and the previously ingested snapshot of the failed dataset stays
    the current one (so downstream models never see a half-written dataset).
    """
    result = IngestResult(run_id=new_run_id())
    scope = cfg.scope
    store = RawStore(cfg.storage.warehouse_path, cfg.storage.raw_dir)
    store.start_run(result.run_id, cfg.model_dump(mode="json"))
    log.info("ingestion run %s started", result.run_id)

    try:
        with WorldBankClient(cfg.api, transport=transport) as client:
            jobs: list[tuple[str, Callable[[], list[ApiPage]]]] = [
                ("countries", lambda: client.countries(scope.countries)),
            ]
            for code in scope.indicator_codes:
                jobs.append(
                    (f"indicator:{code}", lambda c=code: client.indicator_metadata(c))
                )
                jobs.append(
                    (
                        f"observations:{code}",
                        lambda c=code: client.observations(
                            c, scope.countries, scope.start_year, scope.end_year
                        ),
                    )
                )

            for entity_key, fetch in jobs:
                try:
                    pages = fetch()
                    result.new_responses += store.save_entity_snapshot(result.run_id, pages)
                    result.entities_ok.append(entity_key)
                except WorldBankError as exc:
                    log.error("dataset %s failed: %s", entity_key, exc)
                    result.entities_failed[entity_key] = str(exc)

        store.replace_requested_scope(
            [
                (country, ind.code, ind.short_name, year)
                for country in scope.countries
                for ind in scope.indicators
                for year in scope.years
            ]
        )
    except Exception as exc:
        store.finish_run(
            result.run_id,
            status="failed",
            entities_ok=len(result.entities_ok),
            entities_failed=len(result.entities_failed) or 1,
            new_responses=result.new_responses,
            error=repr(exc),
        )
        store.close()
        raise

    store.finish_run(
        result.run_id,
        status="succeeded" if result.succeeded else "failed",
        entities_ok=len(result.entities_ok),
        entities_failed=len(result.entities_failed),
        new_responses=result.new_responses,
        error="; ".join(f"{k}: {v}" for k, v in result.entities_failed.items()) or None,
    )
    store.close()
    log.info(
        "ingestion run %s: %d ok, %d failed, %d new raw payload(s)",
        result.run_id,
        len(result.entities_ok),
        len(result.entities_failed),
        result.new_responses,
    )
    return result
