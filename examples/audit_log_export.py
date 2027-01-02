"""Write the last 30 days of the audit log to a CSV file, then list the
refused sign-ins. It only reads. The audit log is part of Pantech Pro.

The API key's own access policy must name ``audit_logs:Read``: no wildcard
grants it, and a key with no policy cannot read the audit log.

export PANTECH_API_KEY=PAN_...
python examples/audit_log_export.py audit-log.csv
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone

import pantech


def main(path: str) -> None:
    since = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with pantech.Pantech() as client:
        try:
            pages = 0
            cursor = ""
            with open(path, "w", encoding="utf-8", newline="") as f:
                while True:
                    page = client.audit_log.export(from_=since, cursor=cursor or pantech.NOT_GIVEN)
                    text = page["csv"]
                    if pages:
                        # Every page starts with the header row: keep only the first.
                        text = text.split("\n", 1)[1] if "\n" in text else ""
                    f.write(text)
                    pages += 1
                    cursor = page["next_cursor"]
                    if not cursor:
                        break
            print(f"wrote {path}")
            for entry in client.audit_log.list_all(kind="sign_in", outcome="refused", from_=since):
                print(entry["occurred_at"], entry["summary"], entry["ip"] or "")
        except pantech.PaymentRequiredError as err:
            if err.code != pantech.PRO_REQUIRED:
                raise
            print(f"The audit log is part of Pantech Pro: {pantech.PRO_BILLING_URL}", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "audit-log.csv")
