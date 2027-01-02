"""Writes the resource classes for Pantech and AsyncPantech.

    .venv/bin/python scripts/generate_resources.py

Method names come from ``src/pantech/_operations.py`` (the hand-kept table);
arguments, types and docs come from ``openapi/public-api.yaml``. Path
parameters are positional, everything else keyword-only. Writes
``src/pantech/resources/_sync.py`` and ``_async.py``. Commit the output.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

from _codegen import (
    OperationSpec,
    Param,
    TypeRegistry,
    build_operations,
    comment_lines,
    docstring_text,
    load_table,
    ruff_format,
    schemas_only_for,
)
from _spec import ROOT, load_spec

OUT_DIR = ROOT / "src" / "pantech" / "resources"

# Families with hand-written helpers (src/pantech/_resource.py) as their base.
BASES = {
    "operations": "OperationsWaiter",
    "instances": "InstanceOrderWaiter",
    "databases": "DatabaseOrderWaiter",
    "migrate.connections": "CloudConnectionWaiter",
    "migrate.scans": "CloudScanWaiter",
    "dns.zones": "DNSZoneWaiter",
    "dns.records": "DNSRecordWaiter",
    "domains": "DomainOrderWaiter",
    "certificates": "CertificateWaiter",
    "functions": "FunctionsHelpers",
    "billing.focus": "FocusExportHelpers",
    "migrate.migrations.proposals": "MigrationProposalWaiter",
}

FAMILY_DOCS = {
    "me": "The API key making the call.",
    "billing": "Your credit, credit purchases and receipts.",
    "billing.receipts": "Receipts for payments.",
    "billing.focus": "Billed charges as FinOps FOCUS 1.2 rows, for any FOCUS-aware cost tool.",
    "usage": "What has been used, and what it cost.",
    "catalog": (
        "What you can buy, and what it costs: regions, plans, images (and your own custom images), one-click apps, "
        "disk offerings, versions, engines, the rate card and managed IP presets."
    ),
    "instances": "Virtual machines (VPS): create, power, change, delete.",
    "instances.ssh_access": "Short-lived SSH access grants to an instance.",
    "instances.dynamic_ip": "Dynamic IP: a public outbound address that rotates on a schedule or on demand.",
    "instances.orders": "How a new instance is paid for and provisioned.",
    "instances.app": (
        "The one-click app an instance was created with: install progress, URL, the admin password (shown once) "
        "and opening the admin page."
    ),
    "networks": "VPC networks.",
    "networks.subnets": "Subnets of a VPC network.",
    "networks.firewall_rules": "Firewall rules of a subnet.",
    "public_ips": "Public addresses for VPC instances.",
    "public_ips.port_forwarding_rules": "Port forwarding from a public IP to instances.",
    "load_balancers": (
        "Spread traffic on one public port across several instances in a private network; an https appliance "
        "load balancer can also run a web application firewall, rate limits and IP and country rules."
    ),
    "tunnels": (
        "Pantech Tunnel: a public HTTPS address for a service on your own machine, without opening a port. "
        "The pantech-tunnel client connects out and traffic comes back through it."
    ),
    "tunnels.domains": "Your own host names on a tunnel, served once their DNS records are found.",
    "tunnels.credentials": (
        "Credentials the pantech-tunnel client logs in with. A new credential's secret is shown once and "
        "never sent again."
    ),
    "security_groups": "Reusable firewalls for standard instances.",
    "functions": "Serverless functions: code on its own URL, on a schedule, or invoked here.",
    "functions.versions": "A function's versions, and rolling back to one.",
    "functions.keys": "Keys callers send to a function that requires one.",
    "functions.invocations": "A function's calls of the last 7 days, with what each printed.",
    "functions.schedules": "Cron and rate schedules that call a function.",
    "volumes": "Data disks.",
    "snapshots": "Point-in-time copies of root disks and volumes.",
    "databases": "Managed PostgreSQL, MySQL and MariaDB databases.",
    "databases.snapshots": "Snapshots of a managed database.",
    "databases.orders": "How a new database is paid for and provisioned.",
    "kubernetes": "Managed Kubernetes clusters, and what their nodes cost per namespace and workload.",
    "kubernetes.node_pools": "Node pools of a Kubernetes cluster.",
    "kubernetes.addons": "Add-ons of a Kubernetes cluster.",
    "ssh_keys": "Keys installed on new instances.",
    "webhooks": "Events sent to your own URL when something changes.",
    "webhooks.deliveries": "Deliveries of a webhook's events.",
    "alerts": (
        "Monitoring and alerts (Pantech Pro): the alerts your rules fired and the tests you sent, "
        "and acknowledging them."
    ),
    "alerts.rules": (
        "Alert rules (Pantech Pro): one per type, each with its parameters, channels and cooldown. "
        "Database alert rules stay on each database."
    ),
    "audit_log": (
        "The organization's audit log (Pantech Pro): sign-ins, account security changes and every change made through "
        "the console and the API, as JSON pages or CSV."
    ),
    "migrate": (
        "Move from another cloud: connect an account, scan it, plan the move with prices and Terraform, "
        "then copy its buckets, servers, databases and Kubernetes clusters."
    ),
    "migrate.providers": "The clouds Migrate can connect, and how it reads each (federated or the Migrate agent).",
    "migrate.connections": (
        "Read-only connections to other clouds: through short-lived tokens Pantech signs, or the Migrate agent; "
        "no access keys are shared."
    ),
    "migrate.scans": "Reads of everything a connection can see.",
    "migrate.migrations": "Plans to move what a scan found to Pantech, with a price comparison and a Terraform export.",
    "migrate.migrations.proposals": "AI migration proposals: which items to move, onto which plan, in which wave.",
    "migrate.copy_access": "A connection's opt-in copy access: the buckets Pantech may copy, through a separate role.",
    "migrate.bucket_imports": "Copies of a source bucket's objects into a Pantech bucket.",
    "migrate.server_copies": "Copies of a planned server's disks into a new Pantech instance.",
    "migrate.database_imports": "Moves of a planned database into one of your Pantech databases, through the agent.",
    "migrate.kubernetes_moves": "Moves of a planned Kubernetes cluster into one of your Pantech clusters.",
    "iam": "Teams and access policies: who in your organization may do what, on which resources.",
    "iam.members": "The organization's members, with their teams and how many policies apply to each.",
    "certificates": "Certificate Manager: TLS certificates Pantech issues and renews, or ones you import.",
    "iam.actions": "The actions a policy statement can name.",
    "iam.settings": "Whether members may read everything, or only what their policies allow.",
    "iam.teams": "Teams of members that policies are attached to.",
    "iam.teams.members": "Members of a team.",
    "iam.policies": "Policies: statements that allow or deny actions on resources.",
    "iam.policies.attachments": "The members and teams a policy is attached to.",
    "registry": "Pantech Container Registry: a private OCI registry for your images, at registry.pantechdynamics.com.",
    "registry.namespace": "Your organization's namespace, which every image name starts with.",
    "registry.repositories": "Repositories in your namespace: visibility, tag immutability and retention.",
    "registry.tags": "Tags of a repository, and the images they point at.",
    "registry.tokens": "Registry-only credentials for CI and clusters: pull, or push, for some or every repository.",
    "dns": "Pantech DNS: hosted zones and their records, on Pantech's own name servers.",
    "dns.zones": "Hosted zones: create one, delegate your domain to its two name servers, import and export zones.",
    "dns.records": "Record sets of a zone: one name and type each, with a TTL and values.",
    "domains": "Domains: search, register, transfer in, renew, and manage name servers, contact and lock.",
    "domains.orders": "Registrations, renewals and transfers, paid from your credit.",
    "object_storage": "S3-compatible object storage: availability, usage, settings, and access keys.",
    "object_storage.keys": "S3 access keys for tools and SDKs.",
    "buckets": (
        "Object storage buckets: encryption, lifecycle, CORS, tags, object lock, shares, notifications, "
        "domains, and stats."
    ),
    "buckets.shares": "Cross-organization shares on a bucket.",
    "buckets.notifications": "Object event notification rules on a bucket.",
    "buckets.domains": "Custom domains and static website settings on a bucket.",
    "buckets.objects": (
        "Bucket objects: list, upload, download, presign, upload forms, copy, delete, tags, lock, "
        "visibility, and version restore."
    ),
    "buckets.multipart": "Multipart uploads for large objects.",
    "operations": "Follow asynchronous changes.",
    "resource_map": "Everything your organization runs on one map: what each resource costs and how they connect.",
    "goals": (
        "Goals: say what you want, and Pantech proposes the changes, each with its monthly effect and risk, "
        "for a person to approve."
    ),
    "goals.proposals": "The changes goals propose: list, approve at the version read, or reject.",
}

# Responses that carry a one-time secret: wrapped so ``repr()`` and logging
# never show it, while ``result["secret"]`` still reads it.
HIDDEN_SECRETS = frozenset(
    {
        "createRegistryToken",
        "exportCertificate",
        "createObjectStorageKey",
        "createTunnelCredential",
        "revealInstanceAppCredentials",
        "createDatabase",
        "resetDatabasePassword",
        "createDatabaseReplica",
        "mintDatabaseIAMToken",
        "createFunctionKey",
    }
)

# Extra docstring paragraphs for methods whose behaviour the summary does not say.
METHOD_NOTES = {
    "updateAlertRule": [
        "Fields left out keep their value and ``parameters`` is merged onto the rule's, but ``channels``",
        "replaces the rule's channels as a whole: a boolean left out becomes false, and no",
        "``email_recipients`` means the owners and admins. To change one channel, read the rule with",
        "``alerts.rules.get`` and send its full ``channels`` with the change.",
    ],
    "createAlertRule": [
        "One rule per type: a second answers ``409 ALERT_RULE_EXISTS``. A retry with the same",
        "``Idempotency-Key`` returns the rule the first attempt created.",
    ],
    "testAlertRule": [
        "At most one test a minute per rule: a sooner one raises ``RateLimitError`` with",
        '``code == "ALERT_TEST_TOO_SOON"`` at once (``retry_after`` says how long to wait).',
    ],
    "exportAuditLog": [
        'Returns ``{"csv": ..., "next_cursor": ...}``: the CSV text as sent (up to ``limit`` rows, 5,000',
        "at most) and the ``Pantech-Next-Cursor`` header, empty on the last page. Pass ``next_cursor`` back",
        "as ``cursor`` with the same filters for the next rows.",
    ],
    "getKubernetesClusterCosts": [
        "Amounts are whole minor units of ``currency``, before VAT (prices are plus VAT), and null",
        "when ``priced`` is false; ``forecast`` is null before a first complete day.",
    ],
    "getKubernetesClusterCostRecommendations": [
        "``monthly_saving_minor`` is in minor units, before VAT, and null when it cannot be priced.",
        "Nothing is changed for you: apply a change in your manifests.",
    ],
    "listAuditLog": [
        "``from_`` is inclusive and ``to`` exclusive (RFC 3339). Only the time the organization had Pantech",
        "Pro is shown, for up to 13 months. ``list_all`` follows ``next_cursor`` until it is null.",
    ],
}

RESERVED = {
    "self",
    "idempotency_key",
    "extra_headers",
    "extra_query",
    "extra_body",
    "timeout",
    "cast",
    "path_param",
    "merge_params",
    "merge_headers",
}


def read_table() -> Tuple[Dict[str, Tuple[str, str, str]], frozenset, frozenset, frozenset]:  # type: ignore[type-arg]
    mod = load_table()
    return mod.OPERATIONS, mod.NO_REPLAY, frozenset(mod.NOT_IN_SDK), mod.NO_IDEMPOTENCY_KEY


@dataclass
class Node:
    path: Tuple[str, ...]
    children: Dict[str, Node] = field(default_factory=dict)
    methods: List[Tuple[str, OperationSpec]] = field(default_factory=list)

    @property
    def dotted(self) -> str:
        return ".".join(self.path)

    def class_name(self, prefix: str) -> str:
        return prefix + "".join(p.title().replace("_", "") for p in self.path) + "Resource"


def build_tree(ops: Dict[str, OperationSpec], table: Dict[str, Tuple[str, str, str]]) -> Node:
    root = Node(())
    missing = sorted(set(ops) - set(table))
    if missing:
        raise SystemExit(f"operations missing from src/pantech/_operations.py: {missing}")
    for op_id, (method, path, target) in table.items():
        if op_id not in ops:
            raise SystemExit(f"{op_id} is in the table but not in the spec")
        op = ops[op_id]
        if (op.method, op.path) != (method, path):
            raise SystemExit(f"{op_id}: table says {method} {path}, spec says {op.method} {op.path}")
        *parents, name = target.split(".")
        node = root
        for i, part in enumerate(parents):
            node = node.children.setdefault(part, Node(tuple(parents[: i + 1])))
        node.methods.append((name, op))
    return root


def walk(node: Node) -> List[Node]:
    out: List[Node] = []
    for child in node.children.values():
        out.extend(walk(child))
    if node.path:
        out.append(node)
    return out


TYPE_NAME = re.compile(r"\b[A-Z][A-Za-z0-9]*\b")
TYPING = {"Any", "Dict", "List", "Literal", "Optional", "Union"}


class Renderer:
    def __init__(
        self,
        reg: TypeRegistry,
        no_replay: frozenset,  # type: ignore[type-arg]
        is_async: bool,
        no_idempotency_key: frozenset = frozenset(),  # type: ignore[type-arg]
    ) -> None:
        self.reg = reg
        self.no_replay = no_replay
        self.no_idempotency_key = no_idempotency_key
        self.is_async = is_async
        self.prefix = "Async" if is_async else ""
        self.used_types: Set[str] = set()
        self.used_typing: Set[str] = {"Optional", "Union"}
        self.plain_base = "AsyncResource" if is_async else "SyncResource"
        self.uses_csv_page = False

    def note(self, expr: str) -> str:
        for name in TYPE_NAME.findall(expr):
            if name in TYPING:
                self.used_typing.add(name)
            elif name in self.reg.defs:
                self.used_types.add(name)
        return expr

    # -- one method ---------------------------------------------------------

    def method(self, name: str, op: OperationSpec) -> List[str]:
        params = self._check_names(op)
        lines: List[str] = []
        lines += self._method(name, op, params, paginate=False)
        if op.page_item is not None:
            all_name = name.replace("list", "list_all", 1) if name.startswith("list") else name + "_all"
            lines += self._method(all_name, op, params, paginate=True)
        return lines

    def _check_names(self, op: OperationSpec) -> List[Param]:
        seen: Set[str] = set()
        for p in op.path_params + op.query_params + op.header_params + op.body_params:
            if p.name in RESERVED or p.name in seen:
                raise SystemExit(f"{op.operation_id}: argument {p.name!r} collides; rename it in the generator")
            seen.add(p.name)
        if op.value_body and "body" in seen:
            raise SystemExit(f"{op.operation_id}: body argument collides with a parameter")
        if op.binary_body:
            for name in ("body", "content_type"):
                if name in seen:
                    raise SystemExit(f"{op.operation_id}: binary body argument {name!r} collides with a parameter")
        return op.path_params + op.query_params + op.header_params + op.body_params

    def _signature(self, op: OperationSpec, paginate: bool) -> List[str]:
        sig = ["        self,"]
        for p in op.path_params:
            sig.append(f"        {p.name}: str,")
        if op.value_body and not paginate:
            sig.append("        body: Any,")
        kw: List[Param] = [q for q in op.query_params if not (paginate and q.wire == "cursor")]
        kw += [] if paginate else op.header_params + op.body_params
        sig.append("        *,")
        for p in [p for p in kw if p.required]:
            sig.append(f"        {p.name}: {self.note(p.type)},")
        if op.binary_body and not paginate:
            sig.append("        body: bytes,")
        for p in [p for p in kw if not p.required]:
            sig.append(f"        {p.name}: Union[{self.note(p.type)}, NotGiven] = NOT_GIVEN,")
        if op.binary_body and not paginate:
            sig.append("        content_type: Union[str, NotGiven] = NOT_GIVEN,")
        if op.method != "GET" and not paginate and op.operation_id not in self.no_idempotency_key:
            sig.append("        idempotency_key: Optional[str] = None,")
        sig.append("        extra_headers: Optional[Headers] = None,")
        if op.returns != "stream":
            sig.append("        extra_query: Optional[Query] = None,")
        if op.has_body and not paginate:
            sig.append("        extra_body: Optional[Body] = None,")
        sig.append("        timeout: Union[Timeout, NotGiven] = NOT_GIVEN,")
        return sig

    def _return_type(self, op: OperationSpec, paginate: bool) -> str:
        if paginate:
            it = "AsyncIterator" if self.is_async else "Iterator"
            return f"{it}[{self.note(op.page_item or 'Any')}]"
        if op.returns == "stream":
            return "AsyncIterator[ServerSentEvent]" if self.is_async else "Iterator[ServerSentEvent]"
        if op.returns in ("None", "bytes"):
            return op.returns
        if op.returns == "octet-stream":
            return "bytes"
        if op.returns in ("text", "yaml"):
            return "str"
        if op.returns == "csv-page":
            self.uses_csv_page = True
            return "CSVPage"
        return self.note(op.returns)

    def _doc(self, op: OperationSpec, paginate: bool) -> List[str]:
        summary = op.summary.rstrip(".")
        if paginate:
            summary = f"{summary}, following ``next_cursor`` through every page"
        doc = [f'        """{docstring_text(summary)}.', "", f"        ``{op.method} {op.path}``"]
        documented = [p for p in op.path_params + op.query_params + op.header_params + op.body_params if p.doc]
        if paginate:
            documented = [p for p in documented if p.wire != "cursor" and p not in op.body_params]
        if op.value_body and not paginate:
            documented.append(
                Param(name="body", wire="body", type="Any", required=True, doc="The JSON value sent as the body.")
            )
        if op.binary_body and not paginate:
            documented += [
                Param(name="body", wire="body", type="bytes", required=True, doc="Raw bytes to upload."),
                Param(
                    name="content_type",
                    wire="Content-Type",
                    type="str",
                    required=False,
                    doc="Media type sent in the Content-Type header (defaults to application/octet-stream).",
                ),
            ]
        if op.operation_id in self.no_replay and not paginate:
            doc += ["", "        Not replayed by the API, so it is sent once and not retried after an error."]
        if op.operation_id in self.no_idempotency_key and not paginate:
            if op.operation_id in self.no_replay:
                doc += ["", "        The API keeps nothing to replay, so it is sent without an ``Idempotency-Key``."]
            else:
                doc += ["", "        It changes nothing, so it is sent without an ``Idempotency-Key``."]
        if op.operation_id in METHOD_NOTES and not paginate:
            doc += [""] + ["        " + line for line in METHOD_NOTES[op.operation_id]]
        if op.operation_id in HIDDEN_SECRETS and not paginate:
            doc += [
                "",
                "        The answer's secret fields are left out of ``repr()``, ``str()`` and logs; read them by",
                "        key and store them in your secret store straight away.",
            ]
        if documented:
            doc += ["", "        Args:"]
            for p in documented:
                text = docstring_text(f"{p.name}: {p.doc}")
                wrapped = comment_lines(text, "", 84)
                doc.append("          " + wrapped[0][2:])
                doc += ["              " + w[2:] for w in wrapped[1:]]
        doc.append('        """')
        return doc

    def _path_expr(self, op: OperationSpec) -> str:
        if not op.path_params:
            return f'"{op.path}"'
        expr = op.path
        for p in op.path_params:
            expr = expr.replace("{" + p.wire + "}", "{path_param(" + p.name + ")}")
        return 'f"' + expr + '"'

    def _dict(self, params: List[Param]) -> str:
        if not params:
            return "{}"
        return "{" + ", ".join(f'"{p.wire}": {p.name}' for p in params) + "}"

    def _method(self, name: str, op: OperationSpec, params: List[Param], paginate: bool) -> List[str]:
        ret = self._return_type(op, paginate)
        is_coroutine = self.is_async and not paginate and op.returns != "stream"
        lines = [""]
        lines.append(f"    {'async def' if is_coroutine else 'def'} {name}(")
        lines += self._signature(op, paginate)
        lines.append(f"    ) -> {ret}:")
        lines += self._doc(op, paginate)
        path = self._path_expr(op)
        query_params = [q for q in op.query_params if not (paginate and q.wire == "cursor")]
        query = f"merge_params({self._dict(query_params)}, extra_query)"
        aw = "await " if is_coroutine else ""
        if paginate:
            lines.append(
                f"        return self._client._paginate({path}, query={query}, "
                "extra_headers=extra_headers, timeout=timeout)"
            )
            return lines
        if op.returns == "stream":
            lines.append(
                f"        return self._client._stream_events({path}, extra_headers=extra_headers, timeout=timeout)"
            )
            return lines
        call = [f"{aw}self._client.request(", f'    "{op.method}",', f"    {path},", f"    query={query},"]
        if op.has_body:
            call.append(f"    body=merge_params({self._dict(op.body_params)}, extra_body),")
        elif op.value_body:
            call.append("    body=body,")
        elif op.binary_body:
            call.append("    content=body,")
        if op.operation_id in self.no_idempotency_key:
            call.append("    send_idempotency_key=False,")
        elif op.method != "GET":
            call.append("    idempotency_key=idempotency_key,")
        if op.operation_id in self.no_replay:
            call.append("    no_replay=True,")
        header_map = {p.wire: p.name for p in op.header_params}
        if op.binary_body:
            header_map["Content-Type"] = "content_type"
        if header_map:
            hdr_dict = "{" + ", ".join(f'"{k}": {v}' for k, v in header_map.items()) + "}"
            call.append(f"    extra_headers=merge_headers({hdr_dict}, extra_headers),")
        else:
            call.append("    extra_headers=extra_headers,")
        call.append("    timeout=timeout,")
        if op.returns in ("bytes", "octet-stream", "text", "yaml", "csv-page"):
            call.append(f'    parse_as="{op.returns}",')
        call.append(")")
        if op.returns == "None":
            lines.append("        " + call[0])
            lines += ["        " + c for c in call[1:]]
            lines.append("        return None")
        else:
            wrap = op.operation_id in HIDDEN_SECRETS
            lines.append(f'        return cast("{ret}", {"hide_secret(" if wrap else ""}{call[0]}')
            lines += ["            " + c for c in call[1:-1]]
            lines.append("            ))," if wrap else "            ),")
            lines.append("        )")
        return lines

    # -- one class ----------------------------------------------------------

    def klass(self, node: Node) -> List[str]:
        base = BASES.get(node.dotted)
        base_name = (self.prefix + base) if base else self.plain_base
        client_type = "AsyncAPIClient" if self.is_async else "SyncAPIClient"
        lines = ["", "", f"class {node.class_name(self.prefix)}({base_name}):"]
        lines.append(f'    """{FAMILY_DOCS.get(node.dotted, node.dotted)}"""')
        if node.children:
            lines.append("")
            for attr, child in node.children.items():
                lines.append(f"    {attr}: {child.class_name(self.prefix)}")
            lines.append("")
            lines.append(f"    def __init__(self, client: {client_type}) -> None:")
            lines.append("        super().__init__(client)")
            for attr, child in node.children.items():
                lines.append(f"        self.{attr} = {child.class_name(self.prefix)}(client)")
        for name, op in node.methods:
            lines += self.method(name, op)
        return lines

    def root(self, root: Node) -> List[str]:
        client_type = "AsyncAPIClient" if self.is_async else "SyncAPIClient"
        lines = ["", "", f"class {self.prefix}Resources:"]
        lines += ['    """Every resource family, as attributes of the client."""', ""]
        for attr, child in root.children.items():
            lines.append(f"    {attr}: {child.class_name(self.prefix)}")
        lines += ["", f"    def _init_resources(self, client: {client_type}) -> None:"]
        for attr, child in root.children.items():
            lines.append(f"        self.{attr} = {child.class_name(self.prefix)}(client)")
        return lines

    def module(self, root: Node) -> str:
        body: List[str] = []
        for node in walk(root):
            body += self.klass(node)
        body += self.root(root)
        client_type = "AsyncAPIClient" if self.is_async else "SyncAPIClient"
        iter_name = "AsyncIterator" if self.is_async else "Iterator"
        typing_names = ", ".join(sorted(self.used_typing | {iter_name, "TYPE_CHECKING", "cast"}))
        header = [
            "# Generated by scripts/generate_resources.py from src/pantech/_operations.py and",
            "# openapi/public-api.yaml. Do not edit.",
            f'"""{"Asynchronous" if self.is_async else "Synchronous"} resources: one class per family, '
            'one method per operation."""',
            "",
            "from __future__ import annotations",
            "",
            f"from typing import {typing_names}",
            "",
            "from .._resource import (",
        ]
        res_names = sorted(
            {self.prefix + b for b in BASES.values()}
            | {self.plain_base, "hide_secret", "merge_headers", "merge_params", "path_param"}
        )
        header += [f"    {n}," for n in res_names]
        header += [
            ")",
            "from .._streaming import ServerSentEvent",
            "from .._types import NOT_GIVEN, Body, "
            + ("CSVPage, " if self.uses_csv_page else "")
            + "Headers, NotGiven, Query, Timeout",
            "from ..types._generated import (",
        ]
        header += [f"    {n}," for n in sorted(self.used_types)]
        header += [
            ")",
            "",
            "if TYPE_CHECKING:",
            f"    from .._base_client import {client_type}",
        ]
        return "\n".join(header + body) + "\n"


def render(is_async: bool) -> str:
    table, no_replay, skip, no_idempotency_key = read_table()
    reg = TypeRegistry(load_spec())
    reg.build_components(skip=schemas_only_for(reg.spec, skip))
    ops = build_operations(reg, skip)
    root = build_tree(ops, table)
    out = OUT_DIR / ("_async.py" if is_async else "_sync.py")
    return ruff_format(Renderer(reg, no_replay, is_async, no_idempotency_key).module(root), str(out))


def main() -> int:
    status = 0
    for is_async, fname in ((False, "_sync.py"), (True, "_async.py")):
        out = OUT_DIR / fname
        text = render(is_async)
        if "--check" in sys.argv:
            if not out.exists() or out.read_text(encoding="utf-8") != text:
                print(f"{out.relative_to(ROOT)} is out of date: run scripts/generate_resources.py", file=sys.stderr)
                status = 1
            continue
        out.write_text(text, encoding="utf-8")
        print(f"wrote {out.relative_to(ROOT)}")
    return status


if __name__ == "__main__":
    sys.exit(main())
