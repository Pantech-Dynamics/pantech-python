"""Load balancer security, IP presets, pricing, Managed Valkey, IAM and the
optional DELETE Idempotency-Key."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

import pantech
from pantech import iam

from .conftest import Recorder, json_response, problem


def body(request: httpx.Request) -> Any:
    return json.loads(request.content) if request.content else None


def test_set_load_balancer_security(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(202, {"operation_id": "op_1", "resource_id": "lb_1", "status": "pending"}))
    make_client(rec).load_balancers.set_security(
        "lb_1",
        waf={"mode": "detect", "paranoia": 1},
        rate_limits=[{"path_prefix": "/login", "requests": 10, "window_seconds": 60, "key": "ip", "action": "429"}],
        ip_deny=["198.51.100.0/24"],
        trusted_proxies={"preset": "cloudflare"},
        cidr_presets=["cloudflare"],
    )
    req = rec.requests[0]
    assert (req.method, req.url.path) == ("PUT", "/public/v1/load-balancers/lb_1/security")
    assert body(req)["waf"] == {"mode": "detect", "paranoia": 1}
    assert body(req)["trusted_proxies"] == {"preset": "cloudflare"}
    assert req.headers["Idempotency-Key"]


def test_waf_events_filters_and_pages(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"data": [{"rule_id": 942100}], "next_cursor": "c2"}),
        json_response(200, {"data": [{"rule_id": 942100}], "next_cursor": "c2"}),
        json_response(200, {"data": [{"rule_id": 941100}], "next_cursor": None}),
    )
    client = make_client(rec)
    client.load_balancers.list_waf_events("lb_1", action="blocked", limit=50)
    assert rec.requests[0].url.path == "/public/v1/load-balancers/lb_1/waf-events"
    assert rec.requests[0].url.params["action"] == "blocked"
    assert rec.requests[0].url.params["limit"] == "50"
    assert [e["rule_id"] for e in client.load_balancers.list_all_waf_events("lb_1")] == [942100, 941100]
    assert rec.requests[2].url.params["cursor"] == "c2"


@pytest.mark.parametrize(
    ("status", "code", "cls"),
    [
        (403, "LOAD_BALANCER_SECURITY_NOT_ENABLED", pantech.PermissionDeniedError),
        (422, "GEO_NEEDS_WAF", pantech.ValidationError),
        (422, "INVALID_CIDR", pantech.ValidationError),
        (422, "LOAD_BALANCER_WAF_APPLIANCE_TOO_SMALL", pantech.ValidationError),
    ],
)
def test_security_errors(make_client, status, code, cls) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(cls) as exc:
        make_client(Recorder(problem(status, code, "Refused."))).load_balancers.set_security("lb_1", geo={})
    assert exc.value.code == code
    assert code in pantech.LOAD_BALANCER_ERROR_CODES


@pytest.mark.parametrize(
    "code",
    ["INVALID_NAME", "INVALID_ALGORITHM", "INVALID_PORT", "INVALID_CIDR", "TOO_MANY_CIDRS", "IPV6_NOT_SUPPORTED"],
)
def test_load_balancer_field_codes(make_client, code) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.ValidationError) as exc:
        make_client(Recorder(problem(422, code, "Fix the field."))).load_balancers.update("lb_1", name="x")
    assert exc.value.code == code
    assert code in pantech.LOAD_BALANCER_ERROR_CODES


def test_ip_presets(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"name": "cloudflare", "cidrs": ["173.245.48.0/20"], "updated_at": "x", "source": "x"}),
        problem(404, "IP_PRESET_NOT_FOUND", "No such preset."),
    )
    client = make_client(rec)
    assert client.catalog.get_ip_preset("cloudflare")["cidrs"] == ["173.245.48.0/20"]
    assert rec.requests[0].url.path == "/public/v1/ip-presets/cloudflare"
    with pytest.raises(pantech.NotFoundError) as exc:
        client.catalog.get_ip_preset("nope")
    assert exc.value.code == "IP_PRESET_NOT_FOUND"


def test_rate_card_and_extended_estimate(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"nominal_month_hours": 730}), json_response(200, {"total_minor": 1}))
    client = make_client(rec)
    assert client.catalog.get_rate_card()["nominal_month_hours"] == 730
    assert (rec.requests[0].method, rec.requests[0].url.path) == ("GET", "/public/v1/pricing/rate-card")
    client.catalog.estimate_price(currency="NGN", include_vat=True, public_ip_count=2, dns_zone_count=1)
    assert body(rec.requests[1]) == {"currency": "NGN", "include_vat": True, "public_ip_count": 2, "dns_zone_count": 1}


def test_disk_offering_currency(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"data": [], "next_cursor": None}), problem(422, "UNSUPPORTED_CURRENCY", "Use NGN or USD.")
    )
    client = make_client(rec)
    client.catalog.list_disk_offerings(currency="USD")
    assert rec.requests[0].url.params["currency"] == "USD"
    with pytest.raises(pantech.ValidationError) as exc:
        client.catalog.quote_disk_offering("ssd", currency="EUR")  # type: ignore[arg-type]
    assert exc.value.code in pantech.PRICING_ERROR_CODES


def test_valkey_database(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(202, {"order_id": "dbo_1"}), json_response(202, {"operation_id": "op_1"}))
    client = make_client(rec)
    client.databases.create(
        name="cache",
        engine="valkey",
        version="8",
        plan_slug="db-s-1vcpu-1gb",
        zone_id="zone_1",
        eviction_policy="allkeys-lru",
    )
    assert body(rec.requests[0])["engine"] == "valkey"
    assert body(rec.requests[0])["eviction_policy"] == "allkeys-lru"
    client.databases.update("db_1", eviction_policy="noeviction")
    assert body(rec.requests[1]) == {"eviction_policy": "noeviction"}


@pytest.mark.parametrize("code", sorted(pantech.DATABASE_ENGINE_ERROR_CODES))
def test_valkey_errors(make_client, code) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.ValidationError) as exc:
        make_client(Recorder(problem(422, code, "Not for this engine."))).databases.update(
            "db_1", eviction_policy="noeviction"
        )
    assert exc.value.code == code


def test_iam_additions(make_client) -> None:  # type: ignore[no-untyped-def]
    for policy_id in ("pol_pantech_tunnel_manager", "pol_pantech_registry_admin", "pol_pantech_webhook_manager"):
        assert policy_id in iam.MANAGED_POLICY_IDS
    rec = Recorder(
        json_response(
            200,
            {
                "data": [
                    {
                        "action": "tunnels:RevokeCredential",
                        "service": "tunnels",
                        "description": "Revoke a tunnel credential.",
                        "resource_types": ["tunnel_credential"],
                        "read": False,
                        "destructive": True,
                    }
                ]
            },
        )
    )
    actions = make_client(rec).iam.actions.list()
    assert actions["data"][0]["destructive"] is True
    assert len(iam.allow(["tunnels:Read", "images:Create", "instances:AppCredentials"])["actions"]) == 3


def test_delete_still_sends_one_key_across_retries(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        problem(503, "SERVICE_UNAVAILABLE", headers={"Retry-After": "0"}),
        problem(503, "SERVICE_UNAVAILABLE", headers={"Retry-After": "0"}),
        httpx.Response(204),
    )
    make_client(rec, max_retries=2).tunnels.delete("tun_1")
    assert len(rec.requests) == 3
    keys = {r.headers["Idempotency-Key"] for r in rec.requests}
    assert len(keys) == 1
    assert next(iter(keys))


def test_gone_is_exported() -> None:
    assert issubclass(pantech.GoneError, pantech.APIError)
    for name in (
        "IMAGE_ERROR_CODES",
        "APP_ERROR_CODES",
        "TUNNEL_ERROR_CODES",
        "LOAD_BALANCER_ERROR_CODES",
        "DATABASE_ENGINE_ERROR_CODES",
        "PRICING_ERROR_CODES",
        "GoneError",
    ):
        assert name in pantech.__all__
