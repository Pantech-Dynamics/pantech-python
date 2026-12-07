from __future__ import annotations

from typing import Any, Dict

import httpx
import pytest

import pantech

from .conftest import Recorder, json_response, problem

PLAN: Dict[str, Any] = {
    "items": [
        {
            "item_key": "instance:us-east-1:i-1",
            "action": "move",
            "pantech_plan_slug": "s-2vcpu-4gb",
            "wave": 1,
            "downtime_note": "A few minutes at cut-over.",
            "monthly_saving_minor": 2150,
        },
        {
            "item_key": "instance:us-east-1:i-2",
            "action": "leave_behind",
            "pantech_plan_slug": None,
            "wave": 0,
            "downtime_note": "",
            "monthly_saving_minor": 900,
        },
    ],
    "safety_summary": "Two small servers.",
    "risks": ["One server has no recent backup."],
    "customer_questions": ["Is i-2 still used?"],
    "total_monthly_saving_minor": 3050,
    "currency": "USD",
}


def proposal(status: str, **extra: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "id": "mpr_1",
        "migration_id": "mig_1",
        "status": status,
        "failure_code": None,
        "model": "planner-1",
        "safety_level": "safe",
        "rounds": 3,
        "input_tokens": 1200,
        "output_tokens": 340,
        "proposal": None if status in ("running", "failed") else PLAN,
        "created_at": "2026-12-01T10:00:00Z",
        "completed_at": None,
        "applied_at": None,
    }
    out.update(extra)
    return out


FOCUS = {
    "month": "2026-11",
    "focus_version": "1.2",
    "columns": ["BilledCost", "BillingCurrency", "ChargeCategory"],
    "rows": [
        {"BilledCost": "12.50", "BillingCurrency": "USD", "ChargeCategory": "Usage"},
        {"BilledCost": "-2.00", "BillingCurrency": "USD", "ChargeCategory": "Credit"},
    ],
}
CSV = "BilledCost,BillingCurrency,ChargeCategory\n12.50,USD,Usage\n"


def csv_response(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        content=CSV.encode(),
        headers={
            "Content-Type": "text/csv; charset=utf-8",
            "Content-Disposition": 'attachment; filename="pantech-focus-2026-11.csv"',
        },
    )


# FOCUS billing export


def test_focus_get_returns_parsed_rows(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, FOCUS))
    out = make_client(rec).billing.focus.get(month="2026-11")
    req = rec.requests[0]
    assert (req.method, req.url.path) == ("GET", "/public/v1/billing/focus")
    assert req.url.params["month"] == "2026-11"
    assert req.headers["accept"] == "application/json"
    assert out["focus_version"] == "1.2"
    assert out["rows"][1]["ChargeCategory"] == "Credit"


def test_focus_csv_returns_the_raw_file(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(csv_response)
    out = make_client(rec).billing.focus.csv("2026-11")
    assert out == CSV
    req = rec.requests[0]
    assert req.headers["accept"] == "text/csv"
    assert req.url.params["format"] == "csv"
    assert req.url.params["month"] == "2026-11"


async def test_async_focus_csv(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(csv_response)
    assert await make_async_client(rec).billing.focus.csv("2026-11") == CSV


def test_focus_invalid_month(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(400, "INVALID_MONTH", "month must be YYYY-MM."))
    with pytest.raises(pantech.BadRequestError) as info:
        make_client(rec).billing.focus.get(month="2099-01")
    assert info.value.code == "INVALID_MONTH"
    assert info.value.code in pantech.BILLING_ERROR_CODES


# Instance access


def test_instance_access(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(
            200,
            {
                "window_days": 7,
                "available": True,
                "since": "2026-11-24T10:00:00Z",
                "until": "2026-12-01T10:00:00Z",
                "sources": [
                    {
                        "ip": "203.0.113.7",
                        "port": 22,
                        "service": "ssh",
                        "count": 41,
                        "first_seen": "2026-11-25T08:00:00Z",
                        "last_seen": "2026-12-01T09:00:00Z",
                        "country": "NG",
                        "network": "Example Net",
                    }
                ],
            },
        )
    )
    acc = make_client(rec).instances.get_access("vm_1")
    req = rec.requests[0]
    assert (req.method, req.url.path) == ("GET", "/public/v1/instances/vm_1/access")
    assert acc["available"] is True
    assert acc["sources"][0]["service"] == "ssh"
    assert acc["sources"][0]["count"] == 41


# AI migration proposals


def test_create_proposal_sends_an_idempotency_key(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(202, proposal("running")))
    p = make_client(rec).migrate.migrations.proposals.create("mig_1", idempotency_key="plan-1")
    assert p["status"] == "running"
    req = rec.requests[0]
    assert (req.method, req.url.path) == ("POST", "/public/v1/migrations/mig_1/proposals")
    assert req.headers["idempotency-key"] == "plan-1"


def test_list_proposals(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(
            200, {"data": [proposal("proposed"), proposal("failed", failure_code="time_limit")], "next_cursor": None}
        )
    )
    out = make_client(rec).migrate.migrations.proposals.list("mig_1")
    assert rec.requests[0].url.path == "/public/v1/migrations/mig_1/proposals"
    assert len(out["data"]) == 2
    assert out["data"][1]["failure_code"] == "time_limit"


def test_get_proposal(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, proposal("proposed")))
    p = make_client(rec).migrate.migrations.proposals.get("mig_1", "mpr_1")
    assert rec.requests[0].url.path == "/public/v1/migrations/mig_1/proposals/mpr_1"
    plan = p["proposal"]
    assert plan is not None
    assert plan["total_monthly_saving_minor"] == 3050
    assert plan["items"][0]["action"] == "move"
    assert plan["items"][1]["pantech_plan_slug"] is None


def test_apply_proposal(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, proposal("applied")))
    p = make_client(rec).migrate.migrations.proposals.apply("mig_1", "mpr_1")
    assert p["status"] == "applied"
    req = rec.requests[0]
    assert (req.method, req.url.path) == ("POST", "/public/v1/migrations/mig_1/proposals/mpr_1/apply")
    assert req.headers["idempotency-key"]


def test_apply_held_proposal_is_a_conflict(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(409, "MIGRATION_PROPOSAL_HELD", "The migration needs a review by Pantech first."))
    with pytest.raises(pantech.ConflictError) as info:
        make_client(rec).migrate.migrations.proposals.apply("mig_1", "mpr_1")
    assert info.value.code == "MIGRATION_PROPOSAL_HELD"
    assert info.value.code in pantech.MIGRATE_ERROR_CODES


def test_create_proposal_planner_unavailable(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(503, "MIGRATE_PLANNER_UNAVAILABLE", "Plan by hand, or try again later."))
    with pytest.raises(pantech.InternalServerError) as info:
        make_client(rec, max_retries=0).migrate.migrations.proposals.create("mig_1")
    assert info.value.code == "MIGRATE_PLANNER_UNAVAILABLE"


def test_wait_for_proposal(make_client, sleeps) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, proposal("running")),
        json_response(200, proposal("running")),
        json_response(200, proposal("proposed")),
    )
    p = make_client(rec).migrate.migrations.proposals.wait("mig_1", "mpr_1")
    assert p["status"] == "proposed"
    assert len(rec.requests) == 3
    assert sleeps == [3.0, 3.0]


def test_wait_for_proposal_returns_held(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, proposal("held")))
    assert make_client(rec).migrate.migrations.proposals.wait("mig_1", "mpr_1")["status"] == "held"


def test_wait_for_proposal_raises_on_failure(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(200, proposal("running")), json_response(200, proposal("failed", failure_code="round_limit"))
    )
    with pytest.raises(pantech.MigrationProposalFailedError) as info:
        make_client(rec).migrate.migrations.proposals.wait("mig_1", "mpr_1")
    assert info.value.code == "round_limit"
    assert info.value.proposal["id"] == "mpr_1"
    assert "round_limit" in str(info.value)


async def test_async_wait_for_proposal(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, proposal("running")), json_response(200, proposal("proposed")))
    p = await make_async_client(rec).migrate.migrations.proposals.wait("mig_1", "mpr_1")
    assert p["status"] == "proposed"


async def test_async_wait_for_proposal_raises_on_failure(make_async_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(json_response(200, proposal("failed", failure_code="interrupted")))
    with pytest.raises(pantech.MigrationProposalFailedError):
        await make_async_client(rec).migrate.migrations.proposals.wait("mig_1", "mpr_1")


# Review gate, list prices, usage and security findings


def test_migration_review_fields_and_list_price(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(
            200,
            {
                "id": "mig_1",
                "risk_level": "review",
                "risk_reasons": [
                    {"code": "gpu_instances", "message": "The plan includes GPU or accelerator servers.", "count": 2}
                ],
                "review_status": "pending",
                "estimate": {
                    "source_list_priced": True,
                    "source_list_monthly_minor": 6074,
                    "source_list_servers": 1,
                    "source_list_unpriced": 0,
                },
            },
        )
    )
    m = make_client(rec).migrate.migrations.get("mig_1")
    assert m["risk_level"] == "review"
    assert m["review_status"] == "pending"
    assert m["risk_reasons"][0]["code"] == "gpu_instances"
    assert m["estimate"] is not None
    assert m["estimate"]["source_list_monthly_minor"] == 6074
    assert "source_list_hidden_reason" not in m["estimate"]


def test_estimate_hidden_list_price(make_client) -> None:  # type: ignore[no-untyped-def]
    estimate = {
        "source_list_priced": False,
        "source_list_monthly_minor": None,
        "source_list_servers": 2,
        "source_list_unpriced": 0,
        "source_list_hidden_reason": "pantech_not_cheaper",
    }
    rec = Recorder(json_response(200, {"id": "mig_1", "estimate": estimate}))
    m = make_client(rec).migrate.migrations.get("mig_1")
    assert m["estimate"] is not None
    assert m["estimate"]["source_list_hidden_reason"] == "pantech_not_cheaper"
    assert m["estimate"]["source_list_monthly_minor"] is None


def test_estimate_hidden_source_bill(make_client) -> None:  # type: ignore[no-untyped-def]
    estimate = {
        "source_known": True,
        "source_monthly_minor": None,
        "source_currency": "USD",
        "source_months": 3,
        "source_bill_hidden_reason": "pantech_not_cheaper",
    }
    rec = Recorder(json_response(200, {"id": "mig_1", "estimate": estimate}))
    m = make_client(rec).migrate.migrations.get("mig_1")
    assert m["estimate"] is not None
    assert m["estimate"]["source_bill_hidden_reason"] == "pantech_not_cheaper"
    assert m["estimate"]["source_monthly_minor"] is None
    assert (m["estimate"]["source_known"], m["estimate"]["source_currency"]) == (True, "USD")


def test_move_under_review_is_a_conflict(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(problem(409, "MIGRATION_REVIEW_REQUIRED", "Pantech is reviewing the plan."))
    with pytest.raises(pantech.ConflictError) as info:
        make_client(rec).migrate.server_copies.start("mig_1", item_key="instance:us-east-1:i-1")
    assert info.value.code == "MIGRATION_REVIEW_REQUIRED"
    assert {"MIGRATION_REVIEW_REQUIRED", "MIGRATION_REVIEW_REJECTED", "MIGRATION_PROPOSAL_HELD"} <= (
        pantech.MIGRATE_ERROR_CODES
    )


def test_scan_usage_and_security_findings(make_client) -> None:  # type: ignore[no-untyped-def]
    rec = Recorder(
        json_response(
            200,
            {
                "id": "cs_1",
                "status": "succeeded",
                "security_findings": {
                    "source": "guardduty",
                    "findings": [{"type": "CryptoCurrency:EC2/BitcoinTool.B!DNS", "count": 4, "instances": 1}],
                },
                "inventory": {
                    "instances": [
                        {
                            "id": "i-1",
                            "usage": {
                                "window_days": 14,
                                "samples": 336,
                                "cpu_average_percent": 12.5,
                                "cpu_p95_percent": 41.25,
                                "network_out_bytes_per_day": 1073741824,
                                "network_in_bytes_per_day": None,
                                "disk_read_bytes_per_day": 2048,
                                "disk_write_bytes_per_day": 4096,
                                "source": "cloudwatch",
                            },
                        }
                    ]
                },
            },
        )
    )
    scan = make_client(rec).migrate.scans.get("cs_1", include="inventory")
    findings = scan["security_findings"]
    assert findings is not None
    assert findings["findings"][0]["count"] == 4
    usage = scan["inventory"]["instances"][0]["usage"]  # type: ignore[index]
    assert usage is not None
    assert usage["cpu_p95_percent"] == 41.25
    assert usage["network_in_bytes_per_day"] is None
