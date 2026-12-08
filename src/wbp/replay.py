"""Offline replay of recorded API responses (used by tests, CI and `wbp run --replay`).

Serves files recorded from the real API through an ``httpx.MockTransport`` so the exact same
client code path (paging, validation, error handling) runs without network access.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import httpx

_OBS = re.compile(r"/country/[^/]+/indicator/(?P<code>[^/?]+)$")
_IND = re.compile(r"/indicator/(?P<code>[^/?]+)$")
_CTY = re.compile(r"/country/[^/]+$")

INVALID_VALUE_PAYLOAD = [
    {
        "message": [
            {
                "id": "120",
                "key": "Invalid value",
                "value": "The provided parameter value is not valid",
            }
        ]
    }
]


def fixture_name_for(path: str) -> str:
    if m := _OBS.search(path):
        return f"observations_{m['code']}.json"
    if m := _IND.search(path):
        return f"indicator_{m['code']}.json"
    if _CTY.search(path):
        return "countries.json"
    raise KeyError(path)


def paginate(payload: list, per_page: int, page: int) -> list:
    """Re-slice a recorded single-page WB document exactly like the API would page it."""
    meta, rows = payload[0], payload[1] or []
    total = len(rows)
    pages = max(1, math.ceil(total / per_page)) if total else 0
    chunk = rows[(page - 1) * per_page : page * per_page]
    new_meta = {**meta, "page": page, "pages": pages, "per_page": per_page, "total": total}
    return [new_meta, chunk or None]


def replay_transport(fixtures_dir: Path) -> httpx.MockTransport:
    """Serve recorded responses from ``fixtures_dir``, honouring ``per_page`` / ``page``."""

    def handler(request: httpx.Request) -> httpx.Response:
        try:
            file = fixtures_dir / fixture_name_for(request.url.path)
        except KeyError:
            return httpx.Response(404, text=f"no fixture route for {request.url.path}")
        if not file.exists():
            # mimic the World Bank's 200-with-error-payload behaviour for unknown codes
            return httpx.Response(200, json=INVALID_VALUE_PAYLOAD)
        payload = json.loads(file.read_text(encoding="utf-8"))
        per_page = int(request.url.params.get("per_page", 50))
        page = int(request.url.params.get("page", 1))
        return httpx.Response(200, json=paginate(payload, per_page, page))

    return httpx.MockTransport(handler)
