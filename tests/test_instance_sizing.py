from __future__ import annotations

from typing import Any, Dict

import pytest

import pantech

from .conftest import Recorder, json_response, problem


def money(amount_minor: int) -> Dict[str, Any]:
    return {"amount_minor": amount_minor, "currency": "NGN"}


TOO_BIG: Dict[str, Any] = {
    "instance_id": "vm_1",
    "plan": {"id": "plan_4", "name": "Business"},
    "monthly_price": money(3400000),
    "month_to_date": money(412345),
    "usage": {
        "window_days": 7,
        "cpu_avg_percent": 4.2,
        "cpu_p95_percent": 11.8,
        "memory_avg_percent": 18.5,
        "memory_p95_percent": 22.4,
        "disk_used_percent": 31,
    },
    "verdict": "too_big",
    "reason": "It uses at most 12% of its CPU and 22% of its memory.",
    "suggestion": {
        "plan": {"id": "plan_2", "name": "Starter"},
        "monthly_price": money(1700000),
        "monthly_difference": money(-1700000),
        "how": "new_instance",
    },
    "source": "measured_in_vm",
    "as_of": "2026-12-04T10:00:00Z",
    "partner_recommendation": False,
}

ACTIVITY: Dict[str, Any] = {
    "as_of": "2026-12-04T10:00:00Z",
    "cpu_percent": 93.4,
    "memory_percent": 71,
    "disk_percent": None,
    "network_in_bps": 1048576,
    "network_out_bps": 2048,
    "programs": [{"name": "postgres", "cpu_percent": 81.2, "memory_mb": 912}],
    "source": "measured_in_vm",
}


def test_get_sizing(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, TOO_BIG))
    sizing = make_client(rec).instances.get_sizing("vm_1")
    req = rec.requests[0]
    assert (req.method, req.url.path) == ("GET", "/public/v1/instances/vm_1/sizing")
    assert sizing["verdict"] == "too_big"
    assert sizing["monthly_price"]["amount_minor"] == 3400000
    assert sizing["suggestion"]["monthly_difference"]["amount_minor"] == -1700000
    assert sizing["suggestion"]["how"] == "new_instance"


def test_get_sizing_not_enough_data(make_client) -> None:  # type: ignore[no-untyped-def]
    body = {**TOO_BIG, "verdict": "not_enough_data", "suggestion": None, "monthly_price": None}
    sizing = make_client(Recorder(json_response(200, body))).instances.get_sizing("vm_1")
    assert sizing["verdict"] == "not_enough_data"
    assert sizing["suggestion"] is None
    assert sizing["monthly_price"] is None


def test_get_sizing_partner_recommendation(make_client) -> None:  # type: ignore[no-untyped-def]
    sizing = make_client(Recorder(json_response(200, TOO_BIG))).instances.get_sizing("vm_1")
    assert sizing["partner_recommendation"] is False
    body = {**TOO_BIG, "partner_recommendation": True}
    sizing = make_client(Recorder(json_response(200, body))).instances.get_sizing("vm_1")
    assert sizing["partner_recommendation"] is True


def test_get_sizing_idle(make_client) -> None:  # type: ignore[no-untyped-def]
    body = {**TOO_BIG, "verdict": "idle", "reason": "It has done almost nothing for a week.", "suggestion": None}
    sizing = make_client(Recorder(json_response(200, body))).instances.get_sizing("vm_1")
    assert sizing["verdict"] == "idle"
    assert sizing["suggestion"] is None


def test_get_activity(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, ACTIVITY))
    activity = make_client(rec).instances.get_activity("vm_1")
    req = rec.requests[0]
    assert (req.method, req.url.path) == ("GET", "/public/v1/instances/vm_1/activity")
    assert activity["cpu_percent"] == 93.4
    assert activity["disk_percent"] is None
    assert activity["programs"][0]["name"] == "postgres"


def test_get_activity_nothing_measured(make_client) -> None:  # type: ignore[no-untyped-def]
    unknown = ["cpu_percent", "memory_percent", "disk_percent", "network_in_bps", "network_out_bps"]
    body = {**ACTIVITY, **dict.fromkeys(unknown), "programs": []}
    activity = make_client(Recorder(json_response(200, body))).instances.get_activity("vm_1")
    assert [activity[name] for name in unknown] == [None] * 5
    assert activity["programs"] == []


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (401, "UNAUTHENTICATED", pantech.AuthenticationError),
        (403, "FORBIDDEN", pantech.PermissionDeniedError),
        (404, "RESOURCE_NOT_FOUND", pantech.NotFoundError),
    ],
)
@pytest.mark.parametrize("method", ["get_sizing", "get_activity"])
def test_errors(make_client, method: str, status: int, code: str, error: type) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(error) as caught:
        getattr(make_client(Recorder(problem(status, code))).instances, method)("vm_1")
    assert caught.value.code == code
