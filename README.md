# Pantech Dynamics Python SDK

[![CI](https://github.com/Pantech-Dynamics/pantech-python/actions/workflows/ci.yml/badge.svg)](https://github.com/Pantech-Dynamics/pantech-python/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/pantech.svg)](https://pypi.org/project/pantech/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

The official Python library for the [Pantech Dynamics public API](https://docs.pantechdynamics.com/api):
instances, VPC networks, firewalls, public IPs, load balancers, volumes, snapshots, object storage,
managed databases, managed Kubernetes, SSH keys, webhooks, billing, usage, and moving from another cloud.

- Sync (`Pantech`) and asyncio (`AsyncPantech`) clients with the same methods
- Every operation in the public API, with typed keyword arguments and TypedDict results (not yet:
  agent sessions, which answer only AI apps connected through Pantech's MCP server, and functions,
  email, instance password reset and the database CA certificate, which `client.request` reaches)
- Automatic `Idempotency-Key`s, safe retries, cursor pagination, operation and order waiting
- Webhook signature verification
- One dependency: `httpx`. Python 3.10+.

Full documentation: https://docs.pantechdynamics.com/sdks/python

## Install

```sh
pip install pantech
```

## Quickstart

Create an API key in the console under **Organization › API keys**, then:

```sh
export PANTECH_API_KEY=PAN_...
```

```python
import pantech

with pantech.Pantech() as client:
    me = client.me.get()
    print("Organization", me["organization_id"])

    for instance in client.instances.list_all():
        print(instance["id"], instance["name"], instance["observed_state"])
```

### Create an instance and wait for it

```python
order = client.instances.create(
    name="web-1",
    plan_slug="starter",
    image_slug="ubuntu-24-04",
    ssh_key_id="sshk_...",
)
client.instances.wait_for_order(order["order_id"])  # raises OrderFailedError if it fails
instance = client.instances.get(order["instance_id"])
print(instance["public_ipv4"])
```

Most changes return `202 Accepted` with an operation. Wait for it:

```python
accepted = client.instances.stop("vm_...")
client.operations.wait(accepted["operation_id"], timeout=300)  # raises OperationFailedError on failure
```

### Async

```python
import asyncio
import pantech


async def main() -> None:
    async with pantech.AsyncPantech() as client:
        async for volume in client.volumes.list_all():
            print(volume["name"])


asyncio.run(main())
```

### Resources

Families are attributes of the client and nest where the API does:

```python
client.networks.create(name="prod", cidr="10.10.0.0/16")
client.networks.subnets.list("net_...")
client.networks.firewall_rules.create("snet_...", ...)
client.instances.dynamic_ip.set("vm_...", schedule="weekly")
client.public_ips.port_forwarding_rules.list("pip_...")
client.databases.snapshots.create("db_...", name="before-migration")
client.kubernetes.node_pools.scale("k8s_...", "k8spool_...", workers=3)
client.catalog.list_plans(placement="vpc")
client.buckets.objects.upload("bkt_...", key="hello.txt", body=b"hello", content_type="text/plain")
client.billing.receipts.get_pdf("rcpt_...")  # bytes
client.billing.focus.get(month="2026-11")  # FOCUS 1.2 rows; .csv("2026-11") for the CSV file
client.instances.get_access("vm_...")  # SSH and RDP sources of the last seven days
client.instances.get_sizing("vm_...")  # cost, usage and whether the plan fits
client.instances.get_activity("vm_...")  # what uses it right now
client.resource_map.get()  # every resource, what it cost this month, and how they connect
client.goals.proposals.list("goal_...")  # the changes a goal proposed
client.catalog.create_image(name="web-golden", source={"instance_id": "vm_..."})  # a custom image
client.catalog.list_apps()  # one-click apps for instances.create(app_slug=...)
client.catalog.get_rate_card()  # every price, in naira and US dollars
client.instances.app.get("vm_...")  # the one-click app on an instance
client.load_balancers.set_security("lb_...", waf={"mode": "detect"})  # WAF, rate limits, IP rules
client.tunnels.create(name="myapp")  # a public HTTPS address for a service on your machine
client.kubernetes.get_costs("k8s_...", group_by="workload")  # what the nodes cost, per workload
client.alerts.rules.create(type="risky_network")  # Pantech Pro: an alert rule
client.audit_log.list(kind="sign_in")  # Pantech Pro: the audit log
```

Arguments are keyword-only, except the ids in the path. Optional arguments you leave out are not
sent; passing `None` sends JSON `null`. Results are plain dicts typed with the TypedDicts in
`pantech.types`. `client.request("GET", "/me")` calls any route directly.

### Dynamic IP

`client.instances.dynamic_ip` manages a rotating public outbound address on a standard instance:
outbound traffic leaves from a dynamic IP that changes on your schedule (`every_12_hours`, `daily`,
`weekly`, or `monthly`), while inbound traffic continues to reach the instance's static address.

```python
# Enable Dynamic IP at creation time:
order = client.instances.create(
    name="worker-1",
    plan_slug="starter",
    image_slug="ubuntu-24-04",
    ssh_key_id="sshk_...",
    security_group_id="sg_...",
    address_rotation={"schedule": "weekly", "connections": "keep"},
)

# Or manage Dynamic IP on an existing instance:
client.instances.dynamic_ip.set("vm_...", schedule="daily", connections="move", on_demand=True)
ip = client.instances.dynamic_ip.get("vm_...")
print(ip["state"], ip["current_address"], ip["next_rotation_at"])

# Rotate immediately (requires on_demand=True; sent once and never retried after an error):
client.instances.dynamic_ip.rotate("vm_...")

# Turn off Dynamic IP and end its surcharge:
client.instances.dynamic_ip.disable("vm_...")
```

The image decides where an instance can have one: `dynamic_ip_zones` of `client.catalog.list_images()` lists the
zones, and `agent_zones` those where it can have the Pantech agent (`agent_enabled` at creation). Some
images take the agent but no dynamic IP.

### SSH and RDP access

`client.instances.get_access(instance_id)` says who connected to an instance's SSH (22) and RDP
(3389) ports over the last seven days: one row per source address and port, the most frequent
first, with a count, when it was first and last seen, and its country and network once location
data is available. It is recorded from connection metadata on the host: addresses, ports and
counts, never what a connection carried.

```python
access = client.instances.get_access("vm_...")
if access["available"]:
    for src in access["sources"]:
        print(src["service"], src["ip"], src["count"], src["last_seen"])
```

### Cost, size and activity

`client.instances.get_sizing(instance_id)` says what an instance costs a month and so far this
billing period (before VAT), how much of its plan it uses, and whether the plan is the right size.
`suggestion` is a plan that fits better, or `None`; nothing changes until you act on it yourself.
`not_enough_data` means it cannot be judged yet, for example in its first day; `idle` means it has
done almost nothing for a week (no plan is suggested, and nothing is ever stopped for you); `reason`
says why. `partner_recommendation` is true when a partner's recommendation produced or agreed with
the advice; the advice only ever names Pantech plans.

```python
sizing = client.instances.get_sizing("vm_...")
print(sizing["verdict"], sizing["reason"])
print(sizing["monthly_price"])  # {"amount_minor": ..., "currency": ...}, or None without a price
suggestion = sizing["suggestion"]
if suggestion and suggestion["how"] == "resize":
    print("resize to", suggestion["plan"]["name"], "for", suggestion["monthly_difference"]["amount_minor"], "more")
```

`client.instances.get_activity(instance_id)` says what uses it right now: CPU, memory, disk, network
and the busiest programs of the last half hour by name. Names come from inside the instance: show
them as text, never act on them. See `examples/right_size.py`, which goes through every instance.

```python
for program in client.instances.get_activity("vm_...")["programs"]:
    print(program["name"], program["cpu_percent"], program["memory_mb"])
```

### Resource map

`client.resource_map.get()` returns everything your organization runs on one map: `nodes`
(instances, volumes, networks, subnets, public IPs, load balancers, databases, buckets, Kubernetes
clusters and functions) with what each has cost this calendar month so far (`monthly_cost`, `None`
without `billing:Read`), and `edges` between them. An edge is `configured` (`attached_to`,
`in_subnet`, `in_network`, `ip_of`, `targets`, `database_network`) or `measured`: `traffic` between
two of your instances over the last 24 hours, with `bytes_from_to` and `bytes_to_from`. Kinds that
could not be read in time are named in `partial`; call again for the rest.

```python
graph = client.resource_map.get()
names = {node["id"]: node["name"] for node in graph["nodes"]}
for edge in graph["edges"]:
    if edge["kind"] == "traffic":
        print(names[edge["from"]], "->", names[edge["to"]], edge["bytes_from_to"], "bytes in 24 hours")
if graph["partial"]:
    print("not on the map yet:", ", ".join(graph["partial"]))
```

### Kubernetes cost insights

`client.kubernetes.get_costs(cluster_id, from_=..., to=..., group_by=...)` says what a cluster's
nodes cost over a window of days (`from_` and `to` are `YYYY-MM-DD` in UTC; `to` is not included;
at most 92 days) and how that splits between your namespaces or workloads (`group_by="workload"`),
capacity nobody used (`idle_minor`) and what runs the cluster itself (`shared_minor`). Amounts are
whole minor units of `currency`, excl. VAT (like every Pantech price, they are plus VAT), and `None`
when `priced` is false; `forecast` is this month's projection, or `None` before a first complete day.

```python
costs = client.kubernetes.get_costs("k8s_...", from_="2026-12-01", to="2027-01-01", group_by="workload")
if costs["priced"]:
    print(costs["total_minor"], costs["currency"], "excl. VAT")
    for item in costs["items"]:
        print(item["namespace"], item["workload"], item["cost_minor"])

recs = client.kubernetes.get_cost_recommendations("k8s_...")  # request changes and node pool advice
for workload in recs["workloads"]:
    print(workload["workload"], workload["container"], workload["resource"], workload["action"], workload["reason"])

client.kubernetes.get_cost_insights("k8s_...")["status"]["state"]  # collecting, waiting, off...
client.kubernetes.set_cost_insights("k8s_...", enabled=False)  # stop collecting; remove the add-on
```

Collection runs a read-only add-on in the cluster and is on until you turn it off. Nothing is
changed for you: apply a recommendation in your manifests.

### Monitoring and alerts

Alert rules and alerts are part of Pantech Pro: without it every call raises `PaymentRequiredError`
with `code == "PRO_REQUIRED"` (`pantech.PRO_REQUIRED`); Pantech Pro is on the console's Billing page
(`pantech.PRO_BILLING_URL`). There is one rule per type (`vm_burst`, `delete_burst`, `spend_spike`,
`sign_in_new_country`, `failed_sign_ins`, `api_key_new_location`, `team_change`, `risky_network`,
`high_egress`). `alerts.rules.list()` answers the rules and `alert_types`, the catalogue of types with
each parameter's default and range; a rule's `parameters` holds every one, defaults filled in.

While Pro's renewal is unpaid and in its grace days, the calls raise `PaymentRequiredError` with
`code == "PRO_RENEWAL_REQUIRED"` (`pantech.PRO_RENEWAL_REQUIRED`); rules keep watching and alerting
meanwhile. The error says when Pro lapses unless renewed (`err.grace_until`) and what it takes:
`err.amount_needed_minor`, `err.total_minor` (with VAT) and `err.credit_balance_minor`, in minor units
of `err.currency`. After Pro lapses, reading keeps working for the time Pro covered, and changes
raise `PRO_REQUIRED`.

```python
try:
    rule = client.alerts.rules.create(
        type="spend_spike",
        parameters={"multiplier_percent": 200, "daily_budget_minor": 5_000_000},
        channels={"email": True, "inbox": True, "webhook": True},
        cooldown_minutes=120,
    )
except pantech.PaymentRequiredError as err:
    if err.code == pantech.PRO_REQUIRED:
        print("Monitoring and alerts need Pantech Pro:", pantech.PRO_BILLING_URL)
    elif err.code == pantech.PRO_RENEWAL_REQUIRED:
        print(f"Renew Pantech Pro by {err.grace_until}: {err.total_minor} {err.currency} incl. VAT")
    raise

# parameters are merged, but channels are replaced as a whole: send every channel.
rule = client.alerts.rules.get(rule["id"])
channels = {**rule["channels"], "webhook": False}
client.alerts.rules.update(rule["id"], parameters={"multiplier_percent": 300}, channels=channels)

client.alerts.rules.test(rule["id"])  # sent once, never retried; one test a minute per rule
for alert in client.alerts.list_all():
    if alert["acknowledged_at"] is None:
        print(alert["severity"], alert["summary"], alert["suggested_action"])
        client.alerts.acknowledge(alert["id"])
```

A second rule of a type raises `ConflictError` (`ALERT_RULE_EXISTS`); a retried create (same
`Idempotency-Key`) returns the rule it created. Changing, deleting and testing a rule and
acknowledging an alert are not replayed by the API, so the SDK sends them once. A test sooner than a minute after the last raises `RateLimitError` with
`code == "ALERT_TEST_TOO_SOON"` at once; `err.retry_after` says how long to wait. Database alert
rules stay on each database (`client.databases.list_alerts(...)`).

### Audit log

The audit log is part of Pantech Pro too (`402 PRO_REQUIRED` without it, `PRO_RENEWAL_REQUIRED` while
a renewal is unpaid): members' sign-ins, their own account security changes (password, two-factor,
passkeys, recovery codes, email, sessions signed out) and every change made through the console and
the API, newest first. It holds up to 13 months, and only the time the organization had Pro. The key's member needs
`audit_logs:Read`, and the key's own access policy must name `audit_logs:Read` exactly: no wildcard
grants it, and a key with no policy cannot read the audit log.

```python
for entry in client.audit_log.list_all(kind="sign_in", outcome="refused", from_="2026-12-01T00:00:00Z"):
    print(entry["occurred_at"], entry["summary"], entry["ip"])

for entry in client.audit_log.list_all(kind="account_security", member_id="usr_..."):
    change = entry["account_security"] or {}
    print(entry["action"], change.get("factor_type"), "signed out" if change.get("sessions_revoked") else "")

# CSV, up to 5,000 rows a request; next_cursor is empty on the last page.
cursor, first = "", True
with open("audit-log.csv", "w", encoding="utf-8", newline="") as f:
    while True:
        page = client.audit_log.export(cursor=cursor or pantech.NOT_GIVEN)
        text = page["csv"]
        if not first:
            # Every page starts with the header row: write it once.
            text = text.split("\n", 1)[1] if "\n" in text else ""
        f.write(text)
        first = False
        cursor = page["next_cursor"]
        if not cursor:
            break
```

`audit_log.list` returns one page (`data` and `next_cursor`, which is `None` on the last page);
`list_all` follows it. Filters combine: `member_id`, `api_key_id`, `action` (exact or a prefix),
`resource_type`, `resource_id`, `outcome`, `kind` (`action`, `sign_in` or `account_security`), `from_`
(inclusive) and `to` (exclusive), as RFC 3339 times. `detail` is an object or `None`. Cells a spreadsheet would read as
a formula are prefixed with `'` in the CSV.

### Goals

Say what you want and Pantech proposes the changes: `stop_on_schedule`, `rightsize`, `stop_idle` or
`cleanup_storage`. Each proposal has its monthly effect and a risk, and nothing runs until a person
approves it, unless the goal's `approval_mode` (`ask_every_change`, `allow_low_risk`, `allow_all`)
lets it; a delete always needs a person. Every write except `goals.draft` sends an
`Idempotency-Key`, and its retries reuse it.

```python
# Draft from a sentence (creates nothing), then create it once it is right.
draft = client.goals.draft(sentence="Stop my dev VMs at 7pm on weekdays and start them at 7:30")
goal = client.goals.create(
    name=draft["name"],
    kind="stop_on_schedule",
    template={
        "instances": {"tag_key": "env", "tag_value": "dev"},
        "schedule": {
            "stop_at": "19:00",
            "start_at": "07:30",
            "time_zone": "Africa/Lagos",
            "days": ["mon", "tue", "wed", "thu", "fri"],
        },
    },
)

for p in client.goals.proposals.list_all(goal["id"]):
    if not p["approvable"]:
        continue
    # monthly_effect is None without billing:Read (or when it cannot be priced): show "hidden", not 0.
    effect = p["monthly_effect"]
    shown = f"{effect['amount_minor']} {effect['currency']}" if effect else "hidden"
    print(p["change"], p["resource"]["name"], p["current"], "->", p["proposed"], shown, p["risk"])
    approved = client.goals.proposals.approve(p["id"], version=p["version"])
    if approved["operation_id"]:
        client.operations.wait(approved["operation_id"])

client.goals.update(goal["id"], status="paused")
```

`client.goals.proposals.reject(proposal_id)` dismisses one. Members need `goals:Read`,
`goals:Create`, `goals:Update`, `goals:Delete` or `goals:Approve`, and approving also needs the
change's own permission on the resource (`instances:Stop`, `instances:Resize`, `volumes:Delete`…).
Goal errors are in `pantech.GoalErrorCode` / `pantech.GOAL_ERROR_CODES`: a proposal that cannot be
approved raises `ConflictError` with `PROPOSAL_STALE` (read the proposals again),
`PROPOSAL_EXPIRED`, `PROPOSAL_ALREADY_DECIDED`, `PROPOSAL_NOT_APPROVABLE`, `GOAL_PAUSED_BY_PANTECH`
(Pantech paused the goal; only Pantech support resumes it, and its proposals can still be rejected)
or `CONFLICT` (the proposal changed while its operation was asked for); also
`GOAL_LIMIT_REACHED` (20 goals), `GOAL_MODE_CREATOR_ONLY`, `GOAL_DRAFT_INVALID`,
`GOAL_PLANNER_UNAVAILABLE` (drafting only), `GOALS_UNAVAILABLE`, `IDEMPOTENCY_CONFLICT` and
`VALIDATION_FAILED`. An organization may draft 5 goals a minute and 100 a day: past that
`goals.draft` raises `RateLimitError` (`RATE_LIMITED`) with `retry_after`; a wait of up to a minute is
retried for you, a longer one is raised at once. A delete approved with an AI app's key also needs
its `delete` scope (`403 INSUFFICIENT_SCOPE`). See `examples/goals.py`.

### FOCUS cost export

`client.billing.focus.get(month=...)` returns a calendar month's billed charges as
[FinOps FOCUS 1.2](https://focus.finops.org) rows, and `client.billing.focus.csv(month)` the same
month as the CSV file any FOCUS-aware cost tool loads. Amounts are exactly what was billed, in
your billing currency, as decimal strings in the major unit (`"12.50"`).

```python
export = client.billing.focus.get(month="2026-11")
for row in export["rows"]:
    print(row.get("ChargeCategory"), row.get("BilledCost"), row.get("BillingCurrency"))
Path("pantech-focus-2026-11.csv").write_text(client.billing.focus.csv("2026-11"))
```

### Object storage

`client.object_storage` and `client.buckets` manage S3-compatible buckets, access keys, bucket
rules (CORS, lifecycle, tags, object lock), objects, and multipart uploads:

```python
bucket = client.buckets.create(name="app-assets", region="af-abj", versioning=True)

# Create an S3 access key (secret_access_key is returned once; repr/str show <hidden>):
key = client.object_storage.keys.create(name="ci-uploads", buckets=["app-assets"])
save_to_ci_secrets(key["access_key_id"], key["secret_access_key"])

# Upload and download objects directly through the API:
client.buckets.objects.upload(
    bucket["id"],
    key="reports/daily.csv",
    body=b"id,total\n1,42\n",
    content_type="text/csv",
)
raw: bytes = client.buckets.objects.download(bucket["id"], key="reports/daily.csv")

# Presigned URLs and object visibility:
signed = client.buckets.objects.presign_download(bucket["id"], key="reports/daily.csv", expires_in_seconds=600)
client.buckets.objects.set_visibility(bucket["id"], key="reports/daily.csv", public=True)

# Multipart upload for large objects:
mp = client.buckets.multipart.start(bucket["id"], key="backups/db.tar.gz", content_type="application/gzip")
part = client.buckets.multipart.upload_part(
    bucket["id"], key="backups/db.tar.gz", upload_id=mp["upload_id"], part_number=1, body=chunk
)
client.buckets.multipart.complete(
    bucket["id"],
    key="backups/db.tar.gz",
    upload_id=mp["upload_id"],
    parts=[{"part_number": 1, "etag": part["etag"]}],
)
```

Bucket configuration (`get_cors`/`set_cors`, `get_lifecycle`/`set_lifecycle`, `get_tags`/`set_tags`,
`get_object_lock`/`set_object_lock`, `encryption`, `get_stats`, `empty`), browser upload forms
(`buckets.objects.create_upload_form`), version restore (`buckets.objects.restore_version`),
multipart listing and batch signing (`buckets.multipart.list`, `sign_parts`), cross-organization
shares (`buckets.list_shared`, `buckets.shares`), event notifications (`buckets.notifications`),
custom domains (`buckets.domains`), and organization status/usage/settings
(`client.object_storage.get_status()`, `get_usage()`, `update_settings()`) are available on both
`Pantech` and `AsyncPantech`.

### Move from another cloud

`client.migrate` connects another cloud read-only, scans what runs there, and plans the move with a
price comparison and a Terraform export. Nothing is created on Pantech until you apply the
Terraform or start a copy. `client.migrate.providers.list()` names every cloud it can read and how:
AWS, Google Cloud, Azure and Huawei Cloud are `federated` (Pantech signs short-lived tokens your
cloud trusts, so no keys are shared); DigitalOcean, Hetzner, Linode, Vultr, Contabo and OpenStack
are read by the Pantech Migrate `agent`, which keeps your read-only token on your machine. Any
connection, federated ones included, can have one agent for the copy steps that read from inside
your network: server copies, database imports and Kubernetes moves.

```python
conn = client.migrate.connections.create(name="Production AWS")
print(conn["setup"]["quick_create_url"])  # create the stack in AWS, then send its RoleArn output
client.migrate.connections.update(conn["id"], role_arn="arn:aws:iam::...:role/...")
client.migrate.connections.wait(conn["id"])  # raises CloudFailedError if the role cannot be assumed

scan = client.migrate.scans.start(conn["id"])
scan = client.migrate.scans.wait(scan["id"])

plan = client.migrate.migrations.create(scan_id=scan["id"], name="Move to Pantech")
print(plan["estimate"]["pantech_monthly_minor"], plan["estimate"]["source_monthly_minor"])
for f in client.migrate.migrations.export_terraform(plan["id"])["files"]:
    print(f["name"])  # main.tf, variables.tf
```

`client.migrate.migrations.update_item(plan_id, key=..., excluded=True)` leaves an item out, or
changes its plan, size, address range or role, before you export. See
`examples/migrate_from_aws.py`.

A scan also reads each server's CPU, network and disk use from the source cloud's own monitoring
(`inventory["instances"][i]["usage"]`, `None` where the source did not report it) and, on AWS, the
account's crypto-mining, backdoor and trojan findings (`security_findings`). A plan's
`estimate["source_list_monthly_minor"]` prices the planned servers at their provider's public list
price, useful where the source's own bill cannot be read. It is given only where Pantech's estimate
for the same servers is lower; otherwise `source_list_hidden_reason` is `pantech_not_cheaper` (and
`None` when nothing was hidden). The source's own bill follows the same rule: when Pantech's estimate,
priced in the bill's currency, is not lower, `source_monthly_minor` is `None` and
`source_bill_hidden_reason` is `pantech_not_cheaper`, while `source_known`, `source_currency` and
`source_months` stay.

Pantech reviews every plan's scanned resources automatically. A plan whose `risk_level` is
`review` or `high` has `review_status` `pending` until Pantech has looked at it (`risk_reasons` say
why, in words safe to show); until then every move raises `ConflictError` with code
`MIGRATION_REVIEW_REQUIRED`, and `MIGRATION_REVIEW_REJECTED` if it was not approved. The plan's
creator is emailed the decision.

Pantech's AI planner proposes, item by item, which servers, databases and volumes to move, onto
which Pantech plan, in which wave, and which to leave behind, with a safety summary, risks,
questions to answer and the monthly saving. It reads only sizes, instance types, regions and
prices, and changes nothing until you apply the proposal:

```python
started = client.migrate.migrations.proposals.create(plan["id"])
proposal = client.migrate.migrations.proposals.wait(plan["id"], started["id"])  # usually under 90 s
if proposal["status"] == "proposed":
    client.migrate.migrations.proposals.apply(plan["id"], proposal["id"])  # sets plans, excludes the rest
elif proposal["status"] == "held":
    ...  # the plan needs Pantech's review first
```

A failed proposal raises `MigrationProposalFailedError` from `wait`. `MIGRATE_PLANNER_UNAVAILABLE`
(503) means the planner is not offered on this deployment: plan by hand with `update_item`.

Other clouds connect the same way. For Google Cloud, Azure and Huawei Cloud, run the script in
`conn["setup"]["template"]` and send what it prints with `update`; for an agent provider, enroll
the agent where it will run:

```python
gcp = client.migrate.connections.create(provider="gcp", name="Production GCP")
client.migrate.connections.update(
    gcp["id"],
    gcp={
        "project_number": "...",
        "pool_id": "...",
        "provider_id": "...",
        "service_account_email": "...",
        "project_ids": ["..."],
    },
)

hetzner = client.migrate.connections.create(provider="hetzner", name="Hetzner")
enrollment = client.migrate.connections.enroll_agent(hetzner["id"])  # shown once
print(enrollment["enroll_command"])
client.migrate.connections.wait(hetzner["id"])  # connected once the agent has enrolled
```

`enroll_agent` works on every connection and is sent once and never retried, since each call
issues a new code; `revoke_agent(connection_id)` ends the agent at once, and any server copy upload
it was running. A plan lists the people it found as items of
kind `user`; `client.migrate.migrations.send_invites(plan_id, keys=[...])` invites them with their
roles, and is safe to repeat.

Then move the data across. Each copy is free; what it creates bills as usual.

```python
# Buckets: choose them, deploy the copy role, then import.
client.migrate.copy_access.set(conn["id"], buckets=["assets"])  # returns the copy role template
client.migrate.copy_access.set(conn["id"], role_arn="arn:aws:iam::...:role/...")  # CopyRoleArn output
imp = client.migrate.bucket_imports.start(
    connection_id=conn["id"], source_bucket="assets", destination_bucket_name="assets"
)
client.migrate.bucket_imports.resync(imp["id"])  # copies only what changed

# Servers: copy the disks, copy what changed, then cut over to a new instance.
copy = client.migrate.server_copies.start(plan["id"], item_key="...", subnet_id="...")
client.migrate.server_copies.sync(copy["id"])
client.migrate.server_copies.cut_over(copy["id"])  # stop the application first

# Databases, through the Migrate agent: the source's credentials stay on it.
dbi = client.migrate.database_imports.start(
    plan["id"], item_key="...", destination_database_id="...", source_ref="prod-db", mode="replicate"
)
client.migrate.database_imports.cut_over(dbi["id"])  # stop writes to the source first

# Kubernetes: preview, apply, then cut over.
move = client.migrate.kubernetes_moves.start(plan["id"], item_key="...", cluster_id="...")
client.migrate.kubernetes_moves.preview(move["id"])
client.migrate.kubernetes_moves.apply(move["id"])
client.migrate.kubernetes_moves.cut_over(move["id"], source_writes_stopped=True)
manifests = client.migrate.kubernetes_moves.download_manifests(move["id"])  # YAML text, for GitOps
```

Each step is asynchronous: follow it with `get` (`bucket_imports.get`, `server_copies.get`,
`database_imports.get`, `kubernetes_moves.get`) until its `status` says it is ready for the next.
Windows servers are copied with the agent only, once Windows is enabled for your organization.
Every method is also on `AsyncPantech`.

### Certificates

`client.certificates` issues TLS certificates through a publicly trusted CA and renews them by
itself, or holds certificates you import, for Pantech load balancers and your own servers.

```python
cert = client.certificates.request(names=["example.com", "*.example.com"], exportable=True)
for v in cert["validations"]:
    if v["method"] == "cname":  # names outside your Pantech DNS zones: add this CNAME once
        print(v["cname_name"], "CNAME", v["cname_target"])
cert = client.certificates.wait(cert["id"])  # CertificateFailedError if it cannot be issued

exported = client.certificates.export(cert["id"])  # needs the delete scope; owners are emailed
write_key_file(exported["private_key_pem"])  # repr(exported) and logs show <hidden>
```

`client.certificates.import_(certificate_pem=..., private_key_pem=...)` imports one (`import` is a
Python keyword), `reimport` replaces it before it expires, `verify` re-checks CNAMEs now, and
`revoke` and `delete` retire it. The SDK never logs request or response bodies, so an imported key
is not logged either. See `examples/certificates.py`.

An appliance load balancer can end TLS with one: `client.load_balancers.create(...,
protocol="https", certificate_id=cert["id"], tls_policy="modern", redirect_http=True)`; renewals
reach it by themselves. VPC native load balancers pass TLS through as `tcp`, and a certificate in
use cannot be revoked or deleted (`CERTIFICATE_IN_USE`).

### Teams and access policies

`client.iam` controls who in your organization may do what. Policies are statements that allow or
deny actions (`instances:Stop`, `goals:Approve`, `dns:*`, `*:Read`) on resources (`*`, an id, or `name:staging-*`),
optionally only from some addresses or with MFA; attach them to members or teams. `pantech.iam`
builds statements and checks the API's limits before the call.

```python
from pantech import iam

team = client.iam.teams.create(name="Platform")
pol = client.iam.policies.create(
    name="staging-operators",
    statements=[
        iam.allow(
            ["instances:Read", "instances:Start", "instances:Stop"], ["name:staging-*"], source_ip=["102.89.0.0/16"]
        ),
        iam.deny(["*:Delete"]),
    ],
)
client.iam.policies.attachments.attach(pol["id"], principal_type="team", principal_id=team["id"])
client.iam.teams.members.add(team["id"], "usr_...")

sim = client.iam.simulate(user_id="usr_...", action="instances:Delete", resource="vm_...")
print(sim["allowed"], sim["decision"])  # False explicit_deny
```

`client.iam.policies.update(id, ..., if_match=pol["version"])` refuses a lost update.
`client.iam.actions.list()` is the action catalogue, `client.iam.effective_access(user_id)` what
applies to a member, `client.iam.settings` the organization's `member_baseline`, and
`iam.MANAGED_POLICY_IDS` Pantech's ready-made policies. See `examples/access_policies.py`.

An action with `named_only` in the catalogue (`audit_logs:Read`, `audit_logs:ManageStreaming`) is
granted only by a statement that names it exactly: `*` and `*:Read` do not, and an API key needs its
own policy to name it too. A deny still matches it by wildcard.

### Serverless functions

`client.functions` runs your code on each request to its own URL, on a schedule, or when invoked:

```python
fn = client.functions.create(name="hello", zone_id="af-abj-1", auth="public")
client.functions.deploy(
    fn["id"],
    runtime="python3.14",
    environment=[{"name": "TOKEN", "value": os.environ["TOKEN"], "secret": True}],
    source={
        "filename": "main.py",
        "content": "def handler(event, context):\n    return {'status': 200, 'body': 'hello'}\n",
    },
)
# Or a zip of a folder, with requirements.txt installed at build:
# client.functions.deploy_zip(fn["id"], {"runtime": "python3.14"}, Path("fn.zip").read_bytes())
# Runtimes: nodejs22, nodejs24, python3.12, python3.13, python3.14, bun1.3, go1.27,
# ruby3.3 and php8.4 (go1.25 still deploys but is deprecated). A zip's package.json, requirements.txt, go.mod, Gemfile or
# composer.json dependencies are installed at build.

result = client.functions.invoke(fn["id"], {"query": {"name": "Ada"}})
for call in client.functions.invocations.list_all(fn["id"], outcome="error"):
    print(call["request_id"], call["status"])
client.functions.schedules.create(fn["id"], expression="0 6 * * *", time_zone="Africa/Lagos")
```

Once `versions.list` shows the version `ready`, `fn["url"]` answers. See the
[guide](https://docs.pantechdynamics.com/compute/serverless-functions).

### Container registry

`client.registry` manages your private registry at `registry.pantechdynamics.com`: one namespace per
organization, repositories (private by default), their tags, and registry-only tokens for CI and
clusters. Push and pull with `docker`, logged in with an API key or a registry token.

```python
client.registry.namespace.set(name="acme")  # once; images are registry.pantechdynamics.com/acme/...
repo = client.registry.repositories.create(
    name="api/server", immutable_tags=True, retention={"keep_last": 50, "keep_pattern": "v*"}
)
for tag in client.registry.tags.list_all(repo["id"]):
    print(tag["name"], tag["digest"], tag["size_bytes"])

token = client.registry.tokens.create(name="github-actions", permission="push", repositories=["api/server"])
save_to_ci_secrets(token["secret"])  # shown only now (None on a replayed create); repr shows <hidden>
```

`docker login registry.pantechdynamics.com -u pantech -p <secret>` then works for that repository.
`registry.tokens.delete(token_id)` revokes one. See `examples/container_registry.py`.

### Custom images and first-boot scripts

A custom image is a copy of one of your servers' main disk that new instances can start from, so
every server of a fleet starts identical and ready instead of being set up by hand each time. Make
one from a **stopped** instance or from a snapshot of an instance's main disk:

```python
accepted = client.catalog.create_image(name="web-golden-2026-12", source={"instance_id": "vm_..."})
client.operations.wait(accepted["operation_id"])  # the image's status is then "available"
image = client.catalog.get_image(accepted["resource_id"])

order = client.instances.create(
    name="web-2",
    plan_slug="s-2vcpu-4gb",
    image_id=image["id"],  # instead of image_slug
    ssh_key_id="sshk_...",
    user_data="#cloud-config\npackages: [nginx]\n",  # optional first-boot script
)
client.instances.wait_for_order(order["order_id"])
```

Before imaging, remove secrets (API keys, private keys, `.env` files) and machine-specific files
from the server: everyone who can launch the image gets a copy of its disk.
`client.catalog.list_images(visibility="private")` lists only your images, and
`client.catalog.delete_image(image_id)` stops their billing.

`user_data` (on `instances.create` and `instances.rebuild`) runs once at first boot. Treat it as a
secret if it holds one: the API never shows it back (an instance only reports `user_data_present`),
the SDK never logs it, and a refusal (`USER_DATA_TOO_LARGE`, `USER_DATA_INVALID`…) says why, never
what the script held. Prefer fetching secrets at boot from your own secret store over writing them
into the script. Custom images need to be enabled for your organization
(`403 CUSTOM_IMAGES_NOT_ENABLED` until then); `pantech.IMAGE_ERROR_CODES` lists every code.

### One-click apps

Install ready-to-use software on a new instance at first boot: pick an app, then pass its `slug`
as `app_slug`.

```python
app = client.catalog.get_app("wordpress")
order = client.instances.create(
    name="blog",
    plan_slug=app["min_plan_slug"],
    ssh_key_id="sshk_...",
    app_slug=app["slug"],
    app_settings={"admin_email": "owner@example.com", "domain": "blog.example.com"},
)
instance_id = client.instances.wait_for_order(order["order_id"])["instance_id"]
installed = client.instances.app.get(instance_id)

if installed["password_available"]:
    # Returned once and deleted as it is returned: store it now.
    creds = client.instances.app.reveal_credentials(instance_id)
    save_to_password_manager(creds["username"], creds["password"])  # repr(creds) shows <hidden>
```

- **Preseeded apps** get an administrator password Pantech generates. `reveal_credentials` returns
  it **once**: a second call raises `GoneError` (`410 APP_CREDENTIALS_ALREADY_SHOWN`). It is sent
  without an `Idempotency-Key` and never retried, because there is no copy to replay. An AI app's
  key cannot call it.
- **First-visitor apps** make whoever opens them first the administrator, so their admin page
  answers only your address (`app_settings["admin_access_cidr"]`, or the address you call from)
  until you have made your account and call `client.instances.app.open_admin(instance_id)`.

App settings that do not fit raise `ValidationError` whose `errors` entry names the field and
code, for example `plan_slug` `APP_PLAN_TOO_SMALL`; `pantech.APP_ERROR_CODES` lists them all.

#### Apps in a VPC subnet

Outside a VPC the instance gets a firewall of its own that opens only the app's ports. In a VPC
subnet the firewall rules belong to the subnet, and **a subnet rule admits traffic to every server
in the subnet**, not only the app's. So Pantech never changes them by itself (`firewall_managed` is
`False`), and the app is not reachable from the internet until the rules exist, even with
`app_settings["public_ip"]`. `client.instances.app.get` lists what the app needs in
`required_subnet_rules` (each with `present` and a suggested free `number`), and `subnet_access` is
`configured_by_customer` once they are all in place.

Safest first: put the app in a subnet of its own; add narrower rules yourself with
`client.networks.firewall_rules.create`; or, once you have reviewed the rules and accept that they
also apply to the other servers in the subnet, let Pantech add exactly the missing ones:

```python
app = client.instances.app.get(instance_id)
for rule in app["required_subnet_rules"] or []:
    if not rule["present"]:
        print(f"will add: {rule['protocol']} {rule['port_start']}-{rule['port_end']} from {rule['source']}")
# Required keyword, never defaulted; anything but True raises ValidationError
# (422 SUBNET_WIDE_ACKNOWLEDGEMENT_REQUIRED).
app = client.instances.app.add_subnet_rules(instance_id, acknowledge_subnet_wide=True)
print(app["subnet_access"], app["added_subnet_rule_ids"])
```

Calling it again adds nothing; your own rules are never changed, and a deny rule of yours with a
lower number still takes precedence. The rules Pantech added are removed when the instance is
deleted. `409 APP_NOT_IN_VPC` means the instance is outside a VPC (its own firewall already opens
the ports); `422 RULE_NUMBER_TAKEN` means other rules took the suggested numbers at the same
moment: call again. Deleting such an instance with `public_ip` takes two steps:
`client.instances.delete` returns the operation that releases the static IP, and the instance
itself is deleted automatically about a minute later.

### Load balancer security

An `https` appliance load balancer can filter requests before they reach your servers: a web
application firewall (WAF), rate limits, IP allow and deny lists, country rules and trusted
proxies. `set_security` replaces the whole configuration, so send everything you want on:

```python
accepted = client.load_balancers.set_security(
    "lb_...",
    waf={"mode": "detect"},  # log first, then "block" once false positives are excluded
    rate_limits=[{"path_prefix": "/login", "requests": 10, "window_seconds": 60, "key": "ip", "action": "429"}],
    ip_deny=["198.51.100.0/24"],
    trusted_proxies={"preset": "cloudflare"},  # behind Cloudflare: read the visitor's real address
)
if accepted["operation_id"]:
    client.operations.wait(accepted["operation_id"])
for event in client.load_balancers.list_all_waf_events("lb_...", action="detected"):
    print(event["rule_id"], event["uri"])
```

Start the WAF in `detect` mode, read the events, add `waf["exclusions"]` for requests it wrongly
flags, then switch to `block`. The WAF and country rules are a paid add-on (see
`client.catalog.get_rate_card()`); rate limits, IP lists and trusted proxies are free. WAF events
hold your visitors' addresses and URLs, so reading them needs a `write` key and the
`load_balancers:ReadWafEvents` permission. `client.catalog.get_ip_preset("cloudflare")` shows the
ranges a preset stands for; Pantech keeps them current. `pantech.LOAD_BALANCER_ERROR_CODES` lists
every code.

### Pantech Tunnel

A tunnel gives a service on your own machine a public HTTPS address,
`https://<name>.pfargotunnel.com` or your own domain, without opening a port on your router or
firewall: the `pantech-tunnel` client connects out to Pantech and traffic comes back through it.

```python
tunnel = client.tunnels.create(name="myapp")
credential = client.tunnels.credentials.create(name="laptop")
save_to_secret_store(credential["secret"])  # shown only now; repr(credential) shows <hidden>
# On your machine, with the secret in PANTECH_TUNNEL_CREDENTIAL from your secret store
# (on standard input, so it stays out of shell history and the process list):
#   printf '%s' "$PANTECH_TUNNEL_CREDENTIAL" | pantech-tunnel login --credential -
#   pantech-tunnel http 3000 --name myapp      (tunnel["run_command"])

domain = client.tunnels.domains.add(tunnel["id"], hostname="app.example.com")
# Create the CNAME and TXT records in domain["records"], then:
client.tunnels.domains.verify(tunnel["id"], domain["id"])
```

A credential's `secret`, `enrollment_code` and `login_command` are returned once, never appear in
`repr()` or logs, and the create is never retried: the API refuses a replay with
`409 TUNNEL_CREDENTIAL_REPLAYED` rather than send a secret twice. If an answer is lost, list your
credentials and revoke the one you never received. `enrollment=True` gives a one-time login code,
valid 15 minutes, instead of a long-lived secret: the safer choice for a machine you set up by
hand. For a secret, `login_command` never contains it: it is the standard-input form above.
`domains.verify` raises `ConflictError` with `TUNNEL_DOMAIN_TAKEN` when the host name is verified
on another tunnel. Tunnels are a preview: `403 TUNNELS_NOT_ENABLED` until enabled for your organization. See
`pantech.TUNNEL_ERROR_CODES` and `examples/tunnel.py`.

### Managed Valkey

`client.databases.create(engine="valkey", ...)` creates a managed Valkey database (an in-memory
key-value store for caches, sessions and queues). Its `connection_uri` is
`rediss://<user>@<host>:<port>/0` (TLS only, password not included), and `eviction_policy`
decides what happens at the memory limit: `noeviction` (the default) keeps every key and refuses
writes, which queues need; `allkeys-lru` suits a cache. Change it later with
`client.databases.update(database_id, eviction_policy=...)`. SQL-only features raise
`ValidationError` with `ENGINE_FEATURE_UNSUPPORTED` on Valkey.

### DNS and domains

`client.dns` hosts zones on Pantech DNS, Pantech's own name servers, and `client.domains` buys,
transfers in and renews domains, paid from your credit. Each zone gets its own two name servers to
set at your registrar. Changes go live in the background: a record set is `pending` until it
answers, usually within a minute, and records added before the zone is `active` (delegated) stay
`pending` until it is. The first 5 zones are free; `client.dns.zones.quote()` gives the price of
the rest in your currency.

```python
zone = client.dns.zones.create(name="example.com")
zone = client.dns.zones.wait(zone["id"])  # until it has its name servers
print(zone["name_servers"])  # set these at your registrar

rec = client.dns.records.create(zone["id"], name="www", type="A", values=["203.0.113.10"], ttl=300)
client.dns.records.wait(zone["id"], rec["id"])  # raises DNSFailedError if the change fails

# Change it only if nobody else did since you read it (412 PreconditionFailedError otherwise).
client.dns.records.update(zone["id"], rec["id"], if_match=rec["version"], values=["203.0.113.11"])

client.dns.records.batch(
    zone["id"],
    changes=[
        {"action": "create", "record": {"name": "@", "type": "MX", "values": ["10 mail.example.com"]}},
        {"action": "delete", "record_id": "dnsr_..."},
    ],
)
print(client.dns.zones.export_zone_file(zone["id"]))  # BIND zone file, as text

found = client.domains.search(query="example")
result = client.domains.register(name="example.com", years=1, contact={...}, accept_terms=True)
try:
    client.domains.wait_for_order(result["order"]["id"])  # raises OrderFailedError (amount refunded)
except pantech.PaymentRequiredError as err:
    # Your credit does not cover it: the order waits for a payment until err.payment_expires_at.
    # In US dollars your saved card is charged the difference; in naira, add credit.
    if err.payment_url:  # only when the bank asks to confirm the payment
        send_user_to(err.payment_url)
    client.domains.wait_for_order(result["order"]["id"], wait_for_payment=True)
    # Or, after saving a new card or adding credit: client.domains.orders.retry_payment(result["order"]["id"])
```

Privacy (ID protection) is on by default. Where a TLD's `privacy_minor` is above 0 it is priced on
its own: it adds `privacy_minor` for each year to a registration, transfer or renewal placed with it
(the order's `privacy_minor` is that part); pass `privacy=False` to leave it out. Turn it off with
`client.domains.update(domain_id, privacy=False)` (free; not charged at the next renewal) and back on
with `client.domains.enable_privacy(domain_id)`, which places a `privacy` order for one year, paid
from your credit before privacy is turned on (`order` is `None` where it is free). `privacy_minor`
0 means privacy adds nothing: free, always on, or included in the price.

Prices are before VAT. A TLD whose offer has `privacy_always_on: true` (the `.ng` family) has
privacy protection that cannot be turned off: asking for `privacy=False` is a `422` naming field
`privacy` with code `PRIVACY_ALWAYS_ON`. `.ng` contacts need `state` and `postal_code`, and
`name.ng` registrants must be people (`type: "person"`). Pass `accept_terms=True` only once the
registrant has read and accepted the
[Domain Registration Agreement](https://pantechdynamics.com/legal/domain-registration).

`client.dns.zones.import_zone_file(zone_id, zone_file=..., replace=False)` loads a BIND file.
`client.domains` also has `list_tlds`, `check_transfer`, `transfer`, `update` (auto-renew, transfer
lock, privacy), `set_name_servers`, `get_contact`/`update_contact`, `renew`,
`request_auth_code`/`get_auth_code` and `orders` (`list`, `get`, `retry_payment`). The registrant contact is personal data: the SDK
never logs request or response bodies. See `examples/dns_and_domains.py`.

## Configuration

| Option | Environment | Default |
|---|---|---|
| `api_key` | `PANTECH_API_KEY` | (required) |
| `base_url` | `PANTECH_API_URL` | `https://api.pantechdynamics.com/public/v1` |
| `timeout` | | 60 s per attempt (10 s to connect); a number or an `httpx.Timeout` |
| `max_retries` | | 3 |
| `max_response_bytes` | | 32 MiB: the largest response read |
| `default_headers`, `user_agent`, `http_client` | | |

Every method also takes `timeout=`, `extra_headers=`, `extra_query=` and (with a body)
`extra_body=`. Writes take `idempotency_key=`.

The client never follows a redirect, even with an `http_client` set to: the API does not send any,
and following one could carry your request, and its API key, to another address. A `3xx` answer
raises `APIError` saying so; check that `base_url` is the API's own `https://…/public/v1` address.
A response body larger than `max_response_bytes` (after decompression) is abandoned as soon as it
passes the limit and raises `PantechError`, so a broken or hostile server cannot exhaust your memory.

## Retries and idempotency

Every POST, PUT, PATCH and DELETE gets a fresh UUIDv4 `Idempotency-Key`, and retries resend the
same key, so the API returns the first result instead of repeating the change. The API treats the
key as optional on a DELETE; the SDK still sends one, so a retried delete is answered from the
first attempt. `goals.draft` and `instances.app.reveal_credentials` are the exceptions: they take
no key. Connection errors,
timeouts, `429`, `500`, `502`, `503` and `504` are retried up to `max_retries` times with jittered
exponential backoff, or after the `Retry-After` the API sends.

A few writes are not replayed by the API, so the SDK sends them once and retries only a `429`:
creating and deleting SSH keys, opening a console, issuing a volume key credential, rotating an
instance's dynamic IP now (`client.instances.dynamic_ip.rotate(...)`), revoking the
calling key (`client.me.revoke()`), creating an object storage access key or a tunnel credential,
revealing a one-click app's password, emptying a bucket,
starting or completing a multipart upload, the webhook test, delete, secret rotation and
redelivery calls, and changing, deleting or testing an alert rule and acknowledging an alert
(`client.alerts.rules.update`, `delete` and `test`, `client.alerts.acknowledge`).

A `429` is retried after its `Retry-After`, except `ALERT_TEST_TOO_SOON` (one alert test a minute
per rule), which is raised at once as `RateLimitError`.

## Errors

```python
try:
    client.networks.subnets.get("snet_...")
except pantech.NotFoundError as err:
    print(err.detail, err.request_id)
except pantech.ValidationError as err:
    for field in err.errors:
        print(field["field"], field["code"], field["message"])
except pantech.APIError as err:
    print(err.status, err.code, err.detail)
```

`APIError` carries `status`, `code` (stable: branch on it), `title`, `detail` (safe to show),
`request_id` (quote it to support) and `errors`. Subclasses: `BadRequestError` (400),
`AuthenticationError` (401), `PaymentRequiredError` (402: not enough credit, `PRO_REQUIRED` or `PRO_RENEWAL_REQUIRED`), `PermissionDeniedError` (403),
`NotFoundError` (404), `ConflictError` (409), `GoneError` (410), `PreconditionFailedError` (412), `ValidationError`
(422), `RateLimitError` (429), `InternalServerError` (5xx). No answer at all is
`APIConnectionError` (or `APITimeoutError`). Waiting raises `OperationFailedError`,
`OrderFailedError`, `CloudFailedError`, `DNSFailedError`, `CertificateFailedError`,
`MigrationProposalFailedError` or `WaitTimeoutError`. All of them
are `PantechError`.

DNS and domain codes are typed: `pantech.DNSErrorCode` and `pantech.DomainErrorCode` are `Literal`s
of every code those endpoints answer with (`DNS_RECORD_EXISTS`, `VERSION_CONFLICT`,
`DOMAIN_NOT_AVAILABLE`…), and `pantech.DNS_ERROR_CODES` / `pantech.DOMAIN_ERROR_CODES` hold them
as sets; `pantech.RegistryErrorCode` and `pantech.REGISTRY_ERROR_CODES` do the same for the
container registry (`REGISTRY_NAMESPACE_NOT_SET`, `TAG_IMMUTABLE`, `REPOSITORY_LIMIT_REACHED`…), and
`pantech.IamErrorCode` / `pantech.IAM_ERROR_CODES` for access policies (`ACCESS_DENIED`,
`INVALID_POLICY`, `IAM_ADMIN_TARGET`…), and `pantech.CertificateErrorCode` /
`pantech.CERTIFICATE_ERROR_CODES` for certificates (`CERTIFICATE_IN_USE`,
`CERTIFICATE_NOT_EXPORTABLE`…), `pantech.MigrateErrorCode` / `pantech.MIGRATE_ERROR_CODES` for
Migrate's review gate and AI proposals (`MIGRATION_REVIEW_REQUIRED`, `MIGRATION_REVIEW_REJECTED`,
`MIGRATE_PLANNER_UNAVAILABLE`, `MIGRATION_PROPOSAL_HELD`…), and `pantech.BillingErrorCode` /
`pantech.BILLING_ERROR_CODES` for the FOCUS export (`INVALID_MONTH`…), and `pantech.GoalErrorCode` /
`pantech.GOAL_ERROR_CODES` for goals (`PROPOSAL_STALE`, `GOAL_LIMIT_REACHED`…). The same pairs
exist for custom images and `user_data` (`ImageErrorCode` / `IMAGE_ERROR_CODES`), one-click apps
(`AppErrorCode` / `APP_ERROR_CODES`), Pantech Tunnel (`TunnelErrorCode` / `TUNNEL_ERROR_CODES`),
load balancers and their security (`LoadBalancerErrorCode` / `LOAD_BALANCER_ERROR_CODES`),
engine-specific database refusals (`DatabaseEngineErrorCode` / `DATABASE_ENGINE_ERROR_CODES`),
prices (`PricingErrorCode` / `PRICING_ERROR_CODES`), monitoring and alerts (`AlertErrorCode` /
`ALERT_ERROR_CODES`), the audit log (`AuditLogErrorCode` / `AUDIT_LOG_ERROR_CODES`) and Kubernetes
cost insights (`KubernetesCostErrorCode` / `KUBERNETES_COST_ERROR_CODES`).

## Webhooks

```python
import pantech


def handle(headers, raw_body: bytes) -> None:
    pantech.verify_webhook(
        secret="whsec_...",
        header=headers.get("Pantech-Signature"),
        body=raw_body,  # the raw bytes, before JSON parsing
        tolerance=300,  # seconds; the default
    )  # raises WebhookVerificationError
```

The comparison is constant-time, and any of several `v1` signatures may match (there are two for
24 hours after a secret rotation). See `examples/webhook_server.py`.

Event types are `<resource>.<past tense>` (and `<resource>.<verb>_failed`);
`client.webhooks.list_event_types()` lists every one. Custom images publish `image.created`,
`image.create_failed`, `image.deleted` and `image.delete_failed`; Pantech Tunnel publishes
`tunnel.created`, `tunnel.deleted`, `tunnel.taken_down` (`data["reason"]` says why),
`tunnel.restored` and `tunnel.domain_verified`. Subscribe to `image.*` or `tunnel.*` for all of
them. An alert rule with `webhook` on sends `alert.fired` (with `test: true` for a test alert).

## Examples

- [`examples/create_instance.py`](examples/create_instance.py): order an instance and wait for it
- [`examples/async_list.py`](examples/async_list.py): concurrent listing with `AsyncPantech`
- [`examples/right_size.py`](examples/right_size.py): what each running instance costs and whether its plan fits
- [`examples/goals.py`](examples/goals.py): draft a goal from a sentence, create it, and list (or approve) its
  proposals
- [`examples/webhook_server.py`](examples/webhook_server.py): a verified webhook receiver on `http.server`
- [`examples/migrate_from_aws.py`](examples/migrate_from_aws.py): connect an AWS account, scan it, plan the move
  and write the Terraform
- [`examples/certificates.py`](examples/certificates.py): request a certificate, print any CNAMEs, wait for it
- [`examples/access_policies.py`](examples/access_policies.py): a team with a staging-only policy, checked with the
  simulator
- [`examples/container_registry.py`](examples/container_registry.py): a namespace, a repository with retention,
  and a push token for CI
- [`examples/dns_and_domains.py`](examples/dns_and_domains.py): host a zone, add records and wait for them, find a
  domain
- [`examples/tunnel.py`](examples/tunnel.py): a tunnel to a local port and a credential for the client
- [`examples/one_click_app.py`](examples/one_click_app.py): an instance with a one-click app, and its admin password
  stored the one time it is shown
- [`examples/load_balancer_security.py`](examples/load_balancer_security.py): a WAF in detect mode, a login rate
  limit and Cloudflare as a trusted proxy
- [`examples/audit_log_export.py`](examples/audit_log_export.py): the last 30 days of the audit log as one CSV
  file, and the refused sign-ins

## Development

```sh
python3 -m venv .venv && .venv/bin/pip install -e . pytest pytest-asyncio mypy ruff pyyaml types-PyYAML
.venv/bin/python scripts/sync_spec.py   # download the published spec into openapi/public-api.yaml
.venv/bin/python scripts/generate_types.py && .venv/bin/python scripts/generate_resources.py
.venv/bin/ruff check . && .venv/bin/mypy && .venv/bin/pytest -q
```

The SDK is generated from the published [OpenAPI spec](https://docs.pantechdynamics.com/openapi/public-api.yaml).
See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow and how releases are made. Report security
issues as described in [SECURITY.md](SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).
