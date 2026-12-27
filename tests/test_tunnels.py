from __future__ import annotations

import json
import logging
from typing import Any, Dict

import httpx
import pytest

import pantech

from .conftest import Recorder, json_response, problem

SECRET = "ptc_9f2c_s3cr3t_value"
CODE = "ABCDE-FGHIJ"


def body(request: httpx.Request) -> Any:
    return json.loads(request.content) if request.content else None


def tunnel(**extra: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "id": "tun_1",
        "name": "myapp",
        "hostname": "myapp.pfargotunnel.com",
        "url": "https://myapp.pfargotunnel.com",
        "description": "",
        "status": "offline",
        "takedown_reason": None,
        "connections": [],
        "last_seen_at": None,
        "traffic_this_month": {},
        "custom_domains": [],
        "run_command": "pantech-tunnel http 3000 --name myapp",
        "created_at": "2026-12-27T09:00:00Z",
    }
    out.update(extra)
    return out


def credential(**extra: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "id": "tuc_1",
        "name": "laptop",
        "status": "active",
        "enrollment_expires_at": None,
        "last_used_at": None,
        "created_at": "2026-12-27T09:00:00Z",
        "revoked_at": None,
        "secret": SECRET,
        "enrollment_code": None,
        "login_command": f"pantech-tunnel login --credential {SECRET}",
    }
    out.update(extra)
    return out


def test_tunnel_crud(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(201, tunnel()),
        json_response(200, tunnel()),
        json_response(200, tunnel(description="team demo")),
        httpx.Response(204),
    )
    client = make_client(rec)
    created = client.tunnels.create(name="myapp", description="demo")
    assert created["run_command"] == "pantech-tunnel http 3000 --name myapp"
    client.tunnels.get("tun_1")
    client.tunnels.update("tun_1", description="team demo")
    assert client.tunnels.delete("tun_1") is None
    assert [(r.method, r.url.path) for r in rec.requests] == [
        ("POST", "/public/v1/tunnels"),
        ("GET", "/public/v1/tunnels/tun_1"),
        ("PATCH", "/public/v1/tunnels/tun_1"),
        ("DELETE", "/public/v1/tunnels/tun_1"),
    ]
    assert body(rec.requests[0]) == {"name": "myapp", "description": "demo"}
    assert body(rec.requests[2]) == {"description": "team demo"}
    assert rec.requests[0].headers["Idempotency-Key"]
    # The API treats a DELETE key as optional; the SDK still sends one.
    assert rec.requests[3].headers["Idempotency-Key"]


def test_tunnel_list_all_and_summary(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"data": [tunnel()], "next_cursor": "c2"}),
        json_response(200, {"data": [tunnel(id="tun_2")], "next_cursor": None}),
        json_response(200, {"domain": "pfargotunnel.com", "tunnels": 2}),
    )
    client = make_client(rec)
    assert [t["id"] for t in client.tunnels.list_all(limit=1)] == ["tun_1", "tun_2"]
    assert rec.requests[1].url.params["cursor"] == "c2"
    assert client.tunnels.get_summary()["domain"] == "pfargotunnel.com"
    assert rec.requests[2].url.path == "/public/v1/tunnel-summary"


def test_tunnels_not_enabled(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(403, "TUNNELS_NOT_ENABLED", "Pantech Tunnel is not available to this organization yet."))
    with pytest.raises(pantech.PermissionDeniedError) as exc:
        make_client(rec).tunnels.create(name="myapp")
    assert exc.value.code == "TUNNELS_NOT_ENABLED"
    assert exc.value.code in pantech.TUNNEL_ERROR_CODES
    assert "TUNNELS_UNAVAILABLE" not in pantech.TUNNEL_ERROR_CODES
    assert len(rec.requests) == 1


def test_tunnel_not_found_and_name_taken(make_client) -> None:  # type: ignore[no-untyped-def]
    client = make_client(
        Recorder(problem(404, "TUNNEL_NOT_FOUND", "No such tunnel."), problem(409, "TUNNEL_NAME_TAKEN", "Taken."))
    )
    with pytest.raises(pantech.NotFoundError) as missing:
        client.tunnels.get("tun_other_org")
    assert missing.value.code == "TUNNEL_NOT_FOUND"
    with pytest.raises(pantech.ConflictError) as taken:
        client.tunnels.create(name="myapp")
    assert taken.value.code == "TUNNEL_NAME_TAKEN"


def test_tunnel_ids_are_escaped_in_the_path(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, tunnel()))
    make_client(rec).tunnels.get("a/b?c")
    assert rec.requests[0].url.raw_path.startswith(b"/public/v1/tunnels/a%2Fb%3Fc")


def test_tunnel_domains(make_client) -> None:  # type: ignore[no-untyped-def]
    domain = {"id": "tud_1", "hostname": "app.example.com", "status": "pending", "records": []}
    rec = Recorder(
        json_response(201, domain),
        json_response(200, domain),
        json_response(200, domain),
        json_response(200, {"data": [domain], "next_cursor": None}),
        httpx.Response(204),
    )
    client = make_client(rec)
    client.tunnels.domains.add("tun_1", hostname="app.example.com", certificate_id="cert_1")
    client.tunnels.domains.update("tun_1", "tud_1", certificate_id="cert_2")
    client.tunnels.domains.verify("tun_1", "tud_1")
    client.tunnels.domains.list("tun_1")
    client.tunnels.domains.remove("tun_1", "tud_1")
    assert [(r.method, r.url.path) for r in rec.requests] == [
        ("POST", "/public/v1/tunnels/tun_1/domains"),
        ("PATCH", "/public/v1/tunnels/tun_1/domains/tud_1"),
        ("POST", "/public/v1/tunnels/tun_1/domains/tud_1/verify"),
        ("GET", "/public/v1/tunnels/tun_1/domains"),
        ("DELETE", "/public/v1/tunnels/tun_1/domains/tud_1"),
    ]
    assert body(rec.requests[0]) == {"hostname": "app.example.com", "certificate_id": "cert_1"}


def test_tunnel_domain_not_verified(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(409, "TUNNEL_DOMAIN_NOT_VERIFIED", "The records were not found yet."))
    with pytest.raises(pantech.ConflictError) as exc:
        make_client(rec).tunnels.domains.verify("tun_1", "tud_1")
    assert exc.value.code == "TUNNEL_DOMAIN_NOT_VERIFIED"


def test_tunnel_domain_verify_taken_elsewhere(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(409, "TUNNEL_DOMAIN_TAKEN", "The host name is verified on another tunnel."))
    with pytest.raises(pantech.ConflictError) as exc:
        make_client(rec).tunnels.domains.verify("tun_1", "tud_1")
    assert exc.value.code == "TUNNEL_DOMAIN_TAKEN"


def test_create_credential_hides_the_secret(make_client, caplog) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(201, credential()))
    with caplog.at_level(logging.DEBUG, logger="pantech"):
        created = make_client(rec).tunnels.credentials.create(name="laptop")
    assert created["secret"] == SECRET
    assert SECRET in created["login_command"]
    for text in (repr(created), str(created), f"{created}", caplog.text):
        assert SECRET not in text
    assert "<hidden>" in repr(created)
    assert json.loads(json.dumps(created))["secret"] == SECRET
    assert rec.requests[0].headers["Idempotency-Key"]
    assert body(rec.requests[0]) == {"name": "laptop"}


def test_create_credential_hides_an_enrollment_code(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(
            201,
            credential(
                status="pending_enrollment",
                secret=None,
                enrollment_code=CODE,
                login_command=f"pantech-tunnel login --code {CODE}",
            ),
        )
    )
    created = make_client(rec).tunnels.credentials.create(name="ci", enrollment=True)
    assert created["enrollment_code"] == CODE
    assert CODE not in repr(created)
    assert body(rec.requests[0]) == {"name": "ci", "enrollment": True}


def test_create_credential_is_never_retried(make_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(503, "SERVICE_UNAVAILABLE", "Try later."))
    with pytest.raises(pantech.InternalServerError):
        make_client(rec, max_retries=3).tunnels.credentials.create(name="laptop")
    assert len(rec.requests) == 1
    rec = Recorder(httpx.ConnectError("connection reset"))
    with pytest.raises(pantech.APIConnectionError):
        make_client(rec, max_retries=3).tunnels.credentials.create(name="laptop")
    assert len(rec.requests) == 1


def test_create_credential_replayed(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(409, "TUNNEL_CREDENTIAL_REPLAYED", "Revoke the one never received."))
    with pytest.raises(pantech.ConflictError) as exc:
        make_client(rec).tunnels.credentials.create(name="laptop")
    assert exc.value.code == "TUNNEL_CREDENTIAL_REPLAYED"
    assert SECRET not in str(exc.value)


def test_list_and_revoke_credentials(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"data": [{"id": "tuc_1", "name": "laptop", "status": "active"}], "next_cursor": None}),
        httpx.Response(204),
        problem(404, "TUNNEL_CREDENTIAL_NOT_FOUND", "No such credential."),
    )
    client = make_client(rec)
    assert client.tunnels.credentials.list()["data"][0]["id"] == "tuc_1"
    assert client.tunnels.credentials.revoke("tuc_1") is None
    assert (rec.requests[1].method, rec.requests[1].url.path) == ("DELETE", "/public/v1/tunnel-credentials/tuc_1")
    with pytest.raises(pantech.NotFoundError) as exc:
        client.tunnels.credentials.revoke("tuc_other_org")
    assert exc.value.code == "TUNNEL_CREDENTIAL_NOT_FOUND"


async def test_async_create_credential(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(201, credential()))
    created = await make_async_client(rec).tunnels.credentials.create(name="laptop")
    assert created["secret"] == SECRET
    assert SECRET not in repr(created)
