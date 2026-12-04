"""Print what each running instance costs, whether its plan fits, and what a
better-fitting plan would change on the bill. It only reads.

export PANTECH_API_KEY=PAN_...
python examples/right_size.py
"""

from __future__ import annotations

import sys

import pantech


def money(amount_minor: int, currency: str) -> str:
    return f"{currency} {amount_minor // 100}.{amount_minor % 100:02d}"


def main() -> None:
    with pantech.Pantech() as client:
        for vm in client.instances.list_all():
            if vm.get("observed_state") != "running":
                continue
            try:
                sizing = client.instances.get_sizing(vm["id"])
            except pantech.APIError as err:
                print(f"{vm['name']}: {err}", file=sys.stderr)
                continue
            price = money(**sizing["monthly_price"]) if sizing["monthly_price"] else "(no price)"
            print(f"{vm['name']:<24} {price} a month on {sizing['plan']['name']}: {sizing['reason']}")
            suggestion = sizing["suggestion"]
            if suggestion:
                how = "resize it" if suggestion["how"] == "resize" else "create a new instance and move to it"
                better = money(**suggestion["monthly_price"])
                print(f"{'':<24} {suggestion['plan']['name']} would cost {better} a month: {how}")


if __name__ == "__main__":
    main()
