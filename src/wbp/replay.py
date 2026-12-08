"""Offline replay of recorded API responses (used by tests, CI and `wbp run --replay`).

Serves files recorded from the real API through an ``httpx.MockTransport`` so the exact same
client code path (paging, validation, error handling) runs without network access.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx

_OBS = re.compile(r"/country/[^/]+/indicator/(?P<code>[^/?]+)$")
_IND = re.compile(r"/indicator/(?P<code>[^/?]+)$")
_CTY = re.compile(r"/country/[^/]+$")


def fixture_name_for(path: str) -> str:
    if m := _OBS.search(path):
        return f"observations_{m['code']}.json"
    if m := _IND.search(path):
        return f"indicator_{m['code']}.json"
    if _CTY.search(path):
        return "countries.json"
    raise KeyError(path)


def replay_transport(fixtures_dir: Path) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        try:
            file = fixtures_dir / fixture_name_for(request.url.path)
        except KeyError:
            return httpx.Response(404, text=f"no fixture route for {request.url.path}")
        if not file.exists():
            # mimic the World Bank's 200-with-error-payload behaviour for unknown codes
            return httpx.Response(
                200,
                json=[
                    {
                        "message": [
                            {
                                "id": "120",
                                "key": "Invalid value",
                                "value": "The provided parameter value is not valid",
                            }
                        ]
                    }
                ],
            )
        return httpx.Response(200, json=json.loads(file.read_text(encoding="utf-8")))

    return httpx.MockTransport(handler)
