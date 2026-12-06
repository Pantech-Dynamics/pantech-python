from __future__ import annotations

from typing import Any, Dict

import pytest

import pantech

from .conftest import Recorder, json_response, problem

MAP: Dict[str, Any] = {
    "nodes": [
        {
            "id": "vm_1",
            "kind": "instance",
            "name": "api",
            "status": "running",
            "zone": "lagos-1",
            "monthly_cost": {"amount_minor": 1250000, "currency": "NGN"},
        },
        {
            "id": "vm_2",
            "kind": "instance",
            "name": "worker",
            "status": "running",
            "zone": "lagos-1",
            "monthly_cost": None,
        },
        {
            "id": "vol_1",
            "kind": "volume",
            "name": "data",
            "status": "attached",
            "zone": "lagos-1",
            "monthly_cost": None,
        },
        {"id": "bkt_1", "kind": "bucket", "name": "assets", "status": "active", "zone": None, "monthly_cost": None},
    ],
    "edges": [
        {
            "from": "vol_1",
            "to": "vm_1",
            "kind": "attached_to",
            "how_known": "configured",
            "bytes_from_to": None,
            "bytes_to_from": None,
        },
        {
            "from": "vm_1",
            "to": "vm_2",
            "kind": "traffic",
            "how_known": "measured",
            "bytes_from_to": 52428800,
            "bytes_to_from": 1048576,
        },
    ],
    "partial": ["function"],
}


def test_get_resource_map(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, MAP))
    m = make_client(rec).resource_map.get()
    req = rec.requests[0]
    assert (req.method, req.url.path) == ("GET", "/public/v1/resource-map")
    assert "idempotency-key" not in req.headers
    assert [n["kind"] for n in m["nodes"]] == ["instance", "instance", "volume", "bucket"]
    assert m["nodes"][0]["monthly_cost"] == {"amount_minor": 1250000, "currency": "NGN"}
    assert m["nodes"][3]["zone"] is None
    traffic = next(e for e in m["edges"] if e["kind"] == "traffic")
    assert (traffic["how_known"], traffic["bytes_from_to"], traffic["bytes_to_from"]) == ("measured", 52428800, 1048576)
    assert m["edges"][0]["bytes_from_to"] is None
    assert m["partial"] == ["function"]


async def test_get_resource_map_async(make_async_client) -> None:  # type: ignore[no-untyped-def]
    m = await make_async_client(Recorder(json_response(200, MAP))).resource_map.get()
    assert len(m["edges"]) == 2


def test_resource_map_access_denied(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.PermissionDeniedError) as caught:
        make_client(Recorder(problem(403, "ACCESS_DENIED", "Not allowed."))).resource_map.get()
    assert caught.value.code == "ACCESS_DENIED"
