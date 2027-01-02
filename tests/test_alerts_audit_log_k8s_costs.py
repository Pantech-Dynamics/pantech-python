"""Monitoring and alerts, the audit log (both Pantech Pro) and Kubernetes cost insights."""

from __future__ import annotations

import json
from typing import Any, AsyncIterator, Iterator, List

import httpx
import pytest

import pantech
from pantech._operations import NO_REPLAY

from .conftest import Recorder, json_response, problem

RULE = {
    "id": "alr_1",
    "type": "vm_burst",
    "title": "Many servers created",
    "enabled": True,
    "parameters": {"count": 5, "window_minutes": 10},
    "channels": {"email": True, "inbox": True, "webhook": False, "email_recipients": []},
    "cooldown_minutes": 60,
    "firing": False,
    "last_fired_at": None,
    "last_evaluated_at": None,
    "created_by_user_id": "usr_1",
    "version": 1,
    "created_at": "2027-01-02T10:00:00Z",
    "updated_at": "2027-01-02T10:00:00Z",
}

ALERT = {
    "id": "alt_1",
    "rule_id": "alr_1",
    "type": "vm_burst",
    "severity": "warning",
    "test": True,
    "title": "Test alert",
    "summary": "This is a test.",
    "suggested_action": "Nothing to do.",
    "summary_source": "template",
    "facts": [],
    "links": [],
    "channels": RULE["channels"],
    "occurred_at": "2027-01-02T10:00:00Z",
    "delivered_at": None,
    "delivery_outcome": "pending",
    "acknowledged_at": None,
    "acknowledged_by_user_id": None,
}

ENTRY = {
    "id": "ev_1",
    "kind": "action",
    "action": "instances.stop",
    "outcome": "allowed",
    "result": "succeeded",
    "summary": "Stopped web-1",
    "actor": {
        "kind": "api_key",
        "user_id": "usr_1",
        "name": None,
        "email": None,
        "api_key_id": "key_1",
        "api_key_name": "ci",
    },
    "ip": None,
    "location": None,
    "account_security": None,
    "detail": None,
    "occurred_at": "2027-01-02T10:00:00Z",
}

SECURITY_ENTRY = {
    **ENTRY,
    "id": "ev_3",
    "kind": "account_security",
    "action": "account_security.mfa_removed",
    "summary": "Removed an authenticator app",
    "actor": {**ENTRY["actor"], "kind": "member", "api_key_id": None, "api_key_name": None},
    "account_security": {
        "factor_type": "totp",
        "mfa_enabled": False,
        "sessions_revoked": True,
        "browser": "Firefox",
        "os": None,
    },
    "detail": {"value": "legacy"},
}

RENEWAL = {
    "grace_until": "2027-01-09T00:00:00Z",
    "amount_needed_minor": 1_250_000,
    "total_minor": 2_150_000,
    "credit_balance_minor": 900_000,
    "currency": "NGN",
}

CSV = "occurred_at,summary\r\n2027-01-02T10:00:00Z,'=SUM(A1)\r\n"

COSTS = {
    "cluster_id": "k8s_1",
    "currency": None,
    "from": "2026-12-01",
    "to": "2027-01-01",
    "group_by": "workload",
    "status": {"state": "collecting"},
    "priced": False,
    "total_minor": None,
    "allocated_minor": None,
    "idle_minor": None,
    "shared_minor": None,
    "items": [],
    "daily": [],
    "forecast": None,
    "coverage": {"observed_node_hours": 48.0},
}

INSIGHTS = {"cluster_id": "k8s_1", "enabled": False, "status": {"state": "off"}}


def body(request: httpx.Request) -> Any:
    return json.loads(request.content) if request.content else None


def route(request: httpx.Request) -> tuple:  # type: ignore[type-arg]
    return request.method, request.url.path


def csv_response(text: str, cursor: Any = "") -> httpx.Response:
    headers = {"Content-Type": "text/csv; charset=utf-8"}
    if cursor is not None:
        headers["Pantech-Next-Cursor"] = cursor
    return httpx.Response(200, content=text.encode(), headers=headers)


# -- alert rules ---------------------------------------------------------------


def test_list_alert_rules(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(
            200,
            {
                "data": [RULE],
                "next_cursor": None,
                "database_alert_rules": {"path": "/public/v1/databases/{database_id}/alerts"},
            },
        )
    )
    rules = make_client(rec).alerts.rules.list()
    assert route(rec.requests[0]) == ("GET", "/public/v1/alert-rules")
    assert not rec.requests[0].url.params
    assert rules["data"][0]["parameters"] == {"count": 5, "window_minutes": 10}
    assert rules["data"][0]["last_fired_at"] is None
    assert rules["next_cursor"] is None


def test_create_alert_rule(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(201, RULE))
    rule = make_client(rec).alerts.rules.create(
        type="vm_burst",
        parameters={"count": 5},
        channels={"email": True, "inbox": False, "webhook": True, "email_recipients": ["usr_2"]},
        cooldown_minutes=30,
    )
    req = rec.requests[0]
    assert route(req) == ("POST", "/public/v1/alert-rules")
    assert body(req) == {
        "type": "vm_burst",
        "parameters": {"count": 5},
        "channels": {"email": True, "inbox": False, "webhook": True, "email_recipients": ["usr_2"]},
        "cooldown_minutes": 30,
    }
    assert req.headers["Idempotency-Key"]
    assert rule["id"] == "alr_1"


def test_create_alert_rule_sends_only_what_is_given(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(201, RULE))
    make_client(rec).alerts.rules.create(type="team_change")
    assert body(rec.requests[0]) == {"type": "team_change"}


def test_create_alert_rule_is_retried_with_the_same_key(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(503, "SERVICE_UNAVAILABLE"), json_response(201, RULE))
    make_client(rec).alerts.rules.create(type="vm_burst")
    assert len(rec.requests) == 2
    assert rec.requests[0].headers["Idempotency-Key"] == rec.requests[1].headers["Idempotency-Key"]


def test_create_alert_rule_exists(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.ConflictError) as exc:
        make_client(Recorder(problem(409, "ALERT_RULE_EXISTS"))).alerts.rules.create(type="vm_burst")
    assert exc.value.code == "ALERT_RULE_EXISTS"
    assert exc.value.code in pantech.ALERT_ERROR_CODES


def test_create_alert_rule_field_errors(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        problem(
            422,
            "VALIDATION_FAILED",
            "One or more fields are invalid.",
            errors=[
                {"field": "parameters.count", "code": "OUT_OF_RANGE", "message": "2 to 1000."},
                {"field": "channels", "code": "NO_CHANNEL", "message": "Turn on a channel."},
            ],
        )
    )
    with pytest.raises(pantech.ValidationError) as exc:
        make_client(rec).alerts.rules.create(type="vm_burst", parameters={"count": 1})
    assert [e["code"] for e in exc.value.errors] == ["OUT_OF_RANGE", "NO_CHANNEL"]
    assert {e["code"] for e in exc.value.errors} <= pantech.ALERT_ERROR_CODES


def test_update_alert_rule_sends_the_whole_channels(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {**RULE, "enabled": False}))
    rule = make_client(rec).alerts.rules.update(
        "alr_1",
        enabled=False,
        parameters={"window_minutes": 20},
        channels={"email": False, "inbox": True, "webhook": False, "email_recipients": []},
    )
    req = rec.requests[0]
    assert route(req) == ("PATCH", "/public/v1/alert-rules/alr_1")
    assert body(req) == {
        "enabled": False,
        "parameters": {"window_minutes": 20},
        "channels": {"email": False, "inbox": True, "webhook": False, "email_recipients": []},
    }
    assert req.headers["Idempotency-Key"]
    assert rule["enabled"] is False


def test_update_alert_rule_documents_channels_replacement() -> None:
    doc = pantech.Pantech(api_key="PAN_x").alerts.rules.update.__doc__ or ""
    assert "replaces the rule's channels as a whole" in " ".join(doc.split())


def test_alert_rule_ids_are_escaped(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(httpx.Response(204))
    client = make_client(rec)
    client.alerts.rules.delete("alr_1/../x")
    assert rec.requests[0].url.raw_path == b"/public/v1/alert-rules/alr_1%2F..%2Fx"
    with pytest.raises(ValueError):
        client.alerts.rules.delete("..")
    with pytest.raises(ValueError):
        client.alerts.acknowledge("")


def test_get_alert_rule(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, RULE))
    rule = make_client(rec).alerts.rules.get("alr_1")
    assert route(rec.requests[0]) == ("GET", "/public/v1/alert-rules/alr_1")
    assert "idempotency-key" not in rec.requests[0].headers
    assert rule["channels"] == RULE["channels"]
    with pytest.raises(pantech.NotFoundError) as exc:
        make_client(Recorder(problem(404, "ALERT_RULE_NOT_FOUND"))).alerts.rules.get("alr_9")
    assert exc.value.code == "ALERT_RULE_NOT_FOUND"


def test_list_alert_rules_carries_alert_types(make_client) -> None:  # type: ignore[no-untyped-def]
    spec = {
        "type": "vm_burst",
        "title": "Many servers created",
        "description": "Servers created in a short time.",
        "cadence": "minute",
        "severity": "warning",
        "parameters": [{"name": "count", "description": "Servers.", "default": 5, "min": 2, "max": 1000}],
    }
    rec = Recorder(
        json_response(200, {"data": [], "next_cursor": None, "alert_types": [spec], "database_alert_rules": {}})
    )
    rules = make_client(rec).alerts.rules.list()
    assert rules["alert_types"][0]["parameters"][0]["default"] == 5


@pytest.mark.parametrize(
    "call",
    [
        lambda c: c.alerts.rules.update("alr_1", enabled=False),
        lambda c: c.alerts.rules.delete("alr_1"),
        lambda c: c.alerts.rules.test("alr_1"),
        lambda c: c.alerts.acknowledge("alt_1"),
    ],
)
def test_alert_writes_that_do_not_replay_are_sent_once(make_client, sleeps, call) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(503, "SERVICE_UNAVAILABLE"), json_response(200, RULE))
    with pytest.raises(pantech.InternalServerError):
        call(make_client(rec))
    assert len(rec.requests) == 1
    rec = Recorder(httpx.ConnectError("reset"), json_response(200, RULE))
    with pytest.raises(pantech.APIConnectionError):
        call(make_client(rec))
    assert len(rec.requests) == 1
    # A plain 429 is refused before anything happens, so it is still retried, with the same key.
    rec = Recorder(problem(429, "RATE_LIMITED", headers={"Retry-After": "1"}), json_response(200, RULE))
    call(make_client(rec))
    assert len(rec.requests) == 2
    assert rec.requests[0].headers["Idempotency-Key"] == rec.requests[1].headers["Idempotency-Key"]
    assert sleeps == [1.0]


def test_alert_no_replay_set() -> None:
    assert {"updateAlertRule", "deleteAlertRule", "testAlertRule", "acknowledgeAlert"} <= NO_REPLAY
    assert "createAlertRule" not in NO_REPLAY


def test_delete_alert_rule(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(httpx.Response(204))
    assert make_client(rec).alerts.rules.delete("alr_1") is None
    assert route(rec.requests[0]) == ("DELETE", "/public/v1/alert-rules/alr_1")
    assert rec.requests[0].headers["Idempotency-Key"]


def test_alert_rule_not_found(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.NotFoundError) as exc:
        make_client(Recorder(problem(404, "ALERT_RULE_NOT_FOUND"))).alerts.rules.update("alr_9", enabled=True)
    assert exc.value.code == "ALERT_RULE_NOT_FOUND"


# -- testing a rule -----------------------------------------------------------


def test_test_alert_rule(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(202, ALERT))
    alert = make_client(rec).alerts.rules.test("alr_1")
    assert route(rec.requests[0]) == ("POST", "/public/v1/alert-rules/alr_1/test")
    assert rec.requests[0].content == b""
    assert rec.requests[0].headers["Idempotency-Key"]
    assert alert["test"] is True
    assert alert["acknowledged_at"] is None


def test_test_alert_rule_is_not_replayed() -> None:
    assert "testAlertRule" in NO_REPLAY


@pytest.mark.parametrize("answer", [problem(500, "INTERNAL"), problem(503, "ALERTS_UNAVAILABLE")])
def test_test_alert_rule_is_not_retried_after_an_error(make_client, answer) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(answer, json_response(202, ALERT))
    with pytest.raises(pantech.InternalServerError):
        make_client(rec).alerts.rules.test("alr_1")
    assert len(rec.requests) == 1


def test_test_alert_rule_is_not_retried_after_a_lost_answer(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(httpx.ConnectError("reset"), json_response(202, ALERT))
    with pytest.raises(pantech.APIConnectionError):
        make_client(rec).alerts.rules.test("alr_1")
    assert len(rec.requests) == 1


def test_alert_test_too_soon_is_raised_at_once(make_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(429, "ALERT_TEST_TOO_SOON", headers={"Retry-After": "60"}), json_response(202, ALERT))
    with pytest.raises(pantech.RateLimitError) as exc:
        make_client(rec).alerts.rules.test("alr_1")
    assert len(rec.requests) == 1
    assert sleeps == []
    assert exc.value.code == "ALERT_TEST_TOO_SOON"
    assert exc.value.retry_after == 60.0
    assert exc.value.code in pantech.ALERT_ERROR_CODES


def test_other_429s_on_the_test_route_are_still_retried(make_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(429, "RATE_LIMITED", headers={"Retry-After": "2"}), json_response(202, ALERT))
    assert make_client(rec).alerts.rules.test("alr_1")["id"] == "alt_1"
    assert len(rec.requests) == 2
    assert sleeps == [2.0]
    assert rec.requests[0].headers["Idempotency-Key"] == rec.requests[1].headers["Idempotency-Key"]


def test_a_429_without_a_problem_body_is_still_retried(make_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    slow_down = httpx.Response(429, content=b"slow down", headers={"Retry-After": "1"})
    rec = Recorder(slow_down, json_response(200, INSIGHTS))
    make_client(rec).kubernetes.get_cost_insights("k8s_1")
    assert len(rec.requests) == 2
    assert sleeps == [1.0]


class _LostBody(httpx.SyncByteStream, httpx.AsyncByteStream):
    """A body whose connection drops while it is read."""

    def __iter__(self) -> Iterator[bytes]:
        raise httpx.ReadError("connection lost")
        yield b""  # pragma: no cover

    async def __aiter__(self) -> AsyncIterator[bytes]:
        raise httpx.ReadError("connection lost")
        yield b""  # pragma: no cover


def _lost_429(_: httpx.Request) -> httpx.Response:
    return httpx.Response(
        429, stream=_LostBody(), headers={"Content-Type": "application/problem+json", "Retry-After": "60"}
    )


def test_a_lost_429_body_stops_a_call_the_api_does_not_replay(make_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    # The lost body may have said ALERT_TEST_TOO_SOON: a delayed test is not sent.
    rec = Recorder(_lost_429, json_response(202, ALERT))
    with pytest.raises(pantech.RateLimitError) as exc:
        make_client(rec).alerts.rules.test("alr_1")
    assert len(rec.requests) == 1
    assert sleeps == []
    assert exc.value.retry_after == 60.0


def test_a_429_body_over_the_cap_stops_a_call_the_api_does_not_replay(make_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(429, "ALERT_TEST_TOO_SOON", headers={"Retry-After": "0"}), json_response(202, ALERT))
    with pytest.raises(pantech.RateLimitError):
        make_client(rec, max_response_bytes=40).alerts.rules.test("alr_1")
    assert len(rec.requests) == 1
    assert sleeps == []


def test_a_lost_429_body_is_still_retried_on_a_replayed_call(make_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(_lost_429, json_response(200, INSIGHTS))
    assert make_client(rec).kubernetes.get_cost_insights("k8s_1") == INSIGHTS
    assert len(rec.requests) == 2
    assert sleeps == [60.0]


@pytest.mark.parametrize("code", [[], {}, 7, None])
def test_a_429_whose_code_is_not_a_string_is_retried(make_client, sleeps, code) -> None:  # type: ignore[no-untyped-def]
    malformed = json_response(429, {"code": code}, headers={"Retry-After": "1"})
    rec = Recorder(malformed, json_response(202, ALERT))
    assert make_client(rec).alerts.rules.test("alr_1")["id"] == "alt_1"
    assert len(rec.requests) == 2
    assert sleeps == [1.0]


# -- alerts --------------------------------------------------------------------


def test_list_alerts_and_pages(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"data": [ALERT], "next_cursor": "c2"}),
        json_response(200, {"data": [ALERT], "next_cursor": "c2"}),
        json_response(200, {"data": [{**ALERT, "id": "alt_2"}], "next_cursor": None}),
    )
    client = make_client(rec)
    page = client.alerts.list(limit=10, cursor="c1")
    assert route(rec.requests[0]) == ("GET", "/public/v1/alerts")
    assert dict(rec.requests[0].url.params) == {"limit": "10", "cursor": "c1"}
    assert page["next_cursor"] == "c2"
    assert [a["id"] for a in client.alerts.list_all(limit=10)] == ["alt_1", "alt_2"]
    assert dict(rec.requests[1].url.params) == {"limit": "10"}
    assert dict(rec.requests[2].url.params) == {"limit": "10", "cursor": "c2"}


def test_acknowledge_alert(make_client) -> None:  # type: ignore[no-untyped-def]
    acked = {**ALERT, "acknowledged_at": "2027-01-02T11:00:00Z", "acknowledged_by_user_id": "usr_1"}
    rec = Recorder(json_response(200, acked))
    alert = make_client(rec).alerts.acknowledge("alt_1")
    assert route(rec.requests[0]) == ("POST", "/public/v1/alerts/alt_1/acknowledge")
    assert rec.requests[0].headers["Idempotency-Key"]
    assert alert["acknowledged_by_user_id"] == "usr_1"


def test_acknowledge_alert_not_found(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.NotFoundError) as exc:
        make_client(Recorder(problem(404, "ALERT_NOT_FOUND"))).alerts.acknowledge("alt_9")
    assert exc.value.code in pantech.ALERT_ERROR_CODES


@pytest.mark.parametrize(
    "call",
    [
        lambda c: c.alerts.rules.list(),
        lambda c: c.alerts.rules.create(type="vm_burst"),
        lambda c: c.alerts.rules.test("alr_1"),
        lambda c: c.alerts.list(),
        lambda c: c.alerts.acknowledge("alt_1"),
        lambda c: c.audit_log.list(),
        lambda c: c.audit_log.export(),
    ],
)
def test_pro_required(make_client, call) -> None:  # type: ignore[no-untyped-def]
    detail = "Monitoring and alerts are part of Pantech Pro."
    rec = Recorder(problem(402, "PRO_REQUIRED", detail))
    with pytest.raises(pantech.PaymentRequiredError) as exc:
        call(make_client(rec))
    assert exc.value.status == 402
    assert exc.value.code == pantech.PRO_REQUIRED == "PRO_REQUIRED"
    assert exc.value.detail == detail
    assert len(rec.requests) == 1
    assert pantech.PRO_REQUIRED in pantech.ALERT_ERROR_CODES
    assert pantech.PRO_REQUIRED in pantech.AUDIT_LOG_ERROR_CODES


@pytest.mark.parametrize(
    "call",
    [
        lambda c: c.alerts.rules.get("alr_1"),
        lambda c: c.alerts.rules.update("alr_1", enabled=True),
        lambda c: c.alerts.list(),
        lambda c: c.audit_log.list(),
        lambda c: c.audit_log.export(),
    ],
)
def test_pro_renewal_required(make_client, call) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(402, "PRO_RENEWAL_REQUIRED", "Renew Pantech Pro.", **RENEWAL))
    with pytest.raises(pantech.PaymentRequiredError) as exc:
        call(make_client(rec))
    err = exc.value
    assert err.code == pantech.PRO_RENEWAL_REQUIRED == "PRO_RENEWAL_REQUIRED"
    assert err.grace_until == "2027-01-09T00:00:00Z"
    assert err.amount_needed_minor == 1_250_000
    assert err.total_minor == 2_150_000
    assert err.credit_balance_minor == 900_000
    assert err.currency == "NGN"
    assert len(rec.requests) == 1
    assert err.code in pantech.ALERT_ERROR_CODES
    assert err.code in pantech.AUDIT_LOG_ERROR_CODES


def test_renewal_fields_are_none_when_absent_or_malformed(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.PaymentRequiredError) as exc:
        make_client(Recorder(problem(402, "PRO_REQUIRED"))).alerts.list()
    err = exc.value
    assert (err.grace_until, err.amount_needed_minor, err.total_minor, err.credit_balance_minor, err.currency) == (
        None,
        None,
        None,
        None,
        None,
    )
    bad = {"grace_until": 5, "amount_needed_minor": "12", "total_minor": True, "credit_balance_minor": 1.5}
    with pytest.raises(pantech.PaymentRequiredError) as exc:
        make_client(Recorder(problem(402, "PRO_RENEWAL_REQUIRED", currency="", **bad))).alerts.list()
    err = exc.value
    assert (err.grace_until, err.amount_needed_minor, err.total_minor, err.credit_balance_minor, err.currency) == (
        None,
        None,
        None,
        None,
        None,
    )


def test_pro_billing_url() -> None:
    assert pantech.PRO_BILLING_URL == "https://console.pantechdynamics.com/billing"


def test_alerts_unavailable(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.InternalServerError) as exc:
        make_client(Recorder(problem(503, "ALERTS_UNAVAILABLE")), max_retries=0).alerts.list()
    assert exc.value.code in pantech.ALERT_ERROR_CODES


# -- audit log -----------------------------------------------------------------


def test_list_audit_log_with_filters(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"data": [ENTRY, SECURITY_ENTRY], "next_cursor": None}))
    page = make_client(rec).audit_log.list(
        member_id="usr_1",
        api_key_id="key_1",
        action="instances.",
        resource_type="instance",
        resource_id="vm_1",
        outcome="refused",
        kind="action",
        from_="2026-12-01T00:00:00Z",
        to="2027-01-01T00:00:00Z",
        limit=100,
        cursor="c1",
    )
    req = rec.requests[0]
    assert route(req) == ("GET", "/public/v1/audit-log")
    assert dict(req.url.params) == {
        "member_id": "usr_1",
        "api_key_id": "key_1",
        "action": "instances.",
        "resource_type": "instance",
        "resource_id": "vm_1",
        "outcome": "refused",
        "kind": "action",
        "from": "2026-12-01T00:00:00Z",
        "to": "2027-01-01T00:00:00Z",
        "limit": "100",
        "cursor": "c1",
    }
    assert page["next_cursor"] is None
    assert page["data"][0]["actor"]["api_key_name"] == "ci"
    assert page["data"][0]["location"] is None
    assert page["data"][0]["account_security"] is None
    security = page["data"][1]
    assert security["kind"] == "account_security"
    assert security["account_security"] == SECURITY_ENTRY["account_security"]
    assert security["detail"] == {"value": "legacy"}


def test_list_audit_log_account_security_kind(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"data": [SECURITY_ENTRY], "next_cursor": None}))
    make_client(rec).audit_log.list(kind="account_security", action="account_security.")
    assert dict(rec.requests[0].url.params) == {"kind": "account_security", "action": "account_security."}


def test_audit_log_list_all_follows_the_cursor(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"data": [ENTRY], "next_cursor": "c2"}),
        json_response(200, {"data": [{**ENTRY, "id": "ev_2"}], "next_cursor": None}),
    )
    entries = list(make_client(rec).audit_log.list_all(kind="sign_in", from_="2026-12-01T00:00:00Z", limit=1))
    assert [e["id"] for e in entries] == ["ev_1", "ev_2"]
    assert len(rec.requests) == 2
    assert dict(rec.requests[0].url.params) == {"kind": "sign_in", "from": "2026-12-01T00:00:00Z", "limit": "1"}
    assert dict(rec.requests[1].url.params) == {
        "kind": "sign_in",
        "from": "2026-12-01T00:00:00Z",
        "limit": "1",
        "cursor": "c2",
    }


def test_audit_log_list_all_stops_on_a_repeated_cursor(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"data": [ENTRY], "next_cursor": "same"}))
    assert len(list(make_client(rec).audit_log.list_all())) == 2
    assert len(rec.requests) == 2


def test_audit_log_list_all_stops_on_a_null_cursor(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"data": [], "next_cursor": None}))
    assert list(make_client(rec).audit_log.list_all()) == []
    assert len(rec.requests) == 1


def test_export_audit_log(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(csv_response(CSV, "c2"))
    page = make_client(rec).audit_log.export(outcome="allowed", from_="2026-12-01T00:00:00Z", limit=5000, cursor="c1")
    req = rec.requests[0]
    assert route(req) == ("GET", "/public/v1/audit-log/export")
    assert req.headers["Accept"] == "text/csv"
    assert dict(req.url.params) == {
        "outcome": "allowed",
        "from": "2026-12-01T00:00:00Z",
        "limit": "5000",
        "cursor": "c1",
    }
    assert page == {"csv": CSV, "next_cursor": "c2"}


@pytest.mark.parametrize("cursor", ["", None])
def test_export_audit_log_last_page(make_client, cursor) -> None:  # type: ignore[no-untyped-def]
    page = make_client(Recorder(csv_response(CSV, cursor))).audit_log.export()
    assert page["next_cursor"] == ""
    assert page["csv"] == CSV


@pytest.mark.parametrize(
    ("status", "code", "cls"),
    [
        (400, "INVALID_QUERY", pantech.BadRequestError),
        (400, "INVALID_FILTER", pantech.BadRequestError),
        (422, "FILTER_BY_MEMBER", pantech.ValidationError),
        (403, "ACCESS_DENIED", pantech.PermissionDeniedError),
    ],
)
def test_audit_log_errors(make_client, status, code, cls) -> None:  # type: ignore[no-untyped-def]
    for call in (lambda c: c.audit_log.list(), lambda c: c.audit_log.export()):
        with pytest.raises(cls) as exc:
            call(make_client(Recorder(problem(status, code))))
        assert exc.value.code == code
    if code != "ACCESS_DENIED":
        assert code in pantech.AUDIT_LOG_ERROR_CODES


def test_audit_log_unavailable(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.InternalServerError) as exc:
        make_client(Recorder(problem(503, "AUDIT_LOG_UNAVAILABLE")), max_retries=0).audit_log.export()
    assert exc.value.code in pantech.AUDIT_LOG_ERROR_CODES


# -- Kubernetes costs ----------------------------------------------------------


def test_get_kubernetes_costs(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, COSTS))
    costs = make_client(rec).kubernetes.get_costs("k8s_1", from_="2026-12-01", to="2027-01-01", group_by="workload")
    req = rec.requests[0]
    assert route(req) == ("GET", "/public/v1/kubernetes-clusters/k8s_1/costs")
    assert dict(req.url.params) == {"from": "2026-12-01", "to": "2027-01-01", "group_by": "workload"}
    assert costs["priced"] is False
    assert costs["total_minor"] is None
    assert costs["forecast"] is None
    assert costs["from"] == "2026-12-01"


def test_get_kubernetes_costs_defaults(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, COSTS))
    make_client(rec).kubernetes.get_costs("k8s_1")
    assert not rec.requests[0].url.params


def test_get_kubernetes_cost_recommendations(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"cluster_id": "k8s_1", "workloads": [], "node_pools": []}))
    make_client(rec).kubernetes.get_cost_recommendations("k8s_1")
    assert route(rec.requests[0]) == ("GET", "/public/v1/kubernetes-clusters/k8s_1/cost-recommendations")


def test_get_kubernetes_cost_insights(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, INSIGHTS))
    insights = make_client(rec).kubernetes.get_cost_insights("k8s_1")
    assert route(rec.requests[0]) == ("GET", "/public/v1/kubernetes-clusters/k8s_1/cost-insights")
    assert insights["status"]["state"] == "off"


@pytest.mark.parametrize("enabled", [True, False])
def test_set_kubernetes_cost_insights(make_client, enabled) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(503, "KUBERNETES_COSTS_UNAVAILABLE"), json_response(200, {**INSIGHTS, "enabled": enabled}))
    insights = make_client(rec).kubernetes.set_cost_insights("k8s_1", enabled=enabled)
    assert route(rec.requests[0]) == ("PUT", "/public/v1/kubernetes-clusters/k8s_1/cost-insights")
    assert body(rec.requests[0]) == {"enabled": enabled}
    # An ordinary replayed write: retried with the same key.
    assert len(rec.requests) == 2
    assert rec.requests[0].headers["Idempotency-Key"] == rec.requests[1].headers["Idempotency-Key"]
    assert insights["enabled"] is enabled


def test_set_kubernetes_cost_insights_needs_enabled() -> None:
    client = pantech.Pantech(api_key="PAN_x")
    with pytest.raises(TypeError):
        client.kubernetes.set_cost_insights("k8s_1")  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("status", "code", "cls"),
    [
        (400, "INVALID_COST_WINDOW", pantech.BadRequestError),
        (400, "INVALID_COST_GROUP_BY", pantech.BadRequestError),
        (404, "KUBERNETES_CLUSTER_NOT_FOUND", pantech.NotFoundError),
        (422, "KUBERNETES_COST_WINDOW_TOO_LARGE", pantech.ValidationError),
    ],
)
def test_kubernetes_cost_errors(make_client, status, code, cls) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(cls) as exc:
        make_client(Recorder(problem(status, code))).kubernetes.get_costs("k8s_1", from_="2027-01-02")
    assert exc.value.code == code
    assert code in pantech.KUBERNETES_COST_ERROR_CODES


def test_kubernetes_costs_unavailable(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.InternalServerError) as exc:
        make_client(Recorder(problem(503, "KUBERNETES_COSTS_UNAVAILABLE")), max_retries=0).kubernetes.get_costs("k8s_1")
    assert exc.value.code in pantech.KUBERNETES_COST_ERROR_CODES


# -- IAM -----------------------------------------------------------------------


def test_iam_actions_carry_named_only(make_client) -> None:  # type: ignore[no-untyped-def]
    action = {
        "action": "audit_logs:Read",
        "service": "audit_logs",
        "description": "Read the audit log.",
        "resource_types": [],
        "read": True,
        "named_only": True,
    }
    rec = Recorder(json_response(200, {"data": [action], "next_cursor": None}))
    actions = make_client(rec).iam.actions.list()
    assert actions["data"][0]["named_only"] is True
    assert "named_only" in pantech.types.IamAction.__optional_keys__


# -- asyncio -------------------------------------------------------------------


async def test_async_alert_rules(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"data": [RULE], "next_cursor": None, "database_alert_rules": {}}),
        json_response(201, RULE),
        json_response(200, RULE),
        httpx.Response(204),
        json_response(202, ALERT),
    )
    client = make_async_client(rec)
    assert (await client.alerts.rules.list())["data"][0]["id"] == "alr_1"
    await client.alerts.rules.create(type="vm_burst", enabled=False)
    await client.alerts.rules.update("alr_1", channels={"email": True})
    assert await client.alerts.rules.delete("alr_1") is None
    await client.alerts.rules.test("alr_1")
    assert [route(r) for r in rec.requests] == [
        ("GET", "/public/v1/alert-rules"),
        ("POST", "/public/v1/alert-rules"),
        ("PATCH", "/public/v1/alert-rules/alr_1"),
        ("DELETE", "/public/v1/alert-rules/alr_1"),
        ("POST", "/public/v1/alert-rules/alr_1/test"),
    ]
    assert body(rec.requests[1]) == {"type": "vm_burst", "enabled": False}
    assert body(rec.requests[2]) == {"channels": {"email": True}}
    assert all(r.headers.get("Idempotency-Key") for r in rec.requests[1:])


async def test_async_get_alert_rule_and_renewal(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, RULE))
    assert (await make_async_client(rec).alerts.rules.get("alr_1"))["id"] == "alr_1"
    assert route(rec.requests[0]) == ("GET", "/public/v1/alert-rules/alr_1")
    client = make_async_client(Recorder(problem(402, "PRO_RENEWAL_REQUIRED", **RENEWAL)))
    with pytest.raises(pantech.PaymentRequiredError) as exc:
        await client.audit_log.list()
    assert exc.value.code == "PRO_RENEWAL_REQUIRED"
    assert exc.value.total_minor == 2_150_000


@pytest.mark.parametrize("method", ["update", "delete", "acknowledge"])
async def test_async_alert_writes_are_sent_once(make_async_client, method) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(500, "INTERNAL"), json_response(200, RULE))
    client = make_async_client(rec)
    with pytest.raises(pantech.InternalServerError):
        if method == "update":
            await client.alerts.rules.update("alr_1", enabled=False)
        elif method == "delete":
            await client.alerts.rules.delete("alr_1")
        else:
            await client.alerts.acknowledge("alt_1")
    assert len(rec.requests) == 1


async def test_async_create_alert_rule_is_retried(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(503, "SERVICE_UNAVAILABLE"), json_response(201, RULE))
    await make_async_client(rec).alerts.rules.create(type="vm_burst")
    assert len(rec.requests) == 2
    assert rec.requests[0].headers["Idempotency-Key"] == rec.requests[1].headers["Idempotency-Key"]


async def test_async_test_alert_rule_is_sent_once(make_async_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(502, "BAD_GATEWAY"), json_response(202, ALERT))
    with pytest.raises(pantech.InternalServerError):
        await make_async_client(rec).alerts.rules.test("alr_1")
    assert len(rec.requests) == 1
    rec = Recorder(httpx.ConnectError("reset"), json_response(202, ALERT))
    with pytest.raises(pantech.APIConnectionError):
        await make_async_client(rec).alerts.rules.test("alr_1")
    assert len(rec.requests) == 1
    assert sleeps == []


async def test_async_alert_test_too_soon(make_async_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(429, "ALERT_TEST_TOO_SOON", headers={"Retry-After": "60"}), json_response(202, ALERT))
    with pytest.raises(pantech.RateLimitError) as exc:
        await make_async_client(rec).alerts.rules.test("alr_1")
    assert exc.value.code == "ALERT_TEST_TOO_SOON"
    assert exc.value.retry_after == 60.0
    assert len(rec.requests) == 1
    assert sleeps == []
    rec = Recorder(problem(429, "RATE_LIMITED", headers={"Retry-After": "3"}), json_response(202, ALERT))
    await make_async_client(rec).alerts.rules.test("alr_1")
    assert len(rec.requests) == 2
    assert sleeps == [3.0]


async def test_async_unreadable_429_stops_a_call_the_api_does_not_replay(make_async_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(_lost_429, json_response(202, ALERT))
    with pytest.raises(pantech.RateLimitError):
        await make_async_client(rec).alerts.rules.test("alr_1")
    assert len(rec.requests) == 1
    rec = Recorder(problem(429, "ALERT_TEST_TOO_SOON", headers={"Retry-After": "0"}), json_response(202, ALERT))
    with pytest.raises(pantech.RateLimitError):
        await make_async_client(rec, max_response_bytes=40).alerts.rules.test("alr_1")
    assert len(rec.requests) == 1
    assert sleeps == []
    # A replayed call is still retried.
    rec = Recorder(_lost_429, json_response(200, INSIGHTS))
    assert await make_async_client(rec).kubernetes.get_cost_insights("k8s_1") == INSIGHTS
    assert len(rec.requests) == 2
    assert sleeps == [60.0]


async def test_async_429_whose_code_is_not_a_string_is_retried(make_async_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(429, {"code": []}, headers={"Retry-After": "1"}), json_response(202, ALERT))
    assert (await make_async_client(rec).alerts.rules.test("alr_1"))["id"] == "alt_1"
    assert len(rec.requests) == 2
    assert sleeps == [1.0]


async def test_async_alerts(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"data": [ALERT], "next_cursor": None}),
        json_response(200, {"data": [ALERT], "next_cursor": "c2"}),
        json_response(200, {"data": [{**ALERT, "id": "alt_2"}], "next_cursor": None}),
        json_response(200, ALERT),
    )
    client = make_async_client(rec)
    await client.alerts.list(limit=5)
    assert dict(rec.requests[0].url.params) == {"limit": "5"}
    assert [a["id"] async for a in client.alerts.list_all()] == ["alt_1", "alt_2"]
    assert rec.requests[2].url.params["cursor"] == "c2"
    await client.alerts.acknowledge("alt_1")
    assert route(rec.requests[3]) == ("POST", "/public/v1/alerts/alt_1/acknowledge")


async def test_async_pro_required(make_async_client) -> None:  # type: ignore[no-untyped-def]
    client = make_async_client(Recorder(problem(402, "PRO_REQUIRED")))
    for call in (client.alerts.list, client.audit_log.list, client.audit_log.export, client.alerts.rules.list):
        with pytest.raises(pantech.PaymentRequiredError) as exc:
            await call()
        assert exc.value.code == "PRO_REQUIRED"


async def test_async_audit_log(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"data": [ENTRY], "next_cursor": None}),
        json_response(200, {"data": [ENTRY], "next_cursor": "c2"}),
        json_response(200, {"data": [{**ENTRY, "id": "ev_2"}], "next_cursor": None}),
        csv_response(CSV, "c9"),
    )
    client = make_async_client(rec)
    page = await client.audit_log.list(member_id="usr_1", to="2027-01-01T00:00:00Z")
    assert dict(rec.requests[0].url.params) == {"member_id": "usr_1", "to": "2027-01-01T00:00:00Z"}
    assert page["next_cursor"] is None
    ids: List[str] = [e["id"] async for e in client.audit_log.list_all(outcome="refused")]
    assert ids == ["ev_1", "ev_2"]
    assert dict(rec.requests[2].url.params) == {"outcome": "refused", "cursor": "c2"}
    export = await client.audit_log.export(kind="sign_in", from_="2026-12-01T00:00:00Z")
    assert route(rec.requests[3]) == ("GET", "/public/v1/audit-log/export")
    assert rec.requests[3].headers["Accept"] == "text/csv"
    assert dict(rec.requests[3].url.params) == {"kind": "sign_in", "from": "2026-12-01T00:00:00Z"}
    assert export == {"csv": CSV, "next_cursor": "c9"}


async def test_async_kubernetes_costs(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, COSTS),
        json_response(200, {"cluster_id": "k8s_1", "workloads": [], "node_pools": []}),
        json_response(200, INSIGHTS),
        json_response(200, {**INSIGHTS, "enabled": True}),
    )
    client = make_async_client(rec)
    costs = await client.kubernetes.get_costs("k8s_1", from_="2026-12-01", group_by="namespace")
    assert dict(rec.requests[0].url.params) == {"from": "2026-12-01", "group_by": "namespace"}
    assert costs["forecast"] is None
    await client.kubernetes.get_cost_recommendations("k8s_1")
    await client.kubernetes.get_cost_insights("k8s_1")
    insights = await client.kubernetes.set_cost_insights("k8s_1", enabled=True)
    assert [route(r) for r in rec.requests] == [
        ("GET", "/public/v1/kubernetes-clusters/k8s_1/costs"),
        ("GET", "/public/v1/kubernetes-clusters/k8s_1/cost-recommendations"),
        ("GET", "/public/v1/kubernetes-clusters/k8s_1/cost-insights"),
        ("PUT", "/public/v1/kubernetes-clusters/k8s_1/cost-insights"),
    ]
    assert body(rec.requests[3]) == {"enabled": True}
    assert rec.requests[3].headers["Idempotency-Key"]
    assert insights["enabled"] is True


async def test_async_kubernetes_cost_error(make_async_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.BadRequestError) as exc:
        await make_async_client(Recorder(problem(400, "INVALID_COST_WINDOW"))).kubernetes.get_costs("k8s_1")
    assert exc.value.code == "INVALID_COST_WINDOW"
