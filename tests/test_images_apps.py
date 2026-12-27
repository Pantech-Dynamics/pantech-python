from __future__ import annotations

import json
import logging
from typing import Any

import httpx
import pytest

import pantech

from .conftest import Recorder, json_response, problem

PASSWORD = "Xr7-very-secret-Pw"
USER_DATA = "#cloud-config\nruncmd:\n  - echo TOPSECRETTOKEN > /etc/app.env\n"


def body(request: httpx.Request) -> Any:
    return json.loads(request.content) if request.content else None


# Custom images


def test_custom_image_crud(make_client) -> None:  # type: ignore[no-untyped-def]
    accepted = {"operation_id": "op_1", "resource_id": "img_1", "status": "pending"}
    image = {"id": "img_1", "name": "web-golden", "visibility": "private", "status": "available"}
    rec = Recorder(
        json_response(202, accepted), json_response(200, image), json_response(200, image), json_response(202, accepted)
    )
    client = make_client(rec)
    assert client.catalog.create_image(name="web-golden", source={"instance_id": "vm_1"})["operation_id"] == "op_1"
    client.catalog.get_image("img_1")
    client.catalog.update_image("img_1", description="Ubuntu with nginx")
    client.catalog.delete_image("img_1")
    assert [(r.method, r.url.path) for r in rec.requests] == [
        ("POST", "/public/v1/images"),
        ("GET", "/public/v1/images/img_1"),
        ("PATCH", "/public/v1/images/img_1"),
        ("DELETE", "/public/v1/images/img_1"),
    ]
    assert body(rec.requests[0]) == {"name": "web-golden", "source": {"instance_id": "vm_1"}}
    assert body(rec.requests[2]) == {"description": "Ubuntu with nginx"}
    assert rec.requests[3].headers["Idempotency-Key"]


def test_delete_image_sends_the_callers_key(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(202, {"operation_id": "op_1"}))
    make_client(rec).catalog.delete_image("img_1", idempotency_key="delete-img_1")
    assert rec.requests[0].headers["Idempotency-Key"] == "delete-img_1"


def test_list_images_by_visibility(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"data": [], "next_cursor": None}))
    make_client(rec).catalog.list_images(visibility="private")
    assert rec.requests[0].url.params["visibility"] == "private"


@pytest.mark.parametrize(
    ("status", "code", "cls"),
    [
        (403, "CUSTOM_IMAGES_NOT_ENABLED", pantech.PermissionDeniedError),
        (409, "IMAGE_STILL_CREATING", pantech.ConflictError),
        (404, "IMAGE_NOT_FOUND", pantech.NotFoundError),
    ],
)
def test_custom_image_errors(make_client, status, code, cls) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(cls) as exc:
        make_client(Recorder(problem(status, code, "Refused."))).catalog.delete_image("img_1")
    assert exc.value.code == code
    assert code in pantech.IMAGE_ERROR_CODES


def test_instance_with_custom_image_and_user_data(make_client, caplog) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(202, {"order_id": "ord_1"}), json_response(202, {"operation_id": "op_1"}))
    client = make_client(rec)
    with caplog.at_level(logging.DEBUG, logger="pantech"):
        client.instances.create(
            name="web-1", plan_slug="s-2vcpu-4gb", image_id="img_1", ssh_key_id="key_1", user_data=USER_DATA
        )
        client.instances.rebuild("vm_1", image_id="img_1", user_data=USER_DATA)
    assert body(rec.requests[0])["user_data"] == USER_DATA
    assert body(rec.requests[0])["image_id"] == "img_1"
    assert body(rec.requests[1]) == {"image_id": "img_1", "user_data": USER_DATA}
    assert "TOPSECRETTOKEN" not in caplog.text


def test_user_data_refusal_never_echoes_the_script(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(422, "USER_DATA_TOO_LARGE", "user_data is larger than 64 KiB; send a smaller script."))
    with pytest.raises(pantech.ValidationError) as exc:
        make_client(rec).instances.create(name="web-1", plan_slug="s", image_slug="ubuntu-24-04", user_data=USER_DATA)
    assert exc.value.code == "USER_DATA_TOO_LARGE"
    assert exc.value.code in pantech.IMAGE_ERROR_CODES
    assert "TOPSECRETTOKEN" not in str(exc.value)
    assert "TOPSECRETTOKEN" not in repr(exc.value)


# One-click apps


def test_list_and_get_apps(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"data": [{"slug": "wordpress"}], "next_cursor": None}),
        json_response(200, {"slug": "wordpress"}),
    )
    client = make_client(rec)
    assert client.catalog.list_apps()["data"][0]["slug"] == "wordpress"
    assert client.catalog.get_app("wordpress")["slug"] == "wordpress"
    assert [r.url.path for r in rec.requests] == ["/public/v1/apps", "/public/v1/apps/wordpress"]


def test_apps_not_enabled(make_client) -> None:  # type: ignore[no-untyped-def]
    client = make_client(Recorder(problem(403, "APPS_NOT_ENABLED", "Off."), problem(404, "APP_NOT_FOUND", "None.")))
    with pytest.raises(pantech.PermissionDeniedError) as off:
        client.catalog.list_apps()
    assert off.value.code == "APPS_NOT_ENABLED"
    with pytest.raises(pantech.NotFoundError) as missing:
        client.catalog.get_app("nope")
    assert missing.value.code in pantech.APP_ERROR_CODES


def test_create_with_app_and_field_error(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        problem(
            422,
            "VALIDATION_FAILED",
            "One or more fields are invalid.",
            errors=[{"field": "plan_slug", "code": "APP_PLAN_TOO_SMALL", "message": "is smaller than this app needs"}],
        )
    )
    with pytest.raises(pantech.ValidationError) as exc:
        make_client(rec).instances.create(
            name="blog",
            plan_slug="s-1vcpu-1gb",
            ssh_key_id="key_1",
            app_slug="wordpress",
            app_settings={"admin_email": "owner@example.com", "domain": "blog.example.com"},
        )
    assert body(rec.requests[0])["app_slug"] == "wordpress"
    assert body(rec.requests[0])["app_settings"] == {"admin_email": "owner@example.com", "domain": "blog.example.com"}
    assert exc.value.errors[0]["code"] == "APP_PLAN_TOO_SMALL"
    assert exc.value.errors[0]["code"] in pantech.APP_ERROR_CODES


def test_instance_app_get_and_open_admin(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"instance_id": "vm_1", "app_slug": "wordpress", "admin_open": True}))
    client = make_client(rec)
    client.instances.app.get("vm_1")
    client.instances.app.open_admin("vm_1")
    assert [(r.method, r.url.path) for r in rec.requests] == [
        ("GET", "/public/v1/instances/vm_1/app"),
        ("POST", "/public/v1/instances/vm_1/app/open-admin"),
    ]
    assert rec.requests[1].headers["Idempotency-Key"]


def test_reveal_credentials_once_without_key_and_hidden(make_client, caplog) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"username": "admin", "password": PASSWORD, "url": "https://203.0.113.10/"}))
    with caplog.at_level(logging.DEBUG, logger="pantech"):
        creds = make_client(rec).instances.app.reveal_credentials("vm_1")
    assert creds["password"] == PASSWORD
    assert creds["username"] == "admin"
    for text in (repr(creds), str(creds), caplog.text):
        assert PASSWORD not in text
    assert (rec.requests[0].method, rec.requests[0].url.path) == ("POST", "/public/v1/instances/vm_1/app/credentials")
    assert "Idempotency-Key" not in rec.requests[0].headers


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_reveal_credentials_is_never_retried(make_client, status) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(status, "APPS_UNAVAILABLE", "Try later."))
    with pytest.raises(pantech.InternalServerError):
        make_client(rec, max_retries=3).instances.app.reveal_credentials("vm_1")
    assert len(rec.requests) == 1


def test_reveal_credentials_not_retried_after_a_dropped_connection(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(httpx.ReadError("connection reset"))
    with pytest.raises(pantech.APIConnectionError):
        make_client(rec, max_retries=3).instances.app.reveal_credentials("vm_1")
    assert len(rec.requests) == 1


def test_second_reveal_is_gone(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(410, "APP_CREDENTIALS_ALREADY_SHOWN", "The password was already shown."))
    with pytest.raises(pantech.GoneError) as exc:
        make_client(rec).instances.app.reveal_credentials("vm_1")
    assert exc.value.status == 410
    assert exc.value.code == "APP_CREDENTIALS_ALREADY_SHOWN"
    assert isinstance(exc.value, pantech.APIError)


def test_reveal_refused_for_ai_app_keys_and_missing_app(make_client) -> None:  # type: ignore[no-untyped-def]
    client = make_client(
        Recorder(
            problem(403, "APP_CREDENTIALS_NOT_FOR_AI_APPS", "Not for AI apps."),
            problem(404, "INSTANCE_APP_NOT_FOUND", "No app on this instance."),
        )
    )
    with pytest.raises(pantech.PermissionDeniedError) as denied:
        client.instances.app.reveal_credentials("vm_1")
    assert denied.value.code == "APP_CREDENTIALS_NOT_FOR_AI_APPS"
    with pytest.raises(pantech.NotFoundError) as none:
        client.instances.app.get("vm_1")
    assert none.value.code == "INSTANCE_APP_NOT_FOUND"


def test_open_admin_firewall_not_managed(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.ConflictError) as exc:
        make_client(Recorder(problem(409, "APP_FIREWALL_NOT_MANAGED", "Open it yourself."))).instances.app.open_admin(
            "vm_1"
        )
    assert exc.value.code == "APP_FIREWALL_NOT_MANAGED"


async def test_async_reveal_credentials(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"username": "admin", "password": PASSWORD, "url": "https://x/"}))
    creds = await make_async_client(rec).instances.app.reveal_credentials("vm_1")
    assert creds["password"] == PASSWORD
    assert PASSWORD not in repr(creds)
    assert "Idempotency-Key" not in rec.requests[0].headers


VPC_APP = {
    "instance_id": "vm_2",
    "app_slug": "wordpress",
    "firewall_managed": False,
    "subnet_id": "sub_1",
    "subnet_access": "not_configured",
    "required_subnet_rules": [
        {
            "number": 5000,
            "direction": "ingress",
            "protocol": "tcp",
            "port_start": 443,
            "port_end": 443,
            "source": "0.0.0.0/0",
            "action": "allow",
            "purpose": "Web",
            "present": False,
        }
    ],
    "added_subnet_rule_ids": [],
}


def test_vpc_app_lists_required_subnet_rules(make_client) -> None:  # type: ignore[no-untyped-def]
    app = make_client(Recorder(json_response(200, VPC_APP))).instances.app.get("vm_2")
    assert app["subnet_access"] == "not_configured"
    missing = [r for r in app["required_subnet_rules"] or [] if not r["present"]]
    assert [(r["port_start"], r["source"], r["number"]) for r in missing] == [(443, "0.0.0.0/0", 5000)]
    assert app["added_subnet_rule_ids"] == []


def test_add_subnet_rules_sends_the_acknowledgement(make_client) -> None:  # type: ignore[no-untyped-def]
    done = dict(VPC_APP, subnet_access="configured_by_customer", added_subnet_rule_ids=["fwr_9"])
    rec = Recorder(
        json_response(200, done),
        problem(
            422,
            "VALIDATION_FAILED",
            "Confirm the subnet-wide effect.",
            errors=[
                {"field": "acknowledge_subnet_wide", "code": "SUBNET_WIDE_ACKNOWLEDGEMENT_REQUIRED", "message": "?"}
            ],
        ),
    )
    client = make_client(rec)
    app = client.instances.app.add_subnet_rules("vm_2", acknowledge_subnet_wide=True)
    assert app["subnet_access"] == "configured_by_customer"
    assert app["added_subnet_rule_ids"] == ["fwr_9"]
    assert (rec.requests[0].method, rec.requests[0].url.path) == ("POST", "/public/v1/instances/vm_2/app/subnet-rules")
    assert body(rec.requests[0]) == {"acknowledge_subnet_wide": True}
    assert rec.requests[0].headers["Idempotency-Key"]
    # False is sent as written and refused by the API: nothing is assumed.
    with pytest.raises(pantech.ValidationError) as exc:
        client.instances.app.add_subnet_rules("vm_2", acknowledge_subnet_wide=False)
    assert body(rec.requests[1]) == {"acknowledge_subnet_wide": False}
    assert exc.value.errors[0]["code"] == "SUBNET_WIDE_ACKNOWLEDGEMENT_REQUIRED"
    assert exc.value.errors[0]["code"] in pantech.APP_ERROR_CODES


def test_add_subnet_rules_has_no_default_acknowledgement(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, VPC_APP))
    with pytest.raises(TypeError):
        make_client(rec).instances.app.add_subnet_rules("vm_2")  # type: ignore[call-arg]
    assert rec.requests == []


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (409, "APP_NOT_IN_VPC", pantech.ConflictError),
        (409, "APP_SERVER_NOT_ACTIVE", pantech.ConflictError),
        (409, "FIREWALL_RULES_NOT_SUPPORTED", pantech.ConflictError),
        (422, "RULE_NUMBER_TAKEN", pantech.ValidationError),
    ],
)
def test_add_subnet_rules_refusals(make_client, status, code, error) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(error) as exc:
        make_client(Recorder(problem(status, code, "Refused."))).instances.app.add_subnet_rules(
            "vm_2", acknowledge_subnet_wide=True
        )
    assert exc.value.code == code
    assert code in pantech.APP_ERROR_CODES


async def test_async_add_subnet_rules(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, dict(VPC_APP, subnet_access="configured_by_customer")))
    app = await make_async_client(rec).instances.app.add_subnet_rules("vm_2", acknowledge_subnet_wide=True)
    assert app["subnet_access"] == "configured_by_customer"
    assert body(rec.requests[0]) == {"acknowledge_subnet_wide": True}
