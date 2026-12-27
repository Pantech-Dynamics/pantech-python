"""Generated database passwords, temporary login tokens and function keys never print."""

from __future__ import annotations

import json
import logging

import pytest

from .conftest import Recorder, json_response

PASSWORD = "Db-generated-Pw-7Kq2"
TOKEN = "pdt_temporary_login_token_value"
FN_KEY = "pfk_function_key_secret_value"


def _hidden(value: object, secret: str, log_text: str = "") -> None:
    for text in (repr(value), str(value), f"{value}", log_text):
        assert secret not in text
    assert "<hidden>" in repr(value)


def test_create_database_hides_the_generated_password(make_client, caplog) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(
            202,
            {
                "order_id": "ord_1",
                "database_id": "db_1",
                "admin_username": "dbadmin",
                "password_returned": True,
                "password": PASSWORD,
            },
        )
    )
    with caplog.at_level(logging.DEBUG, logger="pantech"):
        order = make_client(rec).databases.create(
            name="orders", engine="postgresql", version="17", plan_slug="db-s", zone_id="z1"
        )
    assert order["password"] == PASSWORD
    assert order["admin_username"] == "dbadmin"
    _hidden(order, PASSWORD, caplog.text)
    assert json.loads(json.dumps(order))["password"] == PASSWORD


def test_reset_password_and_replica_hide_the_password(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(202, {"operation_id": "op_1", "password_returned": True, "password": PASSWORD}))
    client = make_client(rec)
    reset = client.databases.reset_password("db_1")
    assert reset["password"] == PASSWORD
    _hidden(reset, PASSWORD)
    replica = client.databases.create_replica("db_1", name="r1")
    assert replica["password"] == PASSWORD
    _hidden(replica, PASSWORD)


def test_temporary_login_hides_the_token(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(
            200, {"login": "iam_app", "token": TOKEN, "database_user": "app", "expires_at": "2026-12-27T10:15:00Z"}
        )
    )
    login = make_client(rec).databases.create_temporary_login("db_1", database_user="app")
    assert login["token"] == TOKEN
    assert login["login"] == "iam_app"
    _hidden(login, TOKEN)


def test_function_key_hides_the_key(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(201, {"id": "fk_1", "name": "ci", "hint": "pfk_...alue", "key": FN_KEY}))
    created = make_client(rec).functions.keys.create("fn_1", name="ci")
    assert created["key"] == FN_KEY
    _hidden(created, FN_KEY)


@pytest.mark.asyncio
async def test_async_create_database_hides_the_generated_password(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(202, {"order_id": "ord_1", "password_returned": True, "password": PASSWORD}))
    order = await make_async_client(rec).databases.create(
        name="orders", engine="postgresql", version="17", plan_slug="db-s", zone_id="z1"
    )
    assert order["password"] == PASSWORD
    _hidden(order, PASSWORD)
