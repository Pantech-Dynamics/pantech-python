"""Transport hardening: response size cap and redirects never followed."""

from __future__ import annotations

import gzip
import json
from typing import Iterator, List

import httpx
import pytest

import pantech

from .conftest import KEY, json_response

API = "https://api.test/public/v1"


class CountingStream(httpx.SyncByteStream, httpx.AsyncByteStream):
    """``chunks`` chunks of ``size`` bytes, counting how many were pulled."""

    def __init__(self, chunks: int, size: int) -> None:
        self.chunks, self.size, self.pulled = chunks, size, 0

    def __iter__(self) -> Iterator[bytes]:
        while self.pulled < self.chunks:
            self.pulled += 1
            yield b"a" * self.size

    async def __aiter__(self):  # type: ignore[no-untyped-def,override]
        while self.pulled < self.chunks:
            self.pulled += 1
            yield b"a" * self.size


def sync_client(handler, **kwargs) -> pantech.Pantech:  # type: ignore[no-untyped-def]
    return pantech.Pantech(
        api_key=KEY, base_url=API, http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kwargs
    )


def test_default_cap_is_32_mib() -> None:
    assert pantech.DEFAULT_MAX_RESPONSE_BYTES == 32 * 1024 * 1024
    assert pantech.Pantech(api_key=KEY).max_response_bytes == pantech.DEFAULT_MAX_RESPONSE_BYTES


@pytest.mark.parametrize("bad", [0, -1, 1.5, True, "1"])
def test_rejects_a_nonsensical_cap(bad: object) -> None:
    with pytest.raises(ValueError, match="max_response_bytes"):
        pantech.Pantech(api_key=KEY, max_response_bytes=bad)  # type: ignore[arg-type]


def test_stops_reading_a_body_past_the_cap() -> None:
    stream = CountingStream(1000, 1024)
    client = sync_client(lambda r: httpx.Response(200, stream=stream), max_response_bytes=10 * 1024)
    with pytest.raises(pantech.PantechError, match="larger than 10240 bytes"):
        client.instances.list()
    assert stream.pulled <= 11


def test_refuses_a_declared_length_over_the_cap_without_reading() -> None:
    stream = CountingStream(10, 1024)
    client = sync_client(lambda r: httpx.Response(200, stream=stream, headers={"Content-Length": str(64 << 20)}))
    with pytest.raises(pantech.PantechError, match="larger than 33554432 bytes"):
        client.instances.list()
    assert stream.pulled == 0


def test_caps_the_decoded_size_of_a_compressed_body() -> None:
    bomb = gzip.compress(b"a" * (1 << 20))
    client = sync_client(
        lambda r: httpx.Response(200, content=bomb, headers={"Content-Encoding": "gzip"}), max_response_bytes=64 * 1024
    )
    with pytest.raises(pantech.PantechError, match="larger than 65536 bytes"):
        client.instances.list()


def test_reads_a_compressed_body_under_the_cap() -> None:
    body = gzip.compress(json.dumps({"data": [{"slug": "lagos-1"}], "next_cursor": None}).encode())
    client = sync_client(
        lambda r: httpx.Response(
            200, content=body, headers={"Content-Encoding": "gzip", "Content-Type": "application/json"}
        )
    )
    assert client.request("GET", "/regions") == {"data": [{"slug": "lagos-1"}], "next_cursor": None}


def test_a_body_at_the_cap_is_read() -> None:
    payload = json.dumps({"data": "x" * 100}).encode()
    client = sync_client(lambda r: json_response(200, json.loads(payload)), max_response_bytes=len(payload))
    assert client.request("GET", "/x") == {"data": "x" * 100}


def test_a_huge_error_body_is_not_read_but_the_status_still_counts() -> None:
    stream = CountingStream(10_000, 1024)
    client = sync_client(lambda r: httpx.Response(404, stream=stream), max_retries=0)
    with pytest.raises(pantech.NotFoundError):
        client.instances.list()
    assert stream.pulled <= 1025


def test_a_redirect_to_another_host_is_never_followed() -> None:
    elsewhere: List[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host != "api.test":
            elsewhere.append(request)
            return json_response(200, {"data": []})
        return httpx.Response(302, headers={"Location": "https://attacker.test/steal"})

    # Even an http_client set to follow redirects does not.
    client = pantech.Pantech(
        api_key=KEY,
        base_url=API,
        http_client=httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True),
        max_retries=0,
    )
    for _ in range(2):
        with pytest.raises(pantech.APIError) as info:
            client.instances.list()
        assert info.value.status == 302
        assert "does not follow redirects" in info.value.detail
        assert KEY not in str(info.value)
    assert elsewhere == []


async def test_async_cap_and_redirects() -> None:
    stream = CountingStream(1000, 1024)
    big = pantech.AsyncPantech(
        api_key=KEY,
        base_url=API,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, stream=stream))),
        max_response_bytes=4096,
    )
    with pytest.raises(pantech.PantechError, match="larger than 4096 bytes"):
        await big.instances.list()
    assert stream.pulled <= 5

    elsewhere: List[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host != "api.test":
            elsewhere.append(request)
            return json_response(200, {})
        return httpx.Response(307, headers={"Location": "https://attacker.test/steal"})

    client = pantech.AsyncPantech(
        api_key=KEY,
        base_url=API,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True),
        max_retries=0,
    )
    with pytest.raises(pantech.APIError) as info:
        await client.instances.list()
    assert info.value.status == 307
    assert elsewhere == []
    payload = await pantech.AsyncPantech(
        api_key=KEY,
        base_url=API,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: json_response(200, {"ok": True}))),
    ).request("GET", "/x")
    assert payload == {"ok": True}
