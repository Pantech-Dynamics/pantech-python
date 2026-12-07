from __future__ import annotations

import json
import re
from typing import Any, Dict, List

import httpx
import pytest

import pantech

from .conftest import Recorder, json_response, problem

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")

TEMPLATE: Dict[str, Any] = {
    "instances": {"all": False, "instance_ids": [], "tag_key": "env", "tag_value": "dev"},
    "schedule": {"stop_at": "19:00", "start_at": "07:30", "time_zone": "Africa/Lagos", "days": ["mon", "fri"]},
    "volumes": False,
    "snapshots": False,
}

GOAL: Dict[str, Any] = {
    "id": "goal_1",
    "name": "Dev VMs at night",
    "kind": "stop_on_schedule",
    "template": TEMPLATE,
    "approval_mode": "ask_every_change",
    "status": "active",
    "paused_reason": None,
    "paused_action": None,
    "created_by": "usr_1",
    "created_at": "2026-12-06T10:00:00Z",
    "updated_at": "2026-12-06T10:00:00Z",
    "version": 1,
}


def proposal(pid: str, **extra: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "id": pid,
        "goal_id": "goal_1",
        "change": "stop_instance",
        "resource": {"type": "instance", "id": "vm_1", "name": "dev-api"},
        "current": "running",
        "proposed": "stopped",
        "target_plan": None,
        "monthly_effect": {"amount_minor": -850000, "currency": "NGN"},
        "risk": "low",
        "state": "open",
        "approvable": True,
        "expires_at": "2026-12-07T19:00:00Z",
        "decided_by": None,
        "decided_at": None,
        "auto_approved": False,
        "operation_id": None,
        "failure_code": None,
        "created_at": "2026-12-06T19:00:00Z",
        "updated_at": "2026-12-06T19:00:00Z",
        "version": 1,
    }
    out.update(extra)
    return out


def body_of(request: httpx.Request) -> Any:
    return json.loads(request.content) if request.content else None


def route(request: httpx.Request) -> str:
    query = request.url.query.decode()
    return f"{request.method} {request.url.path}" + (f"?{query}" if query else "")


def test_list_goals(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"data": [GOAL], "next_cursor": None}))
    page = make_client(rec).goals.list()
    assert route(rec.requests[0]) == "GET /public/v1/goals"
    assert "idempotency-key" not in rec.requests[0].headers
    assert page["data"][0]["template"]["schedule"] is not None
    assert page["data"][0]["template"]["schedule"]["stop_at"] == "19:00"
    assert page["next_cursor"] is None


def test_create_goal_sends_an_idempotency_key(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(201, GOAL))
    template = {
        "instances": {"tag_key": "env", "tag_value": "dev"},
        "schedule": {"stop_at": "19:00", "start_at": "07:30"},
    }
    goal = make_client(rec).goals.create(name="Dev VMs at night", kind="stop_on_schedule", template=template)
    req = rec.requests[0]
    assert route(req) == "POST /public/v1/goals"
    assert body_of(req) == {"name": "Dev VMs at night", "kind": "stop_on_schedule", "template": template}
    assert UUID.match(req.headers["idempotency-key"])
    assert goal["id"] == "goal_1"


def test_create_goal_retry_reuses_the_key(make_client, sleeps: List[float]) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(503, "GOALS_UNAVAILABLE", "Try again later."), json_response(201, GOAL))
    make_client(rec).goals.create(name="n", kind="stop_idle", template={"instances": {"all": True}})
    assert len(rec.requests) == 2
    assert rec.requests[0].headers["idempotency-key"] == rec.requests[1].headers["idempotency-key"]


def test_create_goal_uses_the_callers_key(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(201, GOAL))
    make_client(rec).goals.create(
        name="n", kind="rightsize", template={"instances": {"all": True}}, idempotency_key="goal-rightsize-1"
    )
    assert rec.requests[0].headers["idempotency-key"] == "goal-rightsize-1"


def test_draft_goal_sends_no_idempotency_key(make_client, sleeps: List[float]) -> None:  # type: ignore[no-untyped-def]
    draft = {
        "name": "Dev VMs at night",
        "kind": "stop_on_schedule",
        "template": TEMPLATE,
        "approval_mode": "ask_every_change",
    }
    rec = Recorder(problem(503, "SERVICE_UNAVAILABLE", "Retry."), json_response(200, draft))
    d = make_client(rec).goals.draft(sentence="Stop my dev VMs at 7pm on weekdays")
    assert [route(r) for r in rec.requests] == ["POST /public/v1/goals/draft"] * 2
    assert body_of(rec.requests[0]) == {"sentence": "Stop my dev VMs at 7pm on weekdays"}
    assert all("idempotency-key" not in r.headers for r in rec.requests)
    assert d["approval_mode"] == "ask_every_change"


def test_draft_takes_no_idempotency_key_argument() -> None:
    client = pantech.Pantech(api_key="PAN_x")
    with pytest.raises(TypeError):
        client.goals.draft(sentence="x", idempotency_key="k")  # type: ignore[call-arg]


def test_get_update_delete_goal(make_client) -> None:  # type: ignore[no-untyped-def]
    paused = {**GOAL, "status": "paused", "paused_reason": "paused_by_member", "version": 2}

    def answer(request: httpx.Request) -> httpx.Response:
        if request.method == "DELETE":
            return httpx.Response(204)
        return json_response(200, paused if request.method == "PATCH" else GOAL)

    rec = Recorder(answer)
    client = make_client(rec)
    assert client.goals.get("goal_1")["status"] == "active"
    assert client.goals.update("goal_1", status="paused")["paused_reason"] == "paused_by_member"
    assert client.goals.delete("goal_1") is None
    assert [route(r) for r in rec.requests] == [
        "GET /public/v1/goals/goal_1",
        "PATCH /public/v1/goals/goal_1",
        "DELETE /public/v1/goals/goal_1",
    ]
    assert body_of(rec.requests[1]) == {"status": "paused"}
    assert UUID.match(rec.requests[1].headers["idempotency-key"])
    assert UUID.match(rec.requests[2].headers["idempotency-key"])


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (403, "GOAL_LIMIT_REACHED", pantech.PermissionDeniedError),
        (403, "GOAL_MODE_CREATOR_ONLY", pantech.PermissionDeniedError),
        (409, "GOAL_PAUSED_BY_PANTECH", pantech.ConflictError),
        (409, "IDEMPOTENCY_CONFLICT", pantech.ConflictError),
        (422, "VALIDATION_FAILED", pantech.ValidationError),
    ],
)
def test_goal_write_errors(make_client, status: int, code: str, error: type) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(error) as caught:
        make_client(Recorder(problem(status, code, "No."))).goals.update("goal_1", approval_mode="allow_all")
    assert caught.value.code == code
    assert code in pantech.GOAL_ERROR_CODES


def test_draft_errors(make_client) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(pantech.ValidationError) as invalid:
        make_client(Recorder(problem(422, "GOAL_DRAFT_INVALID", "Say it another way."))).goals.draft(sentence="?")
    assert invalid.value.code == "GOAL_DRAFT_INVALID"
    down = make_client(Recorder(problem(503, "GOAL_PLANNER_UNAVAILABLE", "Not now.")), max_retries=0)
    with pytest.raises(pantech.InternalServerError) as unavailable:
        down.goals.draft(sentence="stop idle VMs")
    assert unavailable.value.code == "GOAL_PLANNER_UNAVAILABLE"


def test_goal_error_codes() -> None:
    assert {
        "GOAL_LIMIT_REACHED",
        "GOAL_MODE_CREATOR_ONLY",
        "PROPOSAL_STALE",
        "PROPOSAL_EXPIRED",
        "PROPOSAL_ALREADY_DECIDED",
        "PROPOSAL_NOT_APPROVABLE",
        "GOAL_PAUSED_BY_PANTECH",
        "CONFLICT",
        "IDEMPOTENCY_CONFLICT",
        "VALIDATION_FAILED",
        "GOAL_DRAFT_INVALID",
        "GOAL_PLANNER_UNAVAILABLE",
        "GOALS_UNAVAILABLE",
    } == pantech.GOAL_ERROR_CODES


def test_list_proposals_with_cursor(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"data": [proposal("gprop_1")], "next_cursor": "c2"}))
    page = make_client(rec).goals.proposals.list("goal_1", limit=10, cursor="c1")
    assert route(rec.requests[0]) == "GET /public/v1/goals/goal_1/proposals?limit=10&cursor=c1"
    assert page["data"][0]["monthly_effect"] == {"amount_minor": -850000, "currency": "NGN"}
    assert page["next_cursor"] == "c2"


def test_list_all_proposals_follows_the_cursor(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, {"data": [proposal("gprop_1"), proposal("gprop_2")], "next_cursor": "c2"}),
        json_response(
            200, {"data": [proposal("gprop_3", change="new_instance", approvable=False)], "next_cursor": None}
        ),
    )
    ids = [p["id"] for p in make_client(rec).goals.proposals.list_all("goal_1")]
    assert ids == ["gprop_1", "gprop_2", "gprop_3"]
    assert rec.requests[1].url.params["cursor"] == "c2"


def test_approve_proposal(make_client) -> None:  # type: ignore[no-untyped-def]
    running = proposal("gprop_1", state="running", approvable=False, operation_id="op_1", version=2)
    rec = Recorder(json_response(200, running))
    p = make_client(rec).goals.proposals.approve("gprop_1", version=1)
    req = rec.requests[0]
    assert route(req) == "POST /public/v1/goal-proposals/gprop_1/approve"
    assert body_of(req) == {"version": 1}
    assert UUID.match(req.headers["idempotency-key"])
    assert (p["state"], p["operation_id"]) == ("running", "op_1")


def test_each_approval_gets_its_own_idempotency_key(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, proposal("gprop_1", state="running")))
    client = make_client(rec)
    client.goals.proposals.approve("gprop_1", version=1)
    client.goals.proposals.approve("gprop_1", version=2)
    keys = [r.headers["idempotency-key"] for r in rec.requests]
    assert all(UUID.match(k) for k in keys)
    assert keys[0] != keys[1]


def test_hidden_monthly_effect_stays_none(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, {"data": [proposal("gprop_1", monthly_effect=None)], "next_cursor": None}))
    page = make_client(rec).goals.proposals.list("goal_1")
    assert page["data"][0]["monthly_effect"] is None


def test_paused_by_pantech_goal_cannot_be_resumed(make_client) -> None:  # type: ignore[no-untyped-def]
    paused = {**GOAL, "status": "paused", "paused_reason": "paused_by_pantech", "version": 2}

    def answer(request: httpx.Request) -> httpx.Response:
        if request.method == "PATCH":
            return problem(409, "GOAL_PAUSED_BY_PANTECH", "Only Pantech support resumes it.")
        return json_response(200, paused)

    client = make_client(Recorder(answer))
    assert client.goals.get("goal_1")["paused_reason"] == "paused_by_pantech"
    with pytest.raises(pantech.ConflictError) as caught:
        client.goals.update("goal_1", status="active")
    assert caught.value.code == "GOAL_PAUSED_BY_PANTECH"


def test_reject_proposal(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, proposal("gprop_1", state="rejected", approvable=False)))
    p = make_client(rec).goals.proposals.reject("gprop_1")
    req = rec.requests[0]
    assert route(req) == "POST /public/v1/goal-proposals/gprop_1/reject"
    assert body_of(req) == {}
    assert UUID.match(req.headers["idempotency-key"])
    assert p["state"] == "rejected"


@pytest.mark.parametrize(
    "code",
    [
        "PROPOSAL_STALE",
        "PROPOSAL_EXPIRED",
        "PROPOSAL_ALREADY_DECIDED",
        "PROPOSAL_NOT_APPROVABLE",
        "GOAL_PAUSED_BY_PANTECH",
        "CONFLICT",
    ],
)
def test_approve_conflicts(make_client, code: str) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(409, code, "Cannot approve this proposal."))
    with pytest.raises(pantech.ConflictError) as caught:
        make_client(rec).goals.proposals.approve("gprop_1", version=1)
    assert caught.value.code == code
    assert code in pantech.GOAL_ERROR_CODES
    assert len(rec.requests) == 1


async def test_async_goals(make_async_client) -> None:  # type: ignore[no-untyped-def]
    draft = {"name": "n", "kind": "stop_idle", "template": TEMPLATE, "approval_mode": "ask_every_change"}

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/draft"):
            return json_response(200, draft)
        if request.url.path.endswith("/approve"):
            return json_response(200, proposal("gprop_1", state="running"))
        return json_response(200, {"data": [proposal("gprop_1")], "next_cursor": None})

    rec = Recorder(answer)
    client = make_async_client(rec)
    assert (await client.goals.draft(sentence="stop idle VMs"))["kind"] == "stop_idle"
    ids = [p["id"] async for p in client.goals.proposals.list_all("goal_1")]
    approved = await client.goals.proposals.approve("gprop_1", version=1)
    assert ids == ["gprop_1"]
    assert approved["state"] == "running"
    assert "idempotency-key" not in rec.requests[0].headers
    assert UUID.match(rec.requests[2].headers["idempotency-key"])


@pytest.mark.parametrize("bad", [".", ".."])
def test_dot_segment_ids_are_refused(make_client, bad: str) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, GOAL))
    client = make_client(rec)
    with pytest.raises(ValueError, match="not a valid id"):
        client.goals.get(bad)
    with pytest.raises(ValueError, match="not a valid id"):
        client.goals.delete(bad)
    with pytest.raises(ValueError, match="not a valid id"):
        client.goals.proposals.approve(bad, version=1)
    assert rec.requests == []


def test_draft_daily_bound_is_not_retried(make_client) -> None:  # type: ignore[no-untyped-def]
    draft = {"name": "n", "kind": "stop_idle", "template": TEMPLATE, "approval_mode": "ask_every_change"}
    rec = Recorder(
        problem(429, "RATE_LIMITED", "Too many goal drafts.", headers={"Retry-After": "3600"}),
        json_response(200, draft),
    )
    with pytest.raises(pantech.RateLimitError) as caught:
        make_client(rec).goals.draft(sentence="stop idle VMs")
    assert caught.value.code == "RATE_LIMITED"
    assert caught.value.retry_after == 3600
    assert len(rec.requests) == 1


def test_draft_short_wait_is_retried(make_client) -> None:  # type: ignore[no-untyped-def]
    draft = {"name": "n", "kind": "stop_idle", "template": TEMPLATE, "approval_mode": "ask_every_change"}
    rec = Recorder(
        problem(429, "RATE_LIMITED", "Too many goal drafts.", headers={"Retry-After": "0"}),
        json_response(200, draft),
    )
    assert make_client(rec).goals.draft(sentence="stop idle VMs")["kind"] == "stop_idle"
    assert len(rec.requests) == 2
    assert all("idempotency-key" not in r.headers for r in rec.requests)
