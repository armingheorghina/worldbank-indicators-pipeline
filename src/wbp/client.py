"""Thin, explicit client for the public World Bank API v2 (no key required).

Responsibilities:
* pagination (``page`` / ``pages`` in the metadata element),
* retries with exponential backoff + jitter for transient failures
  (timeouts, connection errors, HTTP 429/5xx, non-JSON bodies),
* detection of the WB "error payload" which is returned with HTTP 200
  (``[{"message": [{"id": "120", "key": "Invalid value", ...}]}]``),
* completeness validation: rows received must equal the advertised ``total``,
* returning every page *verbatim* together with request metadata so the caller
  can persist it and keep full lineage.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx
from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from wbp.config import ApiConfig

log = logging.getLogger(__name__)

USER_AGENT = "wbp-indicators-pipeline/0.1 (+local research pipeline)"


class WorldBankError(Exception):
    """Base class for client errors."""


class TransientApiError(WorldBankError):
    """Retryable failure (network, 429, 5xx, malformed body)."""


class WorldBankApiError(WorldBankError):
    """Non-retryable error reported by the API (invalid country/indicator, bad params...)."""


class IncompleteResponseError(WorldBankError):
    """Pagination finished but the number of rows does not match the advertised total."""


def canonical_json(payload: Any) -> str:
    """Stable JSON serialisation used for hashing (independent of whitespace/key order)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ApiPage:
    """One HTTP response page, kept verbatim plus lineage metadata."""

    entity_key: str  # logical dataset, e.g. "observations:SP.POP.TOTL"
    request_url: str  # full URL incl. query string
    page: int
    pages: int
    total: int
    source_last_updated: str | None
    payload: Any  # the full decoded JSON document ([metadata, rows])
    fetched_at: datetime
    http_status: int
    rows: list[dict[str, Any]] = field(repr=False)

    @property
    def payload_canonical(self) -> str:
        return canonical_json(self.payload)

    @property
    def response_id(self) -> str:
        """Content address of the page: request identity + payload.

        Identical request + identical content -> identical id, which is what
        makes raw ingestion idempotent.
        """
        return sha256(f"{self.entity_key}|{self.page}|{self.payload_canonical}")


def _log_retry(state: RetryCallState) -> None:
    exc = state.outcome.exception() if state.outcome else None
    wait = state.next_action.sleep if state.next_action else 0.0
    log.warning("attempt %d failed: %s; retrying in %.1fs", state.attempt_number, exc, wait)


class WorldBankClient:
    def __init__(self, cfg: ApiConfig, transport: httpx.BaseTransport | None = None) -> None:
        self.cfg = cfg
        self._http = httpx.Client(
            base_url=cfg.base_url.rstrip("/") + "/",
            timeout=cfg.timeout_seconds,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            transport=transport,
            follow_redirects=True,
        )

    # ------------------------------------------------------------------ lifecycle
    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> WorldBankClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------------ public API
    def countries(self, iso3_codes: list[str]) -> list[ApiPage]:
        return self.fetch_all("countries", f"country/{';'.join(iso3_codes)}", {})

    def indicator_metadata(self, code: str) -> list[ApiPage]:
        return self.fetch_all(f"indicator:{code}", f"indicator/{code}", {})

    def observations(
        self, code: str, iso3_codes: list[str], start_year: int, end_year: int
    ) -> list[ApiPage]:
        return self.fetch_all(
            f"observations:{code}",
            f"country/{';'.join(iso3_codes)}/indicator/{code}",
            {"date": f"{start_year}:{end_year}"},
        )

    # ------------------------------------------------------------------ pagination
    def fetch_all(self, entity_key: str, path: str, params: dict[str, Any]) -> list[ApiPage]:
        """Fetch every page of a resource and validate completeness."""
        pages = list(self._iter_pages(entity_key, path, params))
        total = pages[0].total
        received = sum(len(p.rows) for p in pages)
        if received != total:
            raise IncompleteResponseError(
                f"{entity_key}: received {received} rows but API advertised total={total}"
            )
        if any(p.total != total for p in pages):
            # Source changed while we were paging: the snapshot is inconsistent.
            raise IncompleteResponseError(f"{entity_key}: 'total' changed between pages")
        log.info("fetched %s: %d page(s), %d row(s)", entity_key, len(pages), received)
        return pages

    def _iter_pages(self, entity_key: str, path: str, params: dict[str, Any]) -> Iterator[ApiPage]:
        page_no, pages = 1, 1
        while page_no <= pages:
            page = self._get_page(entity_key, path, params, page_no)
            pages = page.pages
            yield page
            page_no += 1

    # ------------------------------------------------------------------ single request
    def _get_page(
        self, entity_key: str, path: str, params: dict[str, Any], page_no: int
    ) -> ApiPage:
        query = {**params, "format": "json", "per_page": self.cfg.per_page, "page": page_no}
        retrying = Retrying(
            retry=retry_if_exception_type(TransientApiError),
            stop=stop_after_attempt(self.cfg.max_retries + 1),
            wait=wait_exponential_jitter(
                multiplier=self.cfg.backoff_initial_seconds,
                jitter=self.cfg.backoff_initial_seconds,
                max=self.cfg.backoff_max_seconds,
            ),
            before_sleep=_log_retry,
            reraise=True,
        )
        for attempt in retrying:
            with attempt:
                return self._request(entity_key, path, query, page_no)
        raise AssertionError("unreachable")  # pragma: no cover

    def _request(self, entity_key: str, path: str, query: dict[str, Any], page_no: int) -> ApiPage:
        try:
            resp = self._http.get(path, params=query)
        except httpx.TransportError as exc:  # timeouts, DNS, connection resets...
            raise TransientApiError(f"{entity_key} p{page_no}: {exc!r}") from exc

        if resp.status_code == 429 or resp.status_code >= 500:
            raise TransientApiError(f"{entity_key} p{page_no}: HTTP {resp.status_code}")
        if resp.status_code >= 400:
            raise WorldBankApiError(
                f"{entity_key} p{page_no}: HTTP {resp.status_code}: {resp.text[:200]}"
            )

        try:
            payload = resp.json()
        except ValueError as exc:
            # WB occasionally serves an HTML/XML error page with 200 under load.
            raise TransientApiError(f"{entity_key} p{page_no}: body is not JSON") from exc

        meta, rows = parse_payload(payload, entity_key)
        return ApiPage(
            entity_key=entity_key,
            request_url=str(resp.request.url),
            page=int(meta["page"]),
            pages=int(meta["pages"]),
            total=int(meta["total"]),
            source_last_updated=meta.get("lastupdated"),
            payload=payload,
            fetched_at=datetime.now(UTC),
            http_status=resp.status_code,
            rows=rows,
        )


def parse_payload(payload: Any, entity_key: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Split a WB JSON document into (metadata, rows), raising on API error payloads."""
    if isinstance(payload, list) and payload and isinstance(payload[0], dict):
        if "message" in payload[0]:
            msgs = payload[0]["message"]
            detail = "; ".join(f"{m.get('id')} {m.get('key')}: {m.get('value')}" for m in msgs)
            raise WorldBankApiError(f"{entity_key}: API error: {detail}")
        meta = payload[0]
        if not {"page", "pages", "total"} <= meta.keys():
            raise TransientApiError(f"{entity_key}: metadata element missing paging keys")
        rows = payload[1] if len(payload) > 1 and payload[1] is not None else []
        if not isinstance(rows, list):
            raise TransientApiError(f"{entity_key}: unexpected rows element type")
        return meta, rows
    raise TransientApiError(f"{entity_key}: unexpected payload shape: {str(payload)[:200]}")
