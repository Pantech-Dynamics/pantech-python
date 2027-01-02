"""Errors raised by the SDK.

Every error is a ``PantechError``. An error answer from the API is an
``APIError`` built from its ``application/problem+json`` body, with a
subclass per HTTP status; branch on ``err.code``, which is stable, rather
than on the message.
"""

from __future__ import annotations

from typing import Any, Dict, FrozenSet, List, Literal, Mapping, Optional, TypedDict, get_args

import httpx

__all__ = [
    "PantechError",
    "APIError",
    "BadRequestError",
    "AuthenticationError",
    "PaymentRequiredError",
    "PermissionDeniedError",
    "NotFoundError",
    "ConflictError",
    "PreconditionFailedError",
    "ValidationError",
    "RateLimitError",
    "InternalServerError",
    "APIConnectionError",
    "APITimeoutError",
    "WaitTimeoutError",
    "OperationFailedError",
    "OrderFailedError",
    "CloudFailedError",
    "DNSFailedError",
    "CertificateFailedError",
    "MigrationProposalFailedError",
    "WebhookVerificationError",
    "FieldError",
    "DNSErrorCode",
    "DomainErrorCode",
    "RegistryErrorCode",
    "IamErrorCode",
    "CertificateErrorCode",
    "MigrateErrorCode",
    "BillingErrorCode",
    "GoalErrorCode",
    "DNS_ERROR_CODES",
    "DOMAIN_ERROR_CODES",
    "REGISTRY_ERROR_CODES",
    "IAM_ERROR_CODES",
    "CERTIFICATE_ERROR_CODES",
    "MIGRATE_ERROR_CODES",
    "BILLING_ERROR_CODES",
    "GOAL_ERROR_CODES",
    "GoneError",
    "ImageErrorCode",
    "IMAGE_ERROR_CODES",
    "AppErrorCode",
    "APP_ERROR_CODES",
    "TunnelErrorCode",
    "TUNNEL_ERROR_CODES",
    "LoadBalancerErrorCode",
    "LOAD_BALANCER_ERROR_CODES",
    "DatabaseEngineErrorCode",
    "DATABASE_ENGINE_ERROR_CODES",
    "PricingErrorCode",
    "PRICING_ERROR_CODES",
    "AlertErrorCode",
    "ALERT_ERROR_CODES",
    "AuditLogErrorCode",
    "AUDIT_LOG_ERROR_CODES",
    "KubernetesCostErrorCode",
    "KUBERNETES_COST_ERROR_CODES",
    "PRO_REQUIRED",
    "PRO_RENEWAL_REQUIRED",
    "PRO_BILLING_URL",
]

# The problem ``code``s Pantech DNS answers with, besides the platform's usual
# ones (VALIDATION_FAILED, FORBIDDEN, NOT_FOUND, IDEMPOTENCY_CONFLICT,
# INSUFFICIENT_SCOPE, RATE_LIMITED…). Compare ``err.code`` with these.
DNSErrorCode = Literal[
    "DNS_UNAVAILABLE",
    "DNS_ZONE_NOT_FOUND",
    "DNS_RECORD_NOT_FOUND",
    "DNS_ZONE_LIMIT_REACHED",
    "DNS_ZONE_CREATE_LIMIT_REACHED",
    "DNS_RECORD_LIMIT_REACHED",
    "DNS_ZONE_NAME_TAKEN",
    "DNS_ZONE_ACTIVE_ELSEWHERE",
    "DNS_RECORD_EXISTS",
    "DNS_CNAME_CONFLICT",
    "DNS_RECORD_READ_ONLY",
    "DNS_ZONE_SUSPENDED",
    "DNS_ZONE_NOT_WRITABLE",
    "DNS_ZONE_IN_USE_BY_DOMAIN",
    "VERSION_CONFLICT",
    "TOO_MANY_CHANGES",
    "INVALID_ZONE_FILE",
]

# The problem ``code``s of domain registration.
DomainErrorCode = Literal[
    "DOMAINS_UNAVAILABLE",
    "DOMAIN_NOT_FOUND",
    "DOMAIN_ORDER_NOT_FOUND",
    "DOMAIN_LOOKUP_UNAVAILABLE",
    "TLD_NOT_SOLD",
    "DOMAIN_NOT_AVAILABLE",
    "DOMAIN_NOT_TRANSFERABLE",
    "DOMAIN_ALREADY_HELD",
    "DOMAIN_ORDER_IN_FLIGHT",
    "DOMAIN_ORDER_NOT_AWAITING_PAYMENT",
    "DOMAIN_ORDER_LIMIT_REACHED",
    "DOMAIN_NOT_CONFIGURABLE",
    "DOMAIN_LOCKED",
    "DOMAIN_ZONE_MISMATCH",
    "DOMAIN_PRIVACY_PAYMENT_REQUIRED",
    "DOMAIN_PRIVACY_NOT_SOLD",
]

# The problem ``code``s of the container registry.
RegistryErrorCode = Literal[
    "REGISTRY_UNAVAILABLE",
    "REGISTRY_NAMESPACE_NOT_SET",
    "REGISTRY_NAMESPACE_TAKEN",
    "REGISTRY_NAMESPACE_LOCKED",
    "INVALID_REGISTRY_NAMESPACE",
    "INVALID_REPOSITORY_NAME",
    "REPOSITORY_NOT_FOUND",
    "TAG_NOT_FOUND",
    "REGISTRY_TOKEN_NOT_FOUND",
    "REPOSITORY_EXISTS",
    "REPOSITORY_LIMIT_REACHED",
    "REGISTRY_STORAGE_LIMIT_REACHED",
    "REGISTRY_TOKEN_LIMIT_REACHED",
    "TAG_IMMUTABLE",
    "REPOSITORY_SUSPENDED",
]

# The problem ``code``s of teams and access policies.
IamErrorCode = Literal[
    "ACCESS_DENIED",
    "IAM_TEAM_NOT_FOUND",
    "IAM_POLICY_NOT_FOUND",
    "IAM_ATTACHMENT_NOT_FOUND",
    "IAM_TEAM_NAME_TAKEN",
    "IAM_POLICY_NAME_TAKEN",
    "IAM_TEAM_LIMIT_REACHED",
    "IAM_POLICY_LIMIT_REACHED",
    "IAM_ATTACHMENT_LIMIT_REACHED",
    "IAM_MANAGED_POLICY",
    "IAM_ADMIN_TARGET",
    "INVALID_POLICY",
    "VERSION_CONFLICT",
]

# The problem ``code``s of Certificate Manager.
CertificateErrorCode = Literal[
    "CERTIFICATES_UNAVAILABLE",
    "CERTIFICATE_NOT_FOUND",
    "CERTIFICATE_LIMIT_REACHED",
    "CERTIFICATE_REQUEST_LIMIT_REACHED",
    "CERTIFICATE_RATE_LIMITED",
    "CERTIFICATE_IN_USE",
    "CERTIFICATE_NOT_EXPORTABLE",
    "CERTIFICATE_NOT_ISSUED",
    "CERTIFICATE_NOT_REVOCABLE",
    "CERTIFICATE_NOT_IMPORTED",
    "CERTIFICATE_NOT_PENDING",
    "CERTIFICATE_NAMES_MISMATCH",
    "CONFLICT",
]

# The problem ``code``s of Migrate's review gate and AI migration proposals.
# MIGRATION_REVIEW_REQUIRED (Pantech is reviewing the plan; its creator is
# emailed when it is approved) and MIGRATION_REVIEW_REJECTED answer every move
# from a plan held for review.
MigrateErrorCode = Literal[
    "MIGRATE_UNAVAILABLE",
    "MIGRATE_PLANNER_UNAVAILABLE",
    "MIGRATION_NOT_FOUND",
    "MIGRATION_REVIEW_REQUIRED",
    "MIGRATION_REVIEW_REJECTED",
    "MIGRATION_PROPOSAL_NOT_FOUND",
    "MIGRATION_PROPOSAL_RUNNING",
    "MIGRATION_PROPOSAL_HELD",
    "MIGRATION_PROPOSAL_NOT_APPLICABLE",
    "MIGRATION_PROPOSAL_STALE",
]

# The problem ``code``s of goals and their proposals, besides the platform's
# usual ones. A proposal that cannot be approved is a 409 (ConflictError) with
# PROPOSAL_STALE (read the goal's proposals again), PROPOSAL_EXPIRED (past its
# 24 hours), PROPOSAL_ALREADY_DECIDED or PROPOSAL_NOT_APPROVABLE (a
# new_instance proposal is advice), GOAL_PAUSED_BY_PANTECH (Pantech paused its
# goal: only Pantech support resumes it, though its proposals can still be
# rejected) or CONFLICT (the proposal changed while its operation was asked
# for: read it again). GOAL_PLANNER_UNAVAILABLE answers only goals.draft:
# everything else about goals still works.
GoalErrorCode = Literal[
    "GOALS_UNAVAILABLE",
    "GOAL_LIMIT_REACHED",
    "GOAL_MODE_CREATOR_ONLY",
    "GOAL_DRAFT_INVALID",
    "GOAL_PLANNER_UNAVAILABLE",
    "GOAL_PAUSED_BY_PANTECH",
    "PROPOSAL_STALE",
    "PROPOSAL_EXPIRED",
    "PROPOSAL_ALREADY_DECIDED",
    "PROPOSAL_NOT_APPROVABLE",
    "CONFLICT",
    "IDEMPOTENCY_CONFLICT",
    "VALIDATION_FAILED",
]

# The problem ``code``s of the FOCUS billing export.
BillingErrorCode = Literal[
    "INVALID_MONTH",
    "INVALID_FORMAT",
    "BILLING_UNAVAILABLE",
]

# The problem ``code``s of custom images and first-boot ``user_data``. A
# ``user_data`` refusal says why it was refused, never what the script held.
ImageErrorCode = Literal[
    "CUSTOM_IMAGES_NOT_ENABLED",
    "IMAGE_LIMIT_REACHED",
    "IMAGE_NOT_FOUND",
    "IMAGE_STILL_CREATING",
    "IMAGE_SOURCE_REQUIRED",
    "IMAGE_SOURCE_NOT_READY",
    "IMAGE_SOURCE_NOT_STOPPED",
    "IMAGE_SOURCE_NOT_BOOTABLE",
    "IMAGE_SOURCE_ENCRYPTED",
    "IMAGE_SOURCE_NOT_SUPPORTED",
    "IMAGE_REFERENCE_CONFLICT",
    "IMAGE_NOT_IN_REGION",
    "PLAN_TOO_SMALL_FOR_IMAGE",
    "INVALID_VISIBILITY",
    "INVALID_NAME",
    "INVALID_DESCRIPTION",
    "USER_DATA_TOO_LARGE",
    "USER_DATA_UNRECOGNISED",
    "USER_DATA_INVALID",
    "USER_DATA_NOT_SUPPORTED_FOR_IMAGE",
    "USER_DATA_UNAVAILABLE",
]

# The problem ``code``s of one-click apps. The ``APP_*`` codes of
# ``instances.create`` about one field (``APP_PLAN_TOO_SMALL``,
# ``INVALID_APP_ADMIN_EMAIL``…) come as a ``422 VALIDATION_FAILED`` whose
# ``errors`` entry carries the code and names the field.
# ``APP_CREDENTIALS_ALREADY_SHOWN`` is a 410 (``GoneError``): the password was
# shown once and deleted. ``instances.app.add_subnet_rules`` adds
# ``SUBNET_WIDE_ACKNOWLEDGEMENT_REQUIRED`` (422, field
# ``acknowledge_subnet_wide``), ``APP_NOT_IN_VPC`` and ``APP_SERVER_NOT_ACTIVE``
# (409), and the subnet rule codes ``FIREWALL_RULES_NOT_SUPPORTED`` (409) and
# ``RULE_NUMBER_TAKEN`` (422: call again).
AppErrorCode = Literal[
    "APPS_NOT_ENABLED",
    "APPS_UNAVAILABLE",
    "APP_NOT_FOUND",
    "INSTANCE_APP_NOT_FOUND",
    "APP_CREDENTIALS_NOT_FOR_AI_APPS",
    "APP_CREDENTIALS_ALREADY_SHOWN",
    "APP_ADMIN_ALREADY_OPEN",
    "APP_FIREWALL_NOT_MANAGED",
    "APP_USER_DATA_CONFLICT",
    "APP_IMAGE_MISMATCH",
    "APP_PLAN_TOO_SMALL",
    "APP_PUBLIC_IP_NOT_IN_VPC",
    "APP_ADMIN_EMAIL_REQUIRED",
    "INVALID_APP_ADMIN_EMAIL",
    "INVALID_APP_DOMAIN",
    "APP_DOMAIN_NOT_SUPPORTED",
    "INVALID_APP_ADMIN_ACCESS_CIDR",
    "APP_ADMIN_ACCESS_REQUIRED",
    "SUBNET_WIDE_ACKNOWLEDGEMENT_REQUIRED",
    "APP_NOT_IN_VPC",
    "APP_SERVER_NOT_ACTIVE",
    "FIREWALL_RULES_NOT_SUPPORTED",
    "RULE_NUMBER_TAKEN",
]

# The problem ``code``s of Pantech Tunnel. ``TUNNELS_NOT_ENABLED``: the preview
# is not on for your organization yet; ask support to enable it.
# ``TUNNEL_CREDENTIAL_REPLAYED`` answers a retried credential creation: the
# secret is never sent twice, so list your credentials and revoke the one
# that was never received.
TunnelErrorCode = Literal[
    "TUNNELS_NOT_ENABLED",
    "TUNNEL_LIMIT_REACHED",
    "TUNNEL_NOT_FOUND",
    "TUNNEL_NAME_TAKEN",
    "TUNNEL_NAME_INVALID",
    "TUNNEL_NAME_BLOCKED",
    "TUNNEL_TAKEN_DOWN",
    "TUNNEL_DOMAIN_LIMIT_REACHED",
    "TUNNEL_DOMAIN_NOT_FOUND",
    "TUNNEL_DOMAIN_TAKEN",
    "TUNNEL_DOMAIN_INVALID",
    "TUNNEL_DOMAIN_CERTIFICATE_INVALID",
    "TUNNEL_DOMAIN_NOT_VERIFIED",
    "TUNNEL_CREDENTIAL_LIMIT_REACHED",
    "TUNNEL_CREDENTIAL_NOT_FOUND",
    "TUNNEL_CREDENTIAL_REPLAYED",
]

# The problem ``code``s of load balancers and their security settings (WAF,
# rate limits, IP lists, country rules, trusted proxies).
LoadBalancerErrorCode = Literal[
    "INVALID_NAME",
    "INVALID_ALGORITHM",
    "INVALID_PORT",
    "INVALID_CIDR",
    "TOO_MANY_CIDRS",
    "IPV6_NOT_SUPPORTED",
    "LOAD_BALANCER_NOT_CHANGEABLE",
    "LOAD_BALANCER_NOT_READY",
    "LOAD_BALANCER_SECURITY_NOT_ENABLED",
    "LOAD_BALANCER_SECURITY_NOT_SUPPORTED",
    "LOAD_BALANCER_WAF_APPLIANCE_TOO_SMALL",
    "LOAD_BALANCER_GEO_TOO_LARGE",
    "INVALID_WAF_MODE",
    "INVALID_PARANOIA_LEVEL",
    "INVALID_BODY_INSPECT_LIMIT",
    "INVALID_RULE_ID",
    "INVALID_RULE_IDS",
    "TOO_MANY_RULE_IDS",
    "TOO_MANY_EXCLUSIONS",
    "INVALID_PATH_PREFIX",
    "INVALID_RATE_LIMIT",
    "INVALID_RATE_LIMIT_WINDOW",
    "INVALID_RATE_LIMIT_KEY",
    "INVALID_RATE_LIMIT_ACTION",
    "TOO_MANY_RATE_LIMITS",
    "INVALID_COUNTRY",
    "TOO_MANY_COUNTRIES",
    "GEO_BOTH_LISTS",
    "GEO_NEEDS_WAF",
    "INVALID_TRUSTED_PROXY_PRESET",
    "INVALID_TRUSTED_PROXY_HEADER",
    "INVALID_CIDR_PRESET",
    "IP_PRESET_NOT_FOUND",
    "INVALID_ACTION",
    "INVALID_IP",
    "INVALID_TIME",
    "SECURITY_DATA_UNAVAILABLE",
]

# Database ``code``s added with Managed Valkey: ``ENGINE_FEATURE_UNSUPPORTED``
# (the engine has no such feature, such as logical databases or extensions on
# Valkey) and ``INVALID_DATABASE_EVICTION_POLICY`` (not one of the engine's
# ``eviction_policies``).
DatabaseEngineErrorCode = Literal[
    "ENGINE_FEATURE_UNSUPPORTED",
    "INVALID_DATABASE_EVICTION_POLICY",
]

# The problem ``code``s of price estimates, the rate card and disk offering
# prices.
PricingErrorCode = Literal[
    "UNSUPPORTED_CURRENCY",
    "NOTHING_TO_PRICE",
    "TOO_MANY_LINES",
    "TOO_MANY_MACHINES",
    "INVALID_MACHINE",
    "INVALID_DATABASE",
    "INVALID_LOAD_BALANCER",
    "INVALID_CLUSTER",
    "INVALID_QUANTITY",
]

# Monitoring and alerts and the audit log are part of Pantech Pro: without it
# they answer ``402 PRO_REQUIRED`` (a ``PaymentRequiredError``), after the
# permission check. After Pro lapses, reads keep working for the time Pro
# covered and changes answer PRO_REQUIRED. Pantech Pro is bought on the
# console's Billing page.
PRO_REQUIRED = "PRO_REQUIRED"
# Pantech Pro's renewal is unpaid and in its grace days: the alert and audit
# log routes wait for the renewal (coverage, streaming and alerting go on).
# The error carries ``grace_until``, ``amount_needed_minor``, ``total_minor``
# (with VAT), ``credit_balance_minor`` and ``currency``.
PRO_RENEWAL_REQUIRED = "PRO_RENEWAL_REQUIRED"
PRO_BILLING_URL = "https://console.pantechdynamics.com/billing"

# The problem ``code``s of alert rules and alerts. ``ALERT_RULE_EXISTS`` (409):
# one rule per type, and a retried create that succeeded answers it too.
# ``ALERT_TEST_TOO_SOON`` (429, ``Retry-After: 60``): one test a minute per
# rule; the SDK raises it at once instead of waiting. A ``422
# VALIDATION_FAILED`` names the field, with one of the field codes from
# ``UNKNOWN_ALERT_TYPE`` to ``NOT_A_MEMBER`` as the entry's ``code``.
AlertErrorCode = Literal[
    "PRO_REQUIRED",
    "PRO_RENEWAL_REQUIRED",
    "ALERTS_UNAVAILABLE",
    "ALERT_RULE_EXISTS",
    "ALERT_RULE_NOT_FOUND",
    "ALERT_NOT_FOUND",
    "ALERT_TEST_TOO_SOON",
    "CONFLICT",
    "VALIDATION_FAILED",
    "UNKNOWN_ALERT_TYPE",
    "UNKNOWN_PARAMETER",
    "OUT_OF_RANGE",
    "NOTHING_TO_WATCH",
    "NO_CHANNEL",
    "TOO_MANY_RECIPIENTS",
    "INVALID_RECIPIENT",
    "NOT_A_MEMBER",
]

# The problem ``code``s of the audit log. ``INVALID_QUERY`` names a bad filter
# or cursor, ``INVALID_FILTER`` a bad time (400); ``FILTER_BY_MEMBER`` (422):
# the organization has more than 1,000 members, so filter by ``member_id`` or
# ``kind="action"``. A key whose own policy does not name ``audit_logs:Read``
# gets 403 ``ACCESS_DENIED``.
AuditLogErrorCode = Literal[
    "PRO_REQUIRED",
    "PRO_RENEWAL_REQUIRED",
    "AUDIT_LOG_UNAVAILABLE",
    "INVALID_QUERY",
    "INVALID_FILTER",
    "FILTER_BY_MEMBER",
]

# The problem ``code``s of Kubernetes cost insights. ``INVALID_COST_WINDOW``:
# ``from`` or ``to`` is not a day, ``from`` is not before ``to``, or they are
# more than 92 days apart; ``KUBERNETES_COST_WINDOW_TOO_LARGE`` (422): ask for
# a shorter window; ``KUBERNETES_COSTS_UNAVAILABLE`` (503): try again in a
# minute.
KubernetesCostErrorCode = Literal[
    "INVALID_COST_WINDOW",
    "INVALID_COST_GROUP_BY",
    "KUBERNETES_CLUSTER_NOT_FOUND",
    "KUBERNETES_COST_WINDOW_TOO_LARGE",
    "KUBERNETES_COSTS_UNAVAILABLE",
]

DNS_ERROR_CODES: FrozenSet[str] = frozenset(get_args(DNSErrorCode))
DOMAIN_ERROR_CODES: FrozenSet[str] = frozenset(get_args(DomainErrorCode))
REGISTRY_ERROR_CODES: FrozenSet[str] = frozenset(get_args(RegistryErrorCode))
IAM_ERROR_CODES: FrozenSet[str] = frozenset(get_args(IamErrorCode))
CERTIFICATE_ERROR_CODES: FrozenSet[str] = frozenset(get_args(CertificateErrorCode))
MIGRATE_ERROR_CODES: FrozenSet[str] = frozenset(get_args(MigrateErrorCode))
BILLING_ERROR_CODES: FrozenSet[str] = frozenset(get_args(BillingErrorCode))
GOAL_ERROR_CODES: FrozenSet[str] = frozenset(get_args(GoalErrorCode))
IMAGE_ERROR_CODES: FrozenSet[str] = frozenset(get_args(ImageErrorCode))
APP_ERROR_CODES: FrozenSet[str] = frozenset(get_args(AppErrorCode))
TUNNEL_ERROR_CODES: FrozenSet[str] = frozenset(get_args(TunnelErrorCode))
LOAD_BALANCER_ERROR_CODES: FrozenSet[str] = frozenset(get_args(LoadBalancerErrorCode))
DATABASE_ENGINE_ERROR_CODES: FrozenSet[str] = frozenset(get_args(DatabaseEngineErrorCode))
PRICING_ERROR_CODES: FrozenSet[str] = frozenset(get_args(PricingErrorCode))
ALERT_ERROR_CODES: FrozenSet[str] = frozenset(get_args(AlertErrorCode))
AUDIT_LOG_ERROR_CODES: FrozenSet[str] = frozenset(get_args(AuditLogErrorCode))
KUBERNETES_COST_ERROR_CODES: FrozenSet[str] = frozenset(get_args(KubernetesCostErrorCode))


class FieldError(TypedDict):
    """One invalid field of a ``422 VALIDATION_FAILED``."""

    field: str
    code: str
    message: str


class PantechError(Exception):
    """The base of every error the SDK raises."""


class APIError(PantechError):
    """The API answered with an error.

    Attributes mirror the problem document: ``status``, ``code`` (stable, for
    branching), ``title``, ``detail`` (plain language, safe to show),
    ``request_id`` (quote it to support) and ``errors`` (field errors on 422).
    """

    status: int
    code: str
    title: str
    detail: str
    request_id: Optional[str]
    errors: List[FieldError]
    type: Optional[str]
    headers: httpx.Headers
    body: Any

    def __init__(
        self,
        *,
        status: int,
        code: str = "",
        title: str = "",
        detail: str = "",
        request_id: Optional[str] = None,
        errors: Optional[List[FieldError]] = None,
        type: Optional[str] = None,
        headers: Optional[httpx.Headers] = None,
        body: Any = None,
    ) -> None:
        self.status = status
        self.code = code
        self.title = title
        self.detail = detail
        self.request_id = request_id
        self.errors = errors or []
        self.type = type
        self.headers = headers if headers is not None else httpx.Headers()
        self.body = body
        super().__init__(self._message())

    @property
    def status_code(self) -> int:
        """The HTTP status, under the name httpx uses."""
        return self.status

    # The problem's renewal fields, present on ``402 PRO_RENEWAL_REQUIRED``
    # (None otherwise). Amounts are whole minor units of ``currency``.

    @property
    def grace_until(self) -> Optional[str]:
        """When Pantech Pro lapses unless renewed (RFC 3339), on ``PRO_RENEWAL_REQUIRED``."""
        return _problem_str(self.body, "grace_until")

    @property
    def amount_needed_minor(self) -> Optional[int]:
        """How much more credit the renewal needs, in minor units of ``currency``."""
        return _problem_int(self.body, "amount_needed_minor")

    @property
    def total_minor(self) -> Optional[int]:
        """The renewal's total with VAT, in minor units of ``currency``."""
        return _problem_int(self.body, "total_minor")

    @property
    def credit_balance_minor(self) -> Optional[int]:
        """The organization's credit, in minor units of ``currency``."""
        return _problem_int(self.body, "credit_balance_minor")

    @property
    def currency(self) -> Optional[str]:
        """``NGN`` or ``USD``: the currency of the renewal amounts."""
        return _problem_str(self.body, "currency")

    def _message(self) -> str:
        text = self.detail if self.detail and not self._detail_repeats_fields() else self.title
        msg = f"{self.status}"
        if self.code:
            msg += f" {self.code}"
        if text:
            msg += f": {text}"
        for fe in self.errors:
            name = fe.get("field") or ""
            msg += f"; {name + ': ' if name else ''}{fe.get('message', '')} ({fe.get('code', '')})"
        if self.request_id:
            msg += f" (request_id: {self.request_id})"
        # The API serves no such path: usually a base_url without /public/v1.
        if self.status == 404 and self.code.endswith("NO_ROUTE"):
            msg += ". Check base_url: it must end in /public/v1, for example https://api.pantechdynamics.com/public/v1"
        return msg

    def _detail_repeats_fields(self) -> bool:
        # A 422's detail is built from its field errors, which are listed anyway.
        if not self.errors:
            return False
        parts = []
        for fe in self.errors:
            message = (fe.get("message") or "").strip().rstrip(".")
            parts.append(f"{fe['field']}: {message}" if fe.get("field") else message)
        return self.detail in ("One or more fields are invalid.", "; ".join(parts) + ".")


class BadRequestError(APIError):
    """400: the request was malformed, for example a bad filter value."""


class AuthenticationError(APIError):
    """401: the API key is missing, wrong, revoked or expired."""


class PaymentRequiredError(APIError):
    """402: not enough credit for this order, or a Pantech Pro feature without Pantech Pro.

    ``code`` is ``PRO_REQUIRED`` when the organization is not on Pantech Pro
    (monitoring and alerts, the audit log); it is bought on the console's
    Billing page (``PRO_BILLING_URL``). ``PRO_RENEWAL_REQUIRED``: Pro's renewal
    is unpaid and in its grace days; renew before ``grace_until``, and
    ``amount_needed_minor``, ``total_minor`` (with VAT), ``credit_balance_minor``
    and ``currency`` say what it takes.

    ``domains.wait_for_order`` also raises it for an order ``awaiting_payment``
    (in US dollars the saved card is charged the difference; in naira the user
    adds credit): ``payment_url`` is the page where the bank asks the user to
    confirm the card payment, when it does (None otherwise), and
    ``payment_expires_at`` when the order fails ``insufficient_credit`` unless
    paid. ``order`` is the order as the API returned it. All three are None
    for a 402 answer.
    """

    payment_url: Optional[str] = None
    payment_expires_at: Optional[str] = None
    order: Optional[Mapping[str, Any]] = None

    @classmethod
    def for_order(cls, kind: str, order: Mapping[str, Any]) -> PaymentRequiredError:
        """The error for an order waiting for a payment (no URL in the message: it is a payment link)."""
        expires = order.get("payment_expires_at")
        confirm = "The bank asks the user to confirm the card payment at payment_url. "
        err = cls(
            status=402,
            code="AWAITING_PAYMENT",
            title="Payment required",
            detail=(
                f"{kind} order {order.get('id', '')} is waiting for a payment: your credit does not cover it. "
                + (confirm if order.get("payment_url") else "")
                + "It must be paid"
                + (f" before {expires}" if expires else " within the hour")
                + "; the order goes on by itself once it is, and orders.retry_payment tries again at once."
            ),
        )
        err.payment_url = order.get("payment_url")
        err.payment_expires_at = expires
        err.order = order
        return err


class PermissionDeniedError(APIError):
    """403: the key or its member may not do this (``INSUFFICIENT_SCOPE``, ``AI_APPS_DISABLED``…)."""


class NotFoundError(APIError):
    """404: nothing with this id, or no such route (check ``base_url``)."""


class ConflictError(APIError):
    """409: the resource is not in a state that allows this, or the name is taken."""


class GoneError(APIError):
    """410: it existed but is gone for good, for example ``APP_CREDENTIALS_ALREADY_SHOWN``.

    A one-click app's password is returned once and deleted as it is
    returned; retrying cannot bring it back.
    """


class PreconditionFailedError(APIError):
    """412: the resource changed since you read it (``VERSION_CONFLICT``). Read it again and retry."""


class ValidationError(APIError):
    """422: one or more fields are invalid; see ``errors``."""


class RateLimitError(APIError):
    """429: too many requests. ``retry_after`` is the wait the API asked for, in seconds."""

    @property
    def retry_after(self) -> Optional[float]:
        return parse_retry_after(self.headers.get("retry-after"))


class InternalServerError(APIError):
    """5xx: something failed on the API's side. Retrying with the same Idempotency-Key is safe."""


class APIConnectionError(PantechError):
    """The request did not get an answer: DNS, TLS, a dropped connection."""

    def __init__(self, message: str = "Could not connect to the Pantech API.") -> None:
        super().__init__(message)


class APITimeoutError(APIConnectionError):
    """The request timed out."""

    def __init__(self, message: str = "The request to the Pantech API timed out.") -> None:
        super().__init__(message)


class WaitTimeoutError(PantechError, TimeoutError):
    """A wait helper gave up before the operation or order finished. It may still finish."""


class OperationFailedError(PantechError):
    """An operation finished with ``status: failed``. ``code`` and ``reason`` are safe to show."""

    def __init__(self, operation: Mapping[str, Any]) -> None:
        self.operation = operation
        failure: Mapping[str, Any] = operation.get("failure") or {}
        self.code: str = str(failure.get("code") or "")
        self.reason: str = str(failure.get("reason") or "")
        msg = f"Operation {operation.get('id', '')} failed"
        if self.code:
            msg += f": {self.code}"
        if self.reason:
            msg += f": {self.reason}"
        super().__init__(msg)


class OrderFailedError(PantechError):
    """An instance, database or domain order ended in ``failed`` or ``payment_failed``.

    ``code`` is the order's ``failure_code``, e.g. ``insufficient_credit``.
    """

    def __init__(self, kind: str, order: Mapping[str, Any]) -> None:
        self.order = order
        self.status: str = str(order.get("status") or "")
        self.code: str = str(order.get("failure_code") or "")
        what = "payment failed" if self.status == "payment_failed" else "failed"
        msg = f"{kind} order {order.get('id', '')} {what}"
        if self.code:
            msg += f": {self.code}"
        super().__init__(msg)


class CloudFailedError(PantechError):
    """A cloud connection's check or a scan ended ``failed``. ``code`` is stable; ``message`` says what to do."""

    def __init__(self, kind: str, resource: Mapping[str, Any]) -> None:
        self.kind = kind
        self.resource = resource
        failure: Mapping[str, Any] = resource.get("failure") or {}
        self.code: str = str(failure.get("code") or "")
        self.message: str = str(failure.get("message") or "")
        msg = f"Cloud {kind} {resource.get('id', '')} failed"
        if self.code:
            msg += f": {self.code}"
        if self.message:
            msg += f": {self.message}"
        super().__init__(msg)


class DNSFailedError(PantechError):
    """A DNS zone or record set ended ``failed`` (or the zone is being deleted).

    ``kind`` is ``zone`` or ``record``; ``code`` is its ``failure_code``, e.g.
    ``invalid_change`` or ``delegation_timeout``. A failed record change leaves
    its last good values answering.
    """

    def __init__(self, kind: str, resource: Mapping[str, Any]) -> None:
        self.kind = kind
        self.resource = resource
        status = str(resource.get("status") or "")
        self.code: str = str(resource.get("failure_code") or ("" if status == "failed" else status))
        if kind == "record":
            what = f"DNS record {resource.get('id', '')} ({resource.get('fqdn', '')} {resource.get('type', '')})"
        else:
            what = f"DNS zone {resource.get('id', '')} ({resource.get('name', '')})"
        msg = f"{what} {'failed' if status == 'failed' else 'is ' + status}"
        if self.code:
            msg += f": {self.code}"
        super().__init__(msg)


class CertificateFailedError(PantechError):
    """A certificate the SDK waited for ended ``failed``, ``revoked`` or ``expired``.

    ``code`` is its ``failure_code`` (e.g. ``validation_timeout``, ``caa_forbidden``), or the
    status when it has none.
    """

    def __init__(self, certificate: Mapping[str, Any]) -> None:
        self.certificate = certificate
        status = str(certificate.get("status") or "")
        self.code: str = str(certificate.get("failure_code") or status)
        names = certificate.get("names") or []
        first = names[0] if names else ""
        msg = f"Certificate {certificate.get('id', '')} ({first}) {status or 'failed'}"
        if self.code and self.code != status:
            msg += f": {self.code}"
        super().__init__(msg)


class MigrationProposalFailedError(PantechError):
    """An AI migration proposal the SDK waited for ended ``failed``.

    ``code`` is its ``failure_code``: ``round_limit``, ``time_limit``,
    ``model_unavailable``, ``invalid_proposal`` or ``interrupted``. Ask for a
    new proposal, or plan by hand.
    """

    def __init__(self, proposal: Mapping[str, Any]) -> None:
        self.proposal = proposal
        self.code: str = str(proposal.get("failure_code") or "")
        msg = f"Migration proposal {proposal.get('id', '')} failed"
        if self.code:
            msg += f": {self.code}"
        super().__init__(msg)


class WebhookVerificationError(PantechError):
    """A webhook delivery's ``Pantech-Signature`` did not verify. Reject the request."""


_STATUS_ERRORS: Dict[int, type] = {
    400: BadRequestError,
    401: AuthenticationError,
    402: PaymentRequiredError,
    403: PermissionDeniedError,
    404: NotFoundError,
    409: ConflictError,
    410: GoneError,
    412: PreconditionFailedError,
    422: ValidationError,
    429: RateLimitError,
}


def _problem_str(body: Any, name: str) -> Optional[str]:
    value = body.get(name) if isinstance(body, dict) else None
    return value if isinstance(value, str) and value else None


def _problem_int(body: Any, name: str) -> Optional[int]:
    value = body.get(name) if isinstance(body, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def parse_retry_after(value: Optional[str]) -> Optional[float]:
    """The delay-seconds form of Retry-After; the HTTP-date form is ignored."""
    if not value:
        return None
    try:
        seconds = float(value.strip())
    except ValueError:
        return None
    return seconds if seconds >= 0 else None


def make_api_error(response: httpx.Response) -> APIError:
    """Builds the right APIError subclass from an error response."""
    status = response.status_code
    body: Any = None
    try:
        body = response.json()
    except ValueError:
        body = response.text or None
    doc: Mapping[str, Any] = body if isinstance(body, dict) else {}
    errors: List[FieldError] = []
    for fe in doc.get("errors") or []:
        if isinstance(fe, dict):
            errors.append(
                FieldError(
                    field=str(fe.get("field") or ""),
                    code=str(fe.get("code") or ""),
                    message=str(fe.get("message") or ""),
                )
            )
    cls = _STATUS_ERRORS.get(status) or (InternalServerError if status >= 500 else APIError)
    err: APIError = cls(
        status=status,
        code=str(doc.get("code") or ""),
        title=str(doc.get("title") or response.reason_phrase or ""),
        detail=str(doc.get("detail") or ""),
        request_id=doc.get("request_id") or response.headers.get("x-request-id"),
        errors=errors,
        type=doc.get("type"),
        headers=response.headers,
        body=body,
    )
    return err
