"""Turn on a load balancer's web application firewall in detect mode, rate limit the login page,
and trust Cloudflare's ranges for visitor addresses.

    export PANTECH_API_KEY=PAN_...
    python examples/load_balancer_security.py lb_...

Why detect first: the WAF logs what it would block without blocking it, so you can find false
positives in the WAF events and exclude them before switching to block mode. Reading WAF events
needs a write key and the load_balancers:ReadWafEvents permission, because they hold visitor
addresses and URLs.
"""

from __future__ import annotations

import argparse
import sys

import pantech


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("load_balancer_id", help="an https appliance load balancer, lb_...")
    args = parser.parse_args()

    with pantech.Pantech() as client:
        try:
            preset = client.catalog.get_ip_preset("cloudflare")
            print(f"Cloudflare preset: {len(preset['cidrs'])} ranges, updated {preset['updated_at']}")

            # The whole configuration: anything left out is switched off.
            accepted = client.load_balancers.set_security(
                args.load_balancer_id,
                waf={"mode": "detect", "paranoia": 1},
                rate_limits=[
                    {"path_prefix": "/login", "requests": 10, "window_seconds": 60, "key": "ip", "action": "429"}
                ],
                trusted_proxies={"preset": "cloudflare"},
            )
            if accepted["operation_id"]:
                client.operations.wait(accepted["operation_id"])
            print("Security settings applied.")

            for event in client.load_balancers.list_all_waf_events(args.load_balancer_id, limit=100):
                print(f"{event['rule_id']} {event['uri']}: {event['message']}")
        except pantech.APIError as err:
            print(f"{err.status} {err.code}: {err.detail}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
