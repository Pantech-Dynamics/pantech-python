"""Draft a goal from a sentence, create it, and list what it proposes.

export PANTECH_API_KEY=PAN_...
python examples/goals.py "Stop my dev VMs at 7pm on weekdays and start them at 7:30"

With --approve it also approves every low-risk proposal that can be approved
now, and waits for its operation. The key's member needs goals:Create (and
goals:Approve with the change's own permission to approve).
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional

import pantech
from pantech.types import GoalProposalMonthlyEffect, GoalTemplate, GoalTemplateInput


def template_input(template: GoalTemplate) -> GoalTemplateInput:
    """A draft's template has every field, None where its kind takes none: send only the ones it sets."""
    out: GoalTemplateInput = {}
    instances = template["instances"]
    if instances is not None:
        if instances["tag_key"]:
            out["instances"] = {"tag_key": instances["tag_key"], "tag_value": instances["tag_value"] or ""}
        elif instances["all"]:
            out["instances"] = {"all": True}
        else:
            out["instances"] = {"instance_ids": instances["instance_ids"]}
    schedule = template["schedule"]
    if schedule is not None:
        out["schedule"] = {
            "stop_at": schedule["stop_at"],
            "start_at": schedule["start_at"],
            "time_zone": schedule["time_zone"],
            "days": schedule["days"],
        }
    if template["volumes"]:
        out["volumes"] = True
    if template["snapshots"]:
        out["snapshots"] = True
    return out


def money(effect: Optional[GoalProposalMonthlyEffect]) -> str:
    if effect is None:
        # It cannot be priced, or the key's member may not read billing: hidden, not zero.
        return "hidden"
    sign = "-" if effect["amount_minor"] < 0 else ""
    minor = abs(effect["amount_minor"])
    return f"{sign}{effect['currency']} {minor // 100}.{minor % 100:02d} a month"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sentence", help="what you want, in one sentence")
    parser.add_argument("--approve", action="store_true", help="approve low-risk proposals that can be approved now")
    args = parser.parse_args()

    with pantech.Pantech() as client:
        try:
            draft = client.goals.draft(sentence=args.sentence)
        except pantech.APIError as err:
            if err.code in ("GOAL_DRAFT_INVALID", "GOAL_PLANNER_UNAVAILABLE"):
                sys.exit(f"{err.detail} Choose a kind and fill in its fields with client.goals.create instead.")
            raise
        print(f"Draft: {draft['name']} ({draft['kind']})")

        goal = client.goals.create(name=draft["name"], kind=draft["kind"], template=template_input(draft["template"]))
        print(f"Created {goal['id']}; Pantech evaluates it every 15 minutes.")

        for p in client.goals.proposals.list_all(goal["id"]):
            effect = money(p["monthly_effect"])
            print(f"{p['state']:<8} {p['resource']['name']}: {p['current']} -> {p['proposed']}, {effect}, {p['risk']}")
            if not (args.approve and p["approvable"] and p["risk"] == "low"):
                continue
            try:
                approved = client.goals.proposals.approve(p["id"], version=p["version"])
            except pantech.ConflictError as err:
                if err.code == "PROPOSAL_STALE":
                    print("  changed since it was read; list the proposals again")
                    continue
                raise
            if approved["operation_id"]:
                client.operations.wait(approved["operation_id"])
            print(f"  approved: {approved['state']}")


if __name__ == "__main__":
    main()
