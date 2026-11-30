"""Serverless functions: the zip deploy (multipart, spec then code), invoke
(the event as the body, sent once) and the generated calls around them."""

from __future__ import annotations

import json
from email.parser import BytesParser
from email.policy import HTTP
from typing import Any, Dict, List

import httpx
import pytest

from pantech import AsyncPantech, Pantech
from pantech._resource import FUNCTION_ZIP_MAX_BYTES

DEPLOYMENT: Dict[str, Any] = {
    "operation_id": "op_1",
    "status": "submitting",
    "version": {"id": "fnv_1", "function_id": "fn_1", "number": 2, "state": "building"},
}


def _client(responses: List[httpx.Response], calls: List[httpx.Request]) -> Pantech:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return responses[len(calls) - 1]

    return Pantech(
        api_key="PAN_test",
        base_url="https://api.test/public/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def _parts(request: httpx.Request) -> List[tuple]:
    raw = b"Content-Type: " + request.headers["content-type"].encode() + b"\r\n\r\n" + request.content
    msg = BytesParser(policy=HTTP).parsebytes(raw)
    return [(p.get_param("name", header="content-disposition"), p.get_payload(decode=True)) for p in msg.iter_parts()]


def test_deploy_zip_is_multipart_spec_then_code() -> None:
    calls: List[httpx.Request] = []
    client = _client([httpx.Response(202, json=DEPLOYMENT)], calls)
    zip_bytes = b"PK\x03\x04 the zip"
    out = client.functions.deploy_zip("fn_1", {"runtime": "python3.13", "handler": "main.handler"}, zip_bytes)
    assert out["version"]["number"] == 2
    req = calls[0]
    assert req.method == "POST" and req.url.path == "/public/v1/functions/fn_1/deploy"
    assert req.headers["content-type"].startswith("multipart/form-data; boundary=")
    assert req.headers.get("idempotency-key")
    parts = _parts(req)
    assert [name for name, _ in parts] == ["spec", "code"]
    assert json.loads(parts[0][1]) == {"runtime": "python3.13", "handler": "main.handler"}
    assert parts[1][1] == zip_bytes


def test_deploy_zip_refuses_bad_zips_before_sending() -> None:
    calls: List[httpx.Request] = []
    client = _client([], calls)
    with pytest.raises(ValueError, match="25 MiB"):
        client.functions.deploy_zip("fn_1", {"runtime": "nodejs22"}, b"")
    with pytest.raises(ValueError, match="25 MiB"):
        client.functions.deploy_zip("fn_1", {"runtime": "nodejs22"}, b"x" * (FUNCTION_ZIP_MAX_BYTES + 1))
    assert calls == []


def test_invoke_sends_the_event_once() -> None:
    calls: List[httpx.Request] = []
    problem = {"type": "about:blank", "title": "Bad gateway", "status": 502, "code": "INTERNAL", "detail": "x"}
    client = _client([httpx.Response(502, json=problem), httpx.Response(502, json=problem)], calls)
    with pytest.raises(Exception):
        client.functions.invoke("fn_1", {"name": "Ada"})
    assert len(calls) == 1
    assert json.loads(calls[0].content) == {"name": "Ada"}
    assert calls[0].url.path == "/public/v1/functions/fn_1/invocations"


def test_deploy_inline_with_a_secret_and_schedules() -> None:
    calls: List[httpx.Request] = []
    client = _client(
        [httpx.Response(202, json=DEPLOYMENT), httpx.Response(200, json={"id": "fns_1", "state": "paused"})], calls
    )
    client.functions.deploy(
        "fn_1",
        runtime="nodejs22",
        environment=[{"name": "TOKEN", "value": "s3cret", "secret": True}],
        source={"filename": "index.mjs", "content": "export function handler() { return 1 }"},
    )
    assert json.loads(calls[0].content) == {
        "runtime": "nodejs22",
        "environment": [{"name": "TOKEN", "value": "s3cret", "secret": True}],
        "source": {"filename": "index.mjs", "content": "export function handler() { return 1 }"},
    }
    client.functions.schedules.update("fn_1", "fns_1", state="paused")
    assert calls[1].method == "PATCH" and json.loads(calls[1].content) == {"state": "paused"}


@pytest.mark.asyncio
async def test_async_deploy_zip() -> None:
    calls: List[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(202, json=DEPLOYMENT)

    client = AsyncPantech(
        api_key="PAN_test",
        base_url="https://api.test/public/v1",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    await client.functions.deploy_zip("fn_1", {"runtime": "nodejs22"}, b"PK\x03\x04")
    assert [name for name, _ in _parts(calls[0])] == ["spec", "code"]


ASYNC: Dict[str, Any] = {
    "id": "fna_1",
    "function_id": "fn_1",
    "status": "queued",
    "attempts": 0,
    "max_retries": 0,
    "max_event_age_seconds": 600,
    "last_outcome": None,
    "last_request_id": None,
    "created_at": "2026-11-29T09:00:00Z",
    "next_attempt_at": "2026-11-29T09:00:00Z",
    "finished_at": None,
}


def test_invoke_async_sends_event_options_and_idempotency_key() -> None:
    calls: List[httpx.Request] = []
    client = _client(
        [
            httpx.Response(202, json=ASYNC),
            httpx.Response(200, json=ASYNC),
            httpx.Response(200, json={"data": [ASYNC], "next_cursor": None}),
        ],
        calls,
    )
    a = client.functions.async_invocations.create("fn_1", {"order": 42}, max_retries=0, max_event_age_seconds=600)
    assert a["status"] == "queued"
    sent = calls[0]
    assert sent.method == "POST" and sent.url.path == "/public/v1/functions/fn_1/async-invocations"
    assert sent.url.params["max_retries"] == "0" and sent.url.params["max_event_age_seconds"] == "600"
    assert json.loads(sent.content) == {"order": 42}
    assert sent.headers.get("idempotency-key")
    client.functions.async_invocations.get("fn_1", "fna_1")
    assert calls[1].url.path == "/public/v1/functions/fn_1/async-invocations/fna_1"
    page = client.functions.async_invocations.list("fn_1", status="failed")
    assert len(page["data"]) == 1 and calls[2].url.params["status"] == "failed"


def test_settings_only_deploy_and_function_secrets() -> None:
    calls: List[httpx.Request] = []
    secrets = {"data": [{"name": "STRIPE_KEY", "digest": "ab", "updated_at": "2026-11-30T09:00:00Z"}]}
    client = _client(
        [
            httpx.Response(202, json=DEPLOYMENT),
            httpx.Response(200, json=secrets),
            httpx.Response(200, json=secrets),
            httpx.Response(204),
        ],
        calls,
    )
    client.functions.deploy(
        "fn_1",
        runtime="nodejs22",
        reuse_code=True,
        environment=[{"name": "TOKEN", "value": "", "secret": True, "keep": True}],
    )
    assert json.loads(calls[0].content) == {
        "runtime": "nodejs22",
        "reuse_code": True,
        "environment": [{"name": "TOKEN", "value": "", "secret": True, "keep": True}],
    }
    assert client.functions.secrets.list()["data"][0]["name"] == "STRIPE_KEY"
    client.functions.secrets.set(secrets=[{"name": "STRIPE_KEY", "value": "sk_live"}])
    sent = calls[2]
    assert sent.method == "PUT" and sent.url.path == "/public/v1/function-secrets"
    assert json.loads(sent.content) == {"secrets": [{"name": "STRIPE_KEY", "value": "sk_live"}]}
    assert sent.headers.get("idempotency-key")
    client.functions.secrets.delete("STRIPE_KEY")
    assert calls[3].method == "DELETE" and calls[3].url.path == "/public/v1/function-secrets/STRIPE_KEY"
