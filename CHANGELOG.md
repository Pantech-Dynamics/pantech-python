# Changelog

All notable changes to the `pantech` package. The newest version heading
(`## X.Y.Z (YYYY-MM-DD)`) is released when it reaches `main`: see
`.github/workflows/release.yml`. Put work in progress under `## Unreleased`.

## 0.18.1 (2027-01-02)

- A 429 to a write the API does not replay (`alerts.rules.test`, `update`, `delete`, `alerts.acknowledge` and the
  rest of `NO_REPLAY`) whose body cannot be read, because the connection drops or it is over the size cap, is
  raised at once as a `RateLimitError` instead of retried: its code, which may be `ALERT_TEST_TOO_SOON`, cannot be
  checked. Replayed calls and readable 429s are retried as before. Both clients.
- A 429 whose problem `code` is not a string (`{"code": []}`) no longer raises `TypeError`: it is treated as an
  unknown code and retried. Both clients.
- The vendored spec is the one now published: retrying a successful `alerts.rules.create` with the same
  Idempotency-Key returns the rule (only a second create with another key answers `409 ALERT_RULE_EXISTS`),
  changing and testing a rule and acknowledging an alert describe their Idempotency-Key as not replayed,
  `channels` on an update is replaced as a whole, and an `ai_app` key without `delete` may delete an alert rule.
- README: the audit log CSV example writes the header once; the `pantech.iam` docstring points at
  `client.iam.actions.list()`.

## 0.18.0 (2027-01-02)

- Monitoring and alerts (Pantech Pro): `alerts.rules.list` (with `alert_types`, the catalogue of types and their
  parameters), `get`, `create`, `update`, `delete` and `test`; `alerts.list`, `list_all` and `acknowledge`.
  `alerts.rules.update` merges `parameters` but replaces `channels` as a whole, so send every channel. A retried
  `create` is answered from the first attempt; `update`, `delete`, `test` and `acknowledge` are not replayed by the
  API, so they are sent once and never retried after an error. A `429 ALERT_TEST_TOO_SOON` (one test a minute per
  rule) is raised at once as `RateLimitError` instead of being retried after its `Retry-After`.
- Audit log (Pantech Pro): `audit_log.list` (a page of `data` with `next_cursor`, `None` on the last page),
  `audit_log.list_all`, which follows it, and `audit_log.export`, which returns `{"csv": ..., "next_cursor": ...}`:
  the CSV text as sent and the `Pantech-Next-Cursor` header (`pantech.types.CSVPage`). Filters: `member_id`,
  `api_key_id`, `action`, `resource_type`, `resource_id`, `outcome`, `kind` (`action`, `sign_in` or
  `account_security`), `from_` (inclusive) and `to` (exclusive). Entries carry `account_security` (a member's own
  password, two-factor, passkey, recovery code, email and sign-out changes) and `detail` as an object or `None`.
- Kubernetes cost insights: `kubernetes.get_costs(cluster_id, from_=..., to=..., group_by=...)`,
  `kubernetes.get_cost_recommendations`, `kubernetes.get_cost_insights` and
  `kubernetes.set_cost_insights(cluster_id, enabled=...)`. Amounts are minor units excl. VAT, and `None` when
  unpriced.
- `PRO_REQUIRED` (a `402`, `PaymentRequiredError`) answers the Pantech Pro features when the organization does not
  have it (or, for changes, after it lapsed): `pantech.PRO_REQUIRED` and `pantech.PRO_BILLING_URL` (the console's
  Billing page). `PRO_RENEWAL_REQUIRED` (`pantech.PRO_RENEWAL_REQUIRED`) answers while Pro's renewal is unpaid and
  in its grace days; every `APIError` exposes the problem's `grace_until`, `amount_needed_minor`, `total_minor`
  (with VAT), `credit_balance_minor` and `currency` (`None` when absent). Typed codes with
  their sets: `AlertErrorCode` / `ALERT_ERROR_CODES` (with the `422` field codes), `AuditLogErrorCode` /
  `AUDIT_LOG_ERROR_CODES` and `KubernetesCostErrorCode` / `KUBERNETES_COST_ERROR_CODES`.
- IAM: `iam.actions.list()` entries carry `named_only`: an action such as `audit_logs:Read` is granted only by a
  statement that names it exactly, and an API key only when its own policy names it. New actions such as
  `alerts:Read`, `alerts:Manage`, `kubernetes:ReadCosts`, `kubernetes:ManageInsights`, `audit_logs:Read` and
  `audit_logs:ManageStreaming` can be named in statements.
- The vendored spec also lists `listInstancePublicIPs`, `addInstancePublicIPs` and `detachInstancePublicIPs`; they
  are not wrapped yet: call `client.request`.
- Functions: `runtime` accepts `"go1.27"` (Go 1.27); `"go1.25"` is deprecated but still deploys. `FunctionVersion` has `runtime_notice`, the API's notice on a version whose runtime is deprecated.

## 0.17.0 (2026-12-27)

### Security

- Security: response bodies are read as a stream and capped at `max_response_bytes` (default 32 MiB, as in the Go
  and JavaScript SDKs; measured after decompression): a larger one is abandoned once past the limit and raises
  `PantechError`. Error bodies are read up to 1 MiB. Redirects are never followed, even with an `http_client` set
  to follow them; a `3xx` raises `APIError` explaining why.

- Custom images: `catalog.get_image`, `catalog.create_image` (from a stopped instance or a snapshot of its main
  disk), `catalog.update_image` and `catalog.delete_image`; `catalog.list_images(visibility=...)` (`all`, `public`
  or `private`). `Image` carries `visibility`, `owner`, `status`, `size_bytes`, `min_disk_gb`, `description`, its
  source ids and `created_at`. `instances.create` and `instances.rebuild` take `image_id` (instead of `image_slug`)
  and an optional first-boot `user_data` script; `Instance` reports `custom_image_id` and `user_data_present` (the
  script is never shown back).
- One-click apps: `catalog.list_apps` and `catalog.get_app`; `instances.create` takes `app_slug` and
  `app_settings`; `instances.app.get`, `instances.app.open_admin` and `instances.app.reveal_credentials`. The admin
  password is returned once: the call sends no Idempotency-Key, is never retried, and `repr()` shows `<hidden>`.
- One-click apps in a VPC subnet: `instances.app.add_subnet_rules(instance_id, acknowledge_subnet_wide=True)` adds
  the subnet rules an app still needs, after you confirm that a subnet rule admits traffic to every server in the
  subnet (a required keyword, never defaulted); Pantech never changes subnet rules by itself. `InstanceApp` carries
  `subnet_id`, `subnet_access`, `required_subnet_rules` (`InstanceAppSubnetRule`) and `added_subnet_rule_ids`.
  `APP_ERROR_CODES` gains `SUBNET_WIDE_ACKNOWLEDGEMENT_REQUIRED`, `APP_NOT_IN_VPC`, `APP_SERVER_NOT_ACTIVE`,
  `FIREWALL_RULES_NOT_SUPPORTED` and `RULE_NUMBER_TAKEN`. The README explains the release-then-delete of a VPC app
  instance with a public IP.
- `tunnels.domains.verify` may raise `TUNNEL_DOMAIN_TAKEN`, and a secret credential's `login_command` never carries
  the secret (it stays hidden from `repr()` and logs).
- Pantech Tunnel: `tunnels.list`, `list_all`, `create`, `get`, `update`, `delete` and `get_summary`;
  `tunnels.domains.list`, `list_all`, `add`, `update`, `verify` and `remove`; `tunnels.credentials.list`,
  `list_all`, `create` (never retried; `secret`, `enrollment_code` and `login_command` are hidden from `repr()` and
  logs) and `revoke`.
- Load balancer security: `load_balancers.set_security` (WAF, rate limits, IP allow and deny lists, country
  rules, trusted proxies and managed source ranges), `load_balancers.list_waf_events` and `list_all_waf_events`;
  `catalog.get_ip_preset(name)`. `LoadBalancer` carries `appliance`, `security` and `waf_status`;
  `load_balancers.create` takes `security`; a security group rule takes `source_preset`.
- Managed Valkey: the `valkey` database engine, `eviction_policy` on create, update and the database, the
  database's `connection_uri`, and the engine catalogue's `eviction_policies` and `default_eviction_policy`.
- Pricing: `catalog.get_rate_card()`; `catalog.estimate_price` prices databases, Kubernetes clusters, load
  balancers, object storage, functions, DNS zones and public IPs, with `include_vat`, and answers `total_minor`,
  `vat` and `unpriced_lines`. `catalog.list_disk_offerings` and `quote_disk_offering` take `currency`; offerings
  carry `monthly_price_minor` and `price_per_gb_hour_micros`.
- IAM: `pol_pantech_tunnel_manager`, `pol_pantech_registry_admin` and `pol_pantech_webhook_manager` in
  `iam.MANAGED_POLICY_IDS`; `iam.actions.list()` entries carry `destructive`. New actions such as `images:Create`,
  `tunnels:ManageCredentials`, `load_balancers:UpdateSecurity`, `load_balancers:ReadWafEvents` and
  `instances:AppCredentials` can be named in statements.
- Errors: `GoneError` for `410` (`APP_CREDENTIALS_ALREADY_SHOWN`). Typed codes with their sets: `ImageErrorCode` /
  `IMAGE_ERROR_CODES`, `AppErrorCode` / `APP_ERROR_CODES`, `TunnelErrorCode` / `TUNNEL_ERROR_CODES`
  (`TUNNELS_NOT_ENABLED` while the preview is off), `LoadBalancerErrorCode` / `LOAD_BALANCER_ERROR_CODES` (including
  the per-field `INVALID_NAME`, `INVALID_ALGORITHM`, `INVALID_PORT`, `INVALID_CIDR`, `TOO_MANY_CIDRS` and
  `IPV6_NOT_SUPPORTED`), `DatabaseEngineErrorCode` / `DATABASE_ENGINE_ERROR_CODES` and `PricingErrorCode` /
  `PRICING_ERROR_CODES`.
- The API now treats `Idempotency-Key` as optional on a DELETE. The SDK keeps sending one, so a retried delete is
  still answered from the first attempt; nothing changes for callers.
- Generated docstrings of calls that return a secret say so, and say that the secret is hidden from `repr()`.
- Generated secrets in other responses are now hidden from `repr()`, `str()` and logs too: the admin `password`
  from `databases.create`, `databases.reset_password` and `databases.create_replica`, the `token` from
  `databases.create_temporary_login` and the `key` from `functions.keys.create`. `result["password"]` and
  `json.dumps(result)` still read it.
- Webhooks: the `image.*` and `tunnel.*` event types are documented in the README.
- `storage_tier` and `provisioned_iops` are removed from `databases.create` and the database types, and `provisioned_iops` from the engine catalogue's storage: the provisioned-IOPS storage tier is no longer offered.

## 0.16.0 (2026-12-21)

- Every managed database operation. On `databases`: `update` (deletion protection, tags, maintenance and backup
  windows, point-in-time restore, pooling, parameter group and the other settings), `reboot`, `resize`, `metrics`,
  `logs`, `insights`, `recommendations`, `list_maintenance` / `apply_maintenance`, alert rules (`list_alerts`,
  `put_alert`, `delete_alert`), logins and logical databases (`create_user`, `delete_user`,
  `create_logical_database`, `delete_logical_database`), `set_extensions`, read replicas and standby
  (`list_replicas`, `create_replica`, `promote`, `failover`), `set_pooling`, version upgrades and blue-green
  deployments (`upgrade`, `list_blue_green`, `create_blue_green`, `switchover_blue_green`, `cancel_blue_green`),
  15-minute logins (`create_temporary_login`, never retried), exports (`export`, `list_exports`) and private
  endpoints (`list_private_endpoints`, `create_private_endpoint`, `delete_private_endpoint`).
- `databases.parameter_groups` (`list`, `create`, `update`, `delete`) and `databases.encryption_keys` (`list`,
  `create`, `enable`, `disable`, `delete`).
- The `Database` and `CreateDatabaseRequest` types carry every database setting in the API.

## 0.15.0 (2026-12-16)

- Domain privacy priced on its own: TLD offers carry `privacy_minor` (privacy per year; 0 when it adds nothing),
  orders carry `privacy` and `privacy_minor` (the part of the amount for privacy), and the order kind `privacy`.
- `client.domains.enable_privacy(domain_id)` (`POST /domains/{domain_id}/privacy`): turns privacy on, placing a paid
  privacy order for one year where it costs money (`order` is `None` where it is free). Type `DomainPrivacyChange`.
- `DOMAIN_ERROR_CODES` gains `DOMAIN_PRIVACY_PAYMENT_REQUIRED` (turning privacy on through `update` where it is
  charged) and `DOMAIN_PRIVACY_NOT_SOLD`.

## 0.14.0 (2026-12-06)

- Goals: `client.goals.list()`, `create`, `draft` (one sentence into a goal to confirm; it creates nothing, sends no
  Idempotency-Key and takes no `idempotency_key`), `get`, `update` (pause, resume or change `approval_mode`) and
  `delete`; `client.goals.proposals.list(goal_id, limit=..., cursor=...)`, `list_all`, `approve(proposal_id,
  version=...)` and `reject(proposal_id)`. Types `Goal`, `GoalTemplate`, `GoalTemplateInput`, `GoalDraft`,
  `GoalProposal`, `GoalList`, `GoalProposalList` and the request bodies.
- `pantech.GoalErrorCode` / `GOAL_ERROR_CODES`: `GOAL_LIMIT_REACHED`, `GOAL_MODE_CREATOR_ONLY`, `PROPOSAL_STALE`,
  `PROPOSAL_EXPIRED`, `PROPOSAL_ALREADY_DECIDED`, `PROPOSAL_NOT_APPROVABLE`, `GOAL_PAUSED_BY_PANTECH`, `CONFLICT`,
  `IDEMPOTENCY_CONFLICT`, `VALIDATION_FAILED`, `GOAL_DRAFT_INVALID`, `GOAL_PLANNER_UNAVAILABLE` and `GOALS_UNAVAILABLE`.
  A goal Pantech paused has `paused_reason` `paused_by_pantech`; only Pantech support resumes it. A proposal's
  `monthly_effect` is `None` when the key's member may not read billing (`billing:Read`).
- `client.resource_map.get()`: every resource with what it has cost this month, and how they connect (`ResourceMap`,
  `ResourceMapNode`, `ResourceMapEdge`): configured links and measured traffic between your instances, with `partial`
  naming kinds that could not be read in time.
- Instance sizing carries `partner_recommendation`, true when a partner's recommendation produced or agreed with the
  advice, and `verdict` can be `idle`: the instance has done almost nothing for a week, and no plan is suggested.
- Migration estimates carry `source_list_hidden_reason`: `pantech_not_cheaper` when a list price was found but is not
  given because Pantech is not cheaper for the same servers, else `None`; and `source_bill_hidden_reason`:
  `pantech_not_cheaper` when the source's bill was read but is not given because Pantech is not cheaper in that bill's
  currency (then `source_monthly_minor` is `None`), else `None`.
- `client.request(..., send_idempotency_key=False)` sends a write without an Idempotency-Key.
- `client.goals.draft` is bounded per organization (5 a minute, 100 a day): `429 RATE_LIMITED`, a `RateLimitError`
  with `retry_after`. A 429 or 503 whose `Retry-After` is longer than a minute is no longer retried after a capped wait,
  which would only be refused again: the error is raised at once.
- A resource id of `.` or `..` raises `ValueError` before anything is sent: `quote()` leaves dots alone, and such a
  segment could be resolved to another route on the way.
- `examples/goals.py` drafts a goal, creates it and lists its proposals; `examples/migrate_from_aws.py` says when the
  list price or the source's bill is hidden. Access policies take the `goals:Read`, `goals:Create`, `goals:Update`, `goals:Delete` and
  `goals:Approve` actions.
- The vendored spec follows the current public API.

## 0.13.0 (2026-12-04)

- `client.instances.get_sizing(instance_id)`: what an instance costs a month and so far this billing period, how much of its
  plan it uses, whether the plan fits, and a better-fitting plan when there is one (`InstanceSizing`).
- `client.instances.get_activity(instance_id)`: what uses an instance now: CPU, memory, disk, network and the busiest
  programs by name (`InstanceActivity`).
- `examples/right_size.py` prints every running instance's cost and whether its plan fits.
- Images carry `dynamic_ip_zones`, the zones where an instance from the image can have a dynamic IP, beside
  `agent_zones`, those where it can have the Pantech agent. Fewer images offer a dynamic IP: Ubuntu 24.04 and 26.04,
  Debian 12, Rocky Linux 9 and, in some zones, Windows Server.
- Types follow the current public API spec.

## 0.12.0 (2026-12-01)

- AI migration proposals: `client.migrate.migrations.proposals.create(migration_id)`, `list`, `list_all`, `get`,
  `apply` and `wait(migration_id, proposal_id)`, which polls until the proposal is no longer `running` and raises the
  new `MigrationProposalFailedError` when it failed. Types `MigrationProposal`, `MigrationProposalPlan`,
  `MigrationProposalItem`.
- Migration review: plans carry `risk_level`, `risk_reasons` (`MigrationRiskReason`) and `review_status`; moves from a
  plan under review raise `ConflictError` with `MIGRATION_REVIEW_REQUIRED` or `MIGRATION_REVIEW_REJECTED`.
- Migration estimates carry `source_list_priced`, `source_list_monthly_minor`, `source_list_servers` and
  `source_list_unpriced`: the planned servers at their provider's public list price.
- Scans carry `security_findings` (`CloudSecurityFindings`) and each inventory server its `usage`
  (`CloudInstanceUsage`: CPU average and p95, network and disk bytes per day).
- `client.instances.get_access(instance_id)`: SSH and RDP sources of the last seven days (`InstanceAccess`).
- FOCUS billing export: `client.billing.focus.get(month=...)` (parsed rows, `FocusExport`) and
  `client.billing.focus.csv(month)` (the raw CSV).
- `pantech.MigrateErrorCode` / `MIGRATE_ERROR_CODES` (with `MIGRATE_PLANNER_UNAVAILABLE`, `MIGRATION_PROPOSAL_HELD` and
  the review codes) and `pantech.BillingErrorCode` / `BILLING_ERROR_CODES` (`INVALID_MONTH`, `INVALID_FORMAT`,
  `BILLING_UNAVAILABLE`).
- `examples/migrate_from_aws.py` prints the list price and review status, and `--propose` prints an AI proposal.
- The vendored spec follows the current public API.

## 0.11.0 (2026-11-30)

- Function secrets: `client.functions.secrets.list()`, `set(secrets=[{"name": ..., "value": ...}])` and
  `delete(name)` for `/function-secrets`. Every function of the organization gets them as environment variables,
  without a deploy; values are never returned.
- `client.functions.deploy(..., reuse_code=True)` without `source`: a new version on the serving code with new
  settings. An environment entry with `"keep": True` (and `"secret": True`, empty `"value"`) keeps a secret.
- Functions carry `default_url`; `url` is now the readable `https://<name>-<project code>.fn.pantechdynamics.com`.

## 0.10.0 (2026-11-29)

- Serverless functions, async invoke: `client.functions.async_invocations.create(function_id, event,
  max_retries=..., max_event_age_seconds=...)` hands a function an event to run later, retried with the
  same Idempotency-Key; `get`, `list` and `list_all` read invocations back.

## 0.9.0 (2026-11-29)

- Serverless functions: a deploy's `runtime` is typed with every runtime: `nodejs22`,
  `nodejs24`, `python3.12`, `python3.13`, `python3.14`, `bun1.3`, `go1.25`, `ruby3.3` and
  `php8.4`. Go handlers are `main.Name`, an exported
  `func(ctx context.Context, event json.RawMessage) (any, error)`.

## 0.8.0 (2026-11-29)

- Serverless functions: `client.functions` covers every functions operation of the public API.
  `list`, `create`, `get`, `update` and `delete`; `deploy` for one inline file and `deploy_zip`
  for a zip of a folder (multipart, dependencies installed at build), both with environment
  variables and secrets; `invoke(function_id, event)` (sent once, not retried);
  `versions.list` and `versions.activate`; `keys.list`, `keys.create` and `keys.revoke`;
  `invocations.list`, `invocations.list_all` and `invocations.get` for logs; `get_metrics`; and
  `schedules.list`, `create`, `update` (pause and resume) and `delete`. Sync and async.
- The resource generator takes a request body that is any JSON value, passed whole as `body`.
- `pantech.iam.MANAGED_POLICY_IDS` includes `pol_pantech_functions_admin`.
- Types follow the latest spec, including dynamic IP's `fallback_policy` and `paused`.

## 0.7.1 (2026-11-28)

- `pantech.iam.MANAGED_POLICY_IDS` includes Pantech's six new managed policies:
  `pol_pantech_compute_admin`, `pol_pantech_kubernetes_admin`, `pol_pantech_object_storage_admin`,
  `pol_pantech_email_manager`, `pol_pantech_certificate_manager` and `pol_pantech_migrate_manager`.

## 0.7.0 (2026-11-28)

FEATURES:

- Object storage parity (`client.object_storage` and `client.buckets`), sync and async:
  - Organization settings: `object_storage.update_settings(block_public_access=...)` (`PATCH /object-storage/settings`) and `block_public_access` on `object_storage.get_status()`.
  - Scoped S3 access keys: `permissions` (`read_only`, `read_write`, `write_only`), `prefixes`, and `expires_at` on `object_storage.keys.create` and `ObjectStorageKey`.
  - Bucket default server-side encryption: `encryption` (`none` or `sse_s3`) on `buckets.create`, `buckets.update`, and `Bucket`, plus `server_side_encryption` on object metadata.
  - Browser POST upload forms and version recovery: `buckets.objects.create_upload_form(...)` and `buckets.objects.restore_version(...)`.
  - Multipart management: `buckets.multipart.list(bucket_id)` and batch part signing via `buckets.multipart.sign_parts(...)`.
  - Cross-organization bucket sharing: `buckets.list_shared()` / `buckets.list_all_shared()`, and `buckets.shares` (`list`, `list_all`, `create`, `revoke`).
  - Bucket event notifications: `buckets.notifications` (`list`, `list_all`, `create`, `update`, `delete`) targeting webhooks or functions.
  - Bucket custom domains and static websites: `buckets.domains` (`list`, `list_all`, `create`, `update`, `delete`).

## 0.6.1 (2026-11-25)

- The vendored spec is the one now published, and the `openapi/pending` files it covers are gone;
  types and resources are regenerated from it. `client.migrate.connections.enroll_agent` and
  `revoke_agent` work on every connection: AWS, Google Cloud, Azure and Huawei Cloud connections can
  have an agent too, for server copies, database imports and Kubernetes moves (Pantech still scans
  those clouds itself), and enrollment no longer answers `409 CLOUD_CONNECTION_NOT_AGENT`. Their
  docstrings follow the published spec; revoking an agent also ends its server copy uploads.
- Operations in the published spec the SDK does not wrap yet (functions, email, instance password
  reset and the database CA certificate) are listed in `NOT_IN_SDK`; call them with
  `client.request`.

## 0.6.0 (2026-11-25)

FEATURES:

- Pantech Migrate reads every cloud it supports, not only AWS: `migrate.providers.list()` lists them and how each is read (`federated` for AWS, Google Cloud, Azure and Huawei Cloud; `agent` for DigitalOcean, Hetzner, Linode, Vultr, Contabo and OpenStack). `migrate.connections.create` takes `provider`, `update` takes `gcp`, `azure` or `huawei` federation details, connections and scans report `external_account_id`, connections their `agent` and the provider's `setup`, and scans their `provider` and `runner`. Sync and async.
- The Pantech Migrate agent: `migrate.connections.enroll_agent` (a one-time code, sent once and never retried, since each call issues a new one) and `migrate.connections.revoke_agent`.
- People: a scan's `users` say where each person comes from (`source`), their `access_level` and their `roles`, and `migrate.migrations.send_invites` invites a plan's `user` items with their roles. Plan item targets carry `image_slug` (Windows Server, on request) and `invite_id`.
- Buckets: `migrate.copy_access` (`get`, `set`) and `migrate.bucket_imports` (`list`, `list_all`, `start`, `get`, `cancel`, `resync` with optional `mirror_deletes`).
- Servers: `migrate.server_copies` (`start`, `get_template` for the AWS copy role, `list`, `list_all`, `get`, `sync`, `cut_over`, `cancel`).
- Databases: `migrate.database_imports` (`start`, `list`, `list_all`, `get`, `check_readiness`, `cut_over`, `cancel`, `revoke_access`).
- Kubernetes: `migrate.kubernetes_moves` (`start`, `list`, `list_all`, `get_source_access`, `get`, `preview`, `apply`, `sync_volumes`, `cut_over`, `cancel`, and `download_manifests`, which returns the YAML as a `str`). Scans report `kubernetes_clusters`, plans have `kubernetes_cluster` items, and `migrate.migrations.update_item` takes `allow_version_downgrade`.
- TypedDicts in `pantech.types` for every new schema, such as `CloudProvider`, `CloudAgentEnrollment`, `CopyAccess`, `BucketImport`, `ServerCopy`, `DatabaseImport`, `KubernetesMove` and `KubernetesMoveDetail`. A field named like a Python keyword (`pass` on `BucketImport` and `ServerCopy`) is read as `copy["pass"]`.
- `databases.get_snapshot_schedule` and `databases.set_snapshot_schedule`: automatic snapshots of a database's data disk, as for instances and volumes. Sync and async.

## 0.5.0 (2026-11-24)

FEATURES:

- Dynamic IP for instances: `instances.dynamic_ip` (`get`, `set`, `disable`, and non-replaying `rotate`), optional `address_rotation` on `instances.create`, and `DynamicIP`, `DynamicIPEvent`, and `PutDynamicIPRequest` aliases in `pantech.types`. Sync and async.
- Object storage (`client.object_storage` and `client.buckets`): `object_storage` (`get_status`, `get_usage`) and `object_storage.keys` (`list`, `create` with hidden `secret_access_key` in `repr()`/`str()`, `revoke`); `buckets` (`list`, `create`, `get`, `update`, `delete`, `get_stats`, `empty`, `get_cors`/`set_cors`, `get_lifecycle`/`set_lifecycle`, `get_tags`/`set_tags`, `get_object_lock`/`set_object_lock`); `buckets.objects` (`list`, `get_meta`, `download`, `presign_download`, `upload`, `presign_upload`, `create_folder`, `copy`, `delete`, `set_tags`, `set_lock`, `set_visibility`); and `buckets.multipart` (`start`, `sign_part`, `upload_part`, `complete`, `abort`). Sync and async.
- Raw binary request (`content=`) and `application/octet-stream` response support in `BaseClient`, `SyncAPIClient`, and `AsyncAPIClient`.

## 0.4.0 (2026-11-10)

FEATURES:

- `client.dns`, Pantech DNS on Pantech's own name servers (two per zone): `dns.zones` (`list`, `create`, `get`, `update`, `delete`, `verify`, `export_zone_file` returning the BIND zone file as text, `import_zone_file`) and `dns.records` (`list`, `create`, `get`, `update` and `delete` with `if_match=` for the record's `version`, `batch` for up to 1000 changes at once). Sync and async.
- `client.domains`: `list_tlds`, `search`, `check_transfer`, `list`, `get`, `register`, `transfer`, `update` (auto-renew, transfer lock, privacy), `set_name_servers`, `get_contact`, `update_contact`, `renew`, `request_auth_code`, `get_auth_code`, and `domains.orders` (`list`, `get`). Sync and async.
- `dns.zones.wait(zone_id)` (until the zone has its name servers) and `dns.records.wait(zone_id, record_id)` (until the record set answers), which raise the new `DNSFailedError` when the zone or change fails, and `domains.wait_for_order(order_id)`, which raises `OrderFailedError` with the order's `failure_code`.
- `PreconditionFailedError` for `412` (`VERSION_CONFLICT`), and `DNSErrorCode`, `DomainErrorCode`, `DNS_ERROR_CODES` and `DOMAIN_ERROR_CODES` for every DNS and domain problem code.
- `examples/dns_and_domains.py`.
- `client.registry`, the private container registry: `registry.namespace` (`get`, `set`), `registry.repositories` (`list`, `list_all`, `create`, `get`, `update` for visibility, tag immutability and retention, `delete`), `registry.tags` (`list`, `list_all`, `get`, `delete`) and `registry.tokens` (`list`, `list_all`, `create`, `delete`). Sync and async. The token `create` returns its `secret` in a dict whose `repr()` and `str()` show `<hidden>`.
- `RegistryErrorCode` and `REGISTRY_ERROR_CODES` for every registry problem code.
- `examples/container_registry.py`.
- `client.iam`, teams and access policies: `iam.actions.list`, `iam.settings` (`get`, `update`), `iam.teams` (`list`, `list_all`, `create`, `get`, `update`, `delete`) with `iam.teams.members` (`list`, `list_all`, `add`, `remove`), `iam.policies` (`list`, `list_all`, `create`, `get`, `update` with `if_match=`, `delete`) with `iam.policies.attachments` (`list`, `attach`, `detach`), `iam.effective_access(user_id)` and `iam.simulate(...)`. Sync and async.
- `pantech.iam.allow(...)`, `pantech.iam.deny(...)` and `pantech.iam.statement(...)`, which build typed policy statements and check the API's limits first, and `pantech.iam.MANAGED_POLICY_IDS`.
- `IamErrorCode` and `IAM_ERROR_CODES` for every access policy problem code.
- `examples/access_policies.py`.
- `iam.members.list` / `list_all`: the organization's members with their teams and policy counts.
- `client.certificates`, Certificate Manager: `list`, `list_all`, `request`, `import_`, `get`, `update`, `verify`, `reimport`, `export`, `revoke`, `delete`, and `wait(certificate_id)` until it is issued, which raises the new `CertificateFailedError`. Sync and async. `export` returns the private key in a dict whose `repr()` and `str()` show `<hidden>`.
- `CertificateErrorCode` and `CERTIFICATE_ERROR_CODES` for every certificate problem code.
- `examples/certificates.py`.
- `dns.zones.quote()`: the free zone allowance and the monthly price of each further zone.
- `domains.wait_for_order(...)` raises `PaymentRequiredError` with `payment_url`, `payment_expires_at` and `order` when an order is `awaiting_payment` (your credit does not cover it), instead of waiting silently; `wait_for_payment=True` keeps waiting while the user pays. Domain orders carry `payment_url` and `payment_expires_at`; TLD offers and search results carry `privacy_always_on`.
- `domains.orders.retry_payment(order_id)` (`POST /domain-orders/{order_id}/retry-payment`): an order waiting in `awaiting_payment` tries its payment again at once and waits another hour; it never charges twice. Sync and async. A `409` `DOMAIN_ORDER_NOT_AWAITING_PAYMENT` (in `DOMAIN_ERROR_CODES`) when the order is not waiting for a payment. `payment_url` is now set only when the bank asks the customer to confirm a saved-card payment in US dollars, so `PaymentRequiredError.payment_url` can be None.
- HTTPS load balancers: `load_balancers.create` and `update` take `protocol="https"`, `certificate_id`, `tls_policy` and `redirect_http`, and a load balancer reports `certificate_fingerprint_sha256`.

NOTES:

- The vendored spec is the current public API, with DNS, domains, the container registry, IAM, certificates and HTTPS load balancers, so `openapi/pending/` is empty again. The generators now support a request header parameter (`If-Match`), text responses and nullable or multi-status response unions.

## 0.3.0 (2026-11-06)

FEATURES:

- `KubernetesFixedNodeSize` and `fixed_node_sizes` on the Kubernetes versions list: the zones that build nodes only at fixed sizes, one entry per size. Types regenerated from the current public API spec.

## 0.2.0 (2026-10-28)

FEATURES:

- `client.migrate`, for moving from another cloud: `migrate.connections` (`list`, `create`, `get`, `update` for the name, role ARN or a retry, `delete`) connects an AWS account through a read-only role; `migrate.scans` (`list`, `start`, `get` with `include="inventory"`) reads what runs there; `migrate.migrations` (`list`, `create`, `get`, `rename`, `delete`, `update_item`, `export_terraform`) plans the move with a price comparison and a Terraform export. Sync and async.
- `migrate.connections.wait(...)` and `migrate.scans.wait(...)`, which raise the new `CloudFailedError` when the connection or scan fails.
- `examples/migrate_from_aws.py`.
- Types follow the current public API, including Kubernetes clusters' `node_health`, `ready_nodes` and `nodes_checked_at`, and a load balancer's `protocol`.

NOTES:

- Agent sessions, which answer only AI apps connected through Pantech's MCP server, have no methods yet. `NOT_IN_SDK` in `src/pantech/_operations.py` lists them; the generators leave out their types.

## 0.1.0 (2026-10-24)

FEATURES:

- First release of the official Python SDK for the Pantech Dynamics public API (`/public/v1`).
- `pantech.Pantech` (blocking) and `pantech.AsyncPantech` (asyncio) clients with the same methods, as context managers.
- Every operation in the public API, grouped by family (`client.instances`, `client.networks.subnets`, `client.kubernetes.node_pools`, `client.billing.receipts`…), with typed keyword arguments and TypedDict results in `pantech.types`.
- `api_key` and `base_url` from arguments or `PANTECH_API_KEY` / `PANTECH_API_URL`.
- An automatic `Idempotency-Key` on every write, reused across retries. Retries (default 3) on connection errors, timeouts, 429, 500, 502, 503 and 504 with jittered backoff and `Retry-After`; writes the API does not replay are sent once.
- Errors as `APIError` subclasses carrying `status`, `code`, `title`, `detail`, `request_id` and field `errors`.
- `list_all()` iterators that follow `next_cursor`, sync and async.
- `client.operations.wait(...)`, `client.operations.stream(...)` (Server-Sent Events), and `instances.wait_for_order(...)` / `databases.wait_for_order(...)`.
- `client.me.get()` reports the key's `kind` and `client_name`; `client.me.revoke()` revokes the calling key.
- `pantech.verify_webhook(secret, header, body, tolerance=300)` for `Pantech-Signature`.
