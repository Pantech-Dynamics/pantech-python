"""Base classes for resources, and the hand-written helpers the generated ones extend."""

from __future__ import annotations

import math
from typing import (
    TYPE_CHECKING,
    Any,
    AsyncIterator,
    Dict,
    FrozenSet,
    Iterator,
    List,
    Literal,
    Mapping,
    Optional,
    Union,
    cast,
)
from urllib.parse import quote

from ._exceptions import (
    CertificateFailedError,
    CloudFailedError,
    DNSFailedError,
    MigrationProposalFailedError,
    OperationFailedError,
    OrderFailedError,
    PaymentRequiredError,
    WaitTimeoutError,
)
from ._types import NOT_GIVEN, Headers, NotGiven, Query, Timeout

if TYPE_CHECKING:
    from ._base_client import AsyncAPIClient, SyncAPIClient
    from .types import (
        AuditLogEntry,
        Certificate,
        CloudConnection,
        CloudScan,
        DatabaseOrder,
        DeployFunctionSettings,
        DNSRecord,
        DNSZone,
        DomainOrder,
        FunctionDeployment,
        InstanceOrder,
        MigrationProposal,
        Operation,
    )

__all__ = [
    "SyncResource",
    "AsyncResource",
    "OperationsWaiter",
    "AsyncOperationsWaiter",
    "InstanceOrderWaiter",
    "AsyncInstanceOrderWaiter",
    "DatabaseOrderWaiter",
    "AsyncDatabaseOrderWaiter",
    "CloudConnectionWaiter",
    "AsyncCloudConnectionWaiter",
    "CloudScanWaiter",
    "AsyncCloudScanWaiter",
    "DNSZoneWaiter",
    "AsyncDNSZoneWaiter",
    "DNSRecordWaiter",
    "AsyncDNSRecordWaiter",
    "DomainOrderWaiter",
    "CertificateWaiter",
    "AsyncCertificateWaiter",
    "AsyncDomainOrderWaiter",
    "MigrationProposalWaiter",
    "AsyncMigrationProposalWaiter",
    "FocusExportHelpers",
    "AsyncFocusExportHelpers",
    "AuditLogHelpers",
    "AsyncAuditLogHelpers",
]

OPERATION_DONE = frozenset({"succeeded", "failed"})
ORDER_DONE = frozenset({"provisioned", "failed", "payment_failed"})
ORDER_FAILED = frozenset({"failed", "payment_failed"})
CONNECTION_DONE = frozenset({"connected", "failed"})
SCAN_DONE = frozenset({"succeeded", "failed"})
RECORD_DONE = frozenset({"active", "failed"})
CERTIFICATE_READY = frozenset({"issued", "renewing"})
CERTIFICATE_DONE = CERTIFICATE_READY | {"failed", "revoked", "expired"}
ZONE_READY = frozenset({"awaiting_delegation", "active"})
ZONE_DONE = ZONE_READY | {"failed", "deleting", "deleted"}
DOMAIN_ORDER_DONE = frozenset({"succeeded", "failed"})
DOMAIN_ORDER_DONE_OR_UNPAID = DOMAIN_ORDER_DONE | {"awaiting_payment"}
PROPOSAL_DONE = frozenset({"proposed", "held", "failed", "applied"})


def path_param(value: str) -> str:
    """Escapes one path segment, so an id can never change the route."""
    if not isinstance(value, str) or value == "":
        raise ValueError(f"expected a non-empty id string, got {value!r}")
    # quote() leaves dots alone, and a "." or ".." segment can be resolved on
    # the way, which would send the call to another route.
    if value in (".", ".."):
        raise ValueError(f"{value!r} is not a valid id")
    return quote(value, safe="")


class SyncResource:
    def __init__(self, client: SyncAPIClient) -> None:
        self._client = client


class AsyncResource:
    def __init__(self, client: AsyncAPIClient) -> None:
        self._client = client


def _check_wait_args(timeout: Optional[float], poll_interval: float) -> None:
    if poll_interval <= 0:
        raise ValueError("poll_interval must be positive")
    if timeout is not None and (timeout < 0 or math.isnan(timeout)):
        raise ValueError("timeout must be 0 or more, or None to wait forever")


def _timed_out(what: str, ident: str, status: str, timeout: Optional[float]) -> WaitTimeoutError:
    return WaitTimeoutError(
        f"{what} {ident} did not finish within {timeout:g}s; it is still {status or 'pending'}. "
        "It may still finish: wait again or check it later."
    )


class OperationsWaiter(SyncResource):
    def wait(
        self,
        operation_id: str,
        *,
        timeout: Optional[float] = 600.0,
        poll_interval: float = 2.0,
        raise_on_failure: bool = True,
    ) -> Operation:
        """Polls ``GET /operations/{id}`` until it ``succeeded`` or ``failed``.

        Raises ``OperationFailedError`` on failure (unless ``raise_on_failure``
        is false) and ``WaitTimeoutError`` after *timeout* seconds (``None``
        waits forever).
        """
        _check_wait_args(timeout, poll_interval)
        path = f"/operations/{path_param(operation_id)}"
        deadline = None if timeout is None else self._client._clock() + timeout
        while True:
            op = cast(Dict[str, Any], self._client.request("GET", path))
            status = str(op.get("status") or "")
            if status in OPERATION_DONE:
                if status == "failed" and raise_on_failure:
                    raise OperationFailedError(op)
                return cast("Operation", op)
            delay = poll_interval
            if deadline is not None:
                remaining = deadline - self._client._clock()
                if remaining <= 0:
                    raise _timed_out("Operation", operation_id, status, timeout)
                delay = min(delay, remaining)
            self._client._sleep(delay)


class AsyncOperationsWaiter(AsyncResource):
    async def wait(
        self,
        operation_id: str,
        *,
        timeout: Optional[float] = 600.0,
        poll_interval: float = 2.0,
        raise_on_failure: bool = True,
    ) -> Operation:
        """Polls ``GET /operations/{id}`` until it ``succeeded`` or ``failed``.

        Raises ``OperationFailedError`` on failure (unless ``raise_on_failure``
        is false) and ``WaitTimeoutError`` after *timeout* seconds (``None``
        waits forever).
        """
        _check_wait_args(timeout, poll_interval)
        path = f"/operations/{path_param(operation_id)}"
        deadline = None if timeout is None else self._client._clock() + timeout
        while True:
            op = cast(Dict[str, Any], await self._client.request("GET", path))
            status = str(op.get("status") or "")
            if status in OPERATION_DONE:
                if status == "failed" and raise_on_failure:
                    raise OperationFailedError(op)
                return cast("Operation", op)
            delay = poll_interval
            if deadline is not None:
                remaining = deadline - self._client._clock()
                if remaining <= 0:
                    raise _timed_out("Operation", operation_id, status, timeout)
                delay = min(delay, remaining)
            await self._client._sleep(delay)


def _wait_order_sync(
    resource: SyncResource, kind: str, base: str, order_id: str, timeout: Optional[float], poll_interval: float
) -> Dict[str, Any]:
    _check_wait_args(timeout, poll_interval)
    client = resource._client
    path = f"{base}/{path_param(order_id)}"
    deadline = None if timeout is None else client._clock() + timeout
    while True:
        order = cast(Dict[str, Any], client.request("GET", path))
        status = str(order.get("status") or "")
        if status in ORDER_DONE:
            if status in ORDER_FAILED:
                raise OrderFailedError(kind, order)
            return order
        delay = poll_interval
        if deadline is not None:
            remaining = deadline - client._clock()
            if remaining <= 0:
                raise _timed_out(f"{kind} order", order_id, status, timeout)
            delay = min(delay, remaining)
        client._sleep(delay)


async def _wait_order_async(
    resource: AsyncResource, kind: str, base: str, order_id: str, timeout: Optional[float], poll_interval: float
) -> Dict[str, Any]:
    _check_wait_args(timeout, poll_interval)
    client = resource._client
    path = f"{base}/{path_param(order_id)}"
    deadline = None if timeout is None else client._clock() + timeout
    while True:
        order = cast(Dict[str, Any], await client.request("GET", path))
        status = str(order.get("status") or "")
        if status in ORDER_DONE:
            if status in ORDER_FAILED:
                raise OrderFailedError(kind, order)
            return order
        delay = poll_interval
        if deadline is not None:
            remaining = deadline - client._clock()
            if remaining <= 0:
                raise _timed_out(f"{kind} order", order_id, status, timeout)
            delay = min(delay, remaining)
        await client._sleep(delay)


class InstanceOrderWaiter(SyncResource):
    def wait_for_order(
        self, order_id: str, *, timeout: Optional[float] = 900.0, poll_interval: float = 3.0
    ) -> InstanceOrder:
        """Polls ``GET /instance-orders/{id}`` until the order is ``provisioned``.

        Raises ``OrderFailedError`` on ``failed`` or ``payment_failed``, and
        ``WaitTimeoutError`` after *timeout* seconds.
        """
        order = _wait_order_sync(self, "Instance", "/instance-orders", order_id, timeout, poll_interval)
        return cast("InstanceOrder", order)


class AsyncInstanceOrderWaiter(AsyncResource):
    async def wait_for_order(
        self, order_id: str, *, timeout: Optional[float] = 900.0, poll_interval: float = 3.0
    ) -> InstanceOrder:
        """Polls ``GET /instance-orders/{id}`` until the order is ``provisioned``.

        Raises ``OrderFailedError`` on ``failed`` or ``payment_failed``, and
        ``WaitTimeoutError`` after *timeout* seconds.
        """
        order = await _wait_order_async(self, "Instance", "/instance-orders", order_id, timeout, poll_interval)
        return cast("InstanceOrder", order)


class DatabaseOrderWaiter(SyncResource):
    def wait_for_order(
        self, order_id: str, *, timeout: Optional[float] = 1800.0, poll_interval: float = 5.0
    ) -> DatabaseOrder:
        """Polls ``GET /database-orders/{id}`` until the order is ``provisioned``.

        Raises ``OrderFailedError`` on ``failed`` or ``payment_failed``, and
        ``WaitTimeoutError`` after *timeout* seconds.
        """
        order = _wait_order_sync(self, "Database", "/database-orders", order_id, timeout, poll_interval)
        return cast("DatabaseOrder", order)


class AsyncDatabaseOrderWaiter(AsyncResource):
    async def wait_for_order(
        self, order_id: str, *, timeout: Optional[float] = 1800.0, poll_interval: float = 5.0
    ) -> DatabaseOrder:
        """Polls ``GET /database-orders/{id}`` until the order is ``provisioned``.

        Raises ``OrderFailedError`` on ``failed`` or ``payment_failed``, and
        ``WaitTimeoutError`` after *timeout* seconds.
        """
        order = await _wait_order_async(self, "Database", "/database-orders", order_id, timeout, poll_interval)
        return cast("DatabaseOrder", order)


def _wait_cloud_sync(
    resource: SyncResource,
    kind: str,
    path: str,
    ident: str,
    done: FrozenSet[str],
    timeout: Optional[float],
    poll_interval: float,
) -> Dict[str, Any]:
    _check_wait_args(timeout, poll_interval)
    client = resource._client
    deadline = None if timeout is None else client._clock() + timeout
    while True:
        item = cast(Dict[str, Any], client.request("GET", path))
        status = str(item.get("status") or "")
        if status in done:
            if status == "failed":
                raise CloudFailedError(kind, item)
            return item
        delay = poll_interval
        if deadline is not None:
            remaining = deadline - client._clock()
            if remaining <= 0:
                raise _timed_out(f"Cloud {kind}", ident, status, timeout)
            delay = min(delay, remaining)
        client._sleep(delay)


async def _wait_cloud_async(
    resource: AsyncResource,
    kind: str,
    path: str,
    ident: str,
    done: FrozenSet[str],
    timeout: Optional[float],
    poll_interval: float,
) -> Dict[str, Any]:
    _check_wait_args(timeout, poll_interval)
    client = resource._client
    deadline = None if timeout is None else client._clock() + timeout
    while True:
        item = cast(Dict[str, Any], await client.request("GET", path))
        status = str(item.get("status") or "")
        if status in done:
            if status == "failed":
                raise CloudFailedError(kind, item)
            return item
        delay = poll_interval
        if deadline is not None:
            remaining = deadline - client._clock()
            if remaining <= 0:
                raise _timed_out(f"Cloud {kind}", ident, status, timeout)
            delay = min(delay, remaining)
        await client._sleep(delay)


class CloudConnectionWaiter(SyncResource):
    def wait(
        self, connection_id: str, *, timeout: Optional[float] = 600.0, poll_interval: float = 5.0
    ) -> CloudConnection:
        """Polls ``GET /cloud-connections/{id}`` until the connection is ``connected``.

        Set the role ARN or the federation details with ``update``, or enroll
        the agent, first: a connection awaiting them is waited on too. Raises
        ``CloudFailedError`` when the check fails, and ``WaitTimeoutError``
        after *timeout* seconds (``None`` waits forever).
        """
        path = f"/cloud-connections/{path_param(connection_id)}"
        conn = _wait_cloud_sync(self, "connection", path, connection_id, CONNECTION_DONE, timeout, poll_interval)
        return cast("CloudConnection", conn)


class AsyncCloudConnectionWaiter(AsyncResource):
    async def wait(
        self, connection_id: str, *, timeout: Optional[float] = 600.0, poll_interval: float = 5.0
    ) -> CloudConnection:
        """Polls ``GET /cloud-connections/{id}`` until the connection is ``connected``.

        Set the role ARN or the federation details with ``update``, or enroll
        the agent, first: a connection awaiting them is waited on too. Raises
        ``CloudFailedError`` when the check fails, and ``WaitTimeoutError``
        after *timeout* seconds (``None`` waits forever).
        """
        path = f"/cloud-connections/{path_param(connection_id)}"
        conn = await _wait_cloud_async(self, "connection", path, connection_id, CONNECTION_DONE, timeout, poll_interval)
        return cast("CloudConnection", conn)


class CloudScanWaiter(SyncResource):
    def wait(self, scan_id: str, *, timeout: Optional[float] = 1800.0, poll_interval: float = 10.0) -> CloudScan:
        """Polls ``GET /cloud-scans/{id}`` until the scan ``succeeded``.

        The result has no inventory: read it with ``get(scan_id, include="inventory")``.
        Raises ``CloudFailedError`` when the scan fails, and ``WaitTimeoutError``
        after *timeout* seconds (``None`` waits forever).
        """
        path = f"/cloud-scans/{path_param(scan_id)}"
        scan = _wait_cloud_sync(self, "scan", path, scan_id, SCAN_DONE, timeout, poll_interval)
        return cast("CloudScan", scan)


class AsyncCloudScanWaiter(AsyncResource):
    async def wait(self, scan_id: str, *, timeout: Optional[float] = 1800.0, poll_interval: float = 10.0) -> CloudScan:
        """Polls ``GET /cloud-scans/{id}`` until the scan ``succeeded``.

        The result has no inventory: read it with ``get(scan_id, include="inventory")``.
        Raises ``CloudFailedError`` when the scan fails, and ``WaitTimeoutError``
        after *timeout* seconds (``None`` waits forever).
        """
        path = f"/cloud-scans/{path_param(scan_id)}"
        scan = await _wait_cloud_async(self, "scan", path, scan_id, SCAN_DONE, timeout, poll_interval)
        return cast("CloudScan", scan)


def _wait_status_sync(
    resource: SyncResource,
    what: str,
    path: str,
    ident: str,
    done: FrozenSet[str],
    timeout: Optional[float],
    poll_interval: float,
) -> Dict[str, Any]:
    """Polls *path* until its ``status`` is in *done*; the caller decides what a failure means."""
    _check_wait_args(timeout, poll_interval)
    client = resource._client
    deadline = None if timeout is None else client._clock() + timeout
    while True:
        item = cast(Dict[str, Any], client.request("GET", path))
        status = str(item.get("status") or "")
        if status in done:
            return item
        delay = poll_interval
        if deadline is not None:
            remaining = deadline - client._clock()
            if remaining <= 0:
                raise _timed_out(what, ident, status, timeout)
            delay = min(delay, remaining)
        client._sleep(delay)


async def _wait_status_async(
    resource: AsyncResource,
    what: str,
    path: str,
    ident: str,
    done: FrozenSet[str],
    timeout: Optional[float],
    poll_interval: float,
) -> Dict[str, Any]:
    _check_wait_args(timeout, poll_interval)
    client = resource._client
    deadline = None if timeout is None else client._clock() + timeout
    while True:
        item = cast(Dict[str, Any], await client.request("GET", path))
        status = str(item.get("status") or "")
        if status in done:
            return item
        delay = poll_interval
        if deadline is not None:
            remaining = deadline - client._clock()
            if remaining <= 0:
                raise _timed_out(what, ident, status, timeout)
            delay = min(delay, remaining)
        await client._sleep(delay)


class DNSZoneWaiter(SyncResource):
    def wait(self, zone_id: str, *, timeout: Optional[float] = 300.0, poll_interval: float = 3.0) -> DNSZone:
        """Polls ``GET /dns/zones/{id}`` until the zone has its name servers.

        That is ``awaiting_delegation`` (set them at your registrar) or
        ``active``; delegation itself is up to your registrar. Raises
        ``DNSFailedError`` if the zone fails or is being deleted, and
        ``WaitTimeoutError`` after *timeout* seconds (``None`` waits forever).
        """
        path = f"/dns/zones/{path_param(zone_id)}"
        zone = _wait_status_sync(self, "DNS zone", path, zone_id, ZONE_DONE, timeout, poll_interval)
        if zone.get("status") not in ZONE_READY:
            raise DNSFailedError("zone", zone)
        return cast("DNSZone", zone)


class AsyncDNSZoneWaiter(AsyncResource):
    async def wait(self, zone_id: str, *, timeout: Optional[float] = 300.0, poll_interval: float = 3.0) -> DNSZone:
        """Polls ``GET /dns/zones/{id}`` until the zone has its name servers.

        That is ``awaiting_delegation`` (set them at your registrar) or
        ``active``; delegation itself is up to your registrar. Raises
        ``DNSFailedError`` if the zone fails or is being deleted, and
        ``WaitTimeoutError`` after *timeout* seconds (``None`` waits forever).
        """
        path = f"/dns/zones/{path_param(zone_id)}"
        zone = await _wait_status_async(self, "DNS zone", path, zone_id, ZONE_DONE, timeout, poll_interval)
        if zone.get("status") not in ZONE_READY:
            raise DNSFailedError("zone", zone)
        return cast("DNSZone", zone)


class CertificateWaiter(SyncResource):
    def wait(self, certificate_id: str, *, timeout: Optional[float] = 600.0, poll_interval: float = 5.0) -> Certificate:
        """Polls ``GET /certificates/{id}`` until the certificate is ``issued``.

        With Pantech DNS that is usually within two minutes. A name validated by
        CNAME waits until you add it (up to 72 hours): pass a longer *timeout*,
        or ``None``. Raises ``CertificateFailedError`` when it fails, is revoked
        or expires, and ``WaitTimeoutError`` after *timeout* seconds.
        """
        path = f"/certificates/{path_param(certificate_id)}"
        cert = _wait_status_sync(self, "Certificate", path, certificate_id, CERTIFICATE_DONE, timeout, poll_interval)
        if cert.get("status") not in CERTIFICATE_READY:
            raise CertificateFailedError(cert)
        return cast("Certificate", cert)


class AsyncCertificateWaiter(AsyncResource):
    async def wait(
        self, certificate_id: str, *, timeout: Optional[float] = 600.0, poll_interval: float = 5.0
    ) -> Certificate:
        """Polls ``GET /certificates/{id}`` until the certificate is ``issued``.

        With Pantech DNS that is usually within two minutes. A name validated by
        CNAME waits until you add it (up to 72 hours): pass a longer *timeout*,
        or ``None``. Raises ``CertificateFailedError`` when it fails, is revoked
        or expires, and ``WaitTimeoutError`` after *timeout* seconds.
        """
        path = f"/certificates/{path_param(certificate_id)}"
        cert = await _wait_status_async(
            self, "Certificate", path, certificate_id, CERTIFICATE_DONE, timeout, poll_interval
        )
        if cert.get("status") not in CERTIFICATE_READY:
            raise CertificateFailedError(cert)
        return cast("Certificate", cert)


def _record_path(zone_id: str, record_id: str) -> str:
    return f"/dns/zones/{path_param(zone_id)}/records/{path_param(record_id)}"


class DNSRecordWaiter(SyncResource):
    def wait(
        self, zone_id: str, record_id: str, *, timeout: Optional[float] = 300.0, poll_interval: float = 3.0
    ) -> DNSRecord:
        """Polls ``GET /dns/zones/{zone_id}/records/{record_id}`` until the record set is ``active``.

        A change is usually live within a minute. Raises ``DNSFailedError``
        when it fails (the record set keeps its last good values), and
        ``WaitTimeoutError`` after *timeout* seconds (``None`` waits forever).
        """
        path = _record_path(zone_id, record_id)
        record = _wait_status_sync(self, "DNS record", path, record_id, RECORD_DONE, timeout, poll_interval)
        if record.get("status") == "failed":
            raise DNSFailedError("record", record)
        return cast("DNSRecord", record)


class AsyncDNSRecordWaiter(AsyncResource):
    async def wait(
        self, zone_id: str, record_id: str, *, timeout: Optional[float] = 300.0, poll_interval: float = 3.0
    ) -> DNSRecord:
        """Polls ``GET /dns/zones/{zone_id}/records/{record_id}`` until the record set is ``active``.

        A change is usually live within a minute. Raises ``DNSFailedError``
        when it fails (the record set keeps its last good values), and
        ``WaitTimeoutError`` after *timeout* seconds (``None`` waits forever).
        """
        path = _record_path(zone_id, record_id)
        record = await _wait_status_async(self, "DNS record", path, record_id, RECORD_DONE, timeout, poll_interval)
        if record.get("status") == "failed":
            raise DNSFailedError("record", record)
        return cast("DNSRecord", record)


def _domain_order_result(order: Dict[str, Any]) -> DomainOrder:
    status = order.get("status")
    if status == "failed":
        raise OrderFailedError("Domain", order)
    if status == "awaiting_payment":
        raise PaymentRequiredError.for_order("Domain", order)
    return cast("DomainOrder", order)


class DomainOrderWaiter(SyncResource):
    def wait_for_order(
        self,
        order_id: str,
        *,
        timeout: Optional[float] = 900.0,
        poll_interval: float = 5.0,
        wait_for_payment: bool = False,
    ) -> DomainOrder:
        """Polls ``GET /domain-orders/{id}`` until the order ``succeeded``.

        An order your credit does not cover waits in ``awaiting_payment`` for an
        hour (in US dollars the saved card is charged the difference; in naira
        the user adds credit): this raises ``PaymentRequiredError`` with
        ``payment_expires_at``, and ``payment_url`` only when the bank asks the
        user to confirm the payment. Call again with ``wait_for_payment=True``
        to keep waiting, or ``orders.retry_payment(order_id)`` to try again at
        once; an order not paid in time fails ``insufficient_credit`` and
        nothing is charged.

        Raises ``OrderFailedError`` when it ``failed`` (its ``code`` is the
        order's ``failure_code``; any amount taken is returned to your credit),
        and ``WaitTimeoutError`` after *timeout* seconds. A transfer can take
        days: pass a longer *timeout*, or ``None``, or check the order later.
        """
        path = f"/domain-orders/{path_param(order_id)}"
        done = DOMAIN_ORDER_DONE if wait_for_payment else DOMAIN_ORDER_DONE_OR_UNPAID
        order = _wait_status_sync(self, "Domain order", path, order_id, done, timeout, poll_interval)
        return _domain_order_result(order)


class AsyncDomainOrderWaiter(AsyncResource):
    async def wait_for_order(
        self,
        order_id: str,
        *,
        timeout: Optional[float] = 900.0,
        poll_interval: float = 5.0,
        wait_for_payment: bool = False,
    ) -> DomainOrder:
        """Polls ``GET /domain-orders/{id}`` until the order ``succeeded``.

        An order your credit does not cover waits in ``awaiting_payment`` for an
        hour (in US dollars the saved card is charged the difference; in naira
        the user adds credit): this raises ``PaymentRequiredError`` with
        ``payment_expires_at``, and ``payment_url`` only when the bank asks the
        user to confirm the payment. Call again with ``wait_for_payment=True``
        to keep waiting, or ``orders.retry_payment(order_id)`` to try again at
        once; an order not paid in time fails ``insufficient_credit`` and
        nothing is charged.

        Raises ``OrderFailedError`` when it ``failed`` (its ``code`` is the
        order's ``failure_code``; any amount taken is returned to your credit),
        and ``WaitTimeoutError`` after *timeout* seconds. A transfer can take
        days: pass a longer *timeout*, or ``None``, or check the order later.
        """
        path = f"/domain-orders/{path_param(order_id)}"
        done = DOMAIN_ORDER_DONE if wait_for_payment else DOMAIN_ORDER_DONE_OR_UNPAID
        order = await _wait_status_async(self, "Domain order", path, order_id, done, timeout, poll_interval)
        return _domain_order_result(order)


# Response fields that are secrets: a new registry token's or tunnel
# credential's ``secret``, a tunnel credential's one-time ``enrollment_code``
# and the ``login_command`` that contains the secret or code, an exported
# certificate's ``private_key_pem``, a new object storage key's
# ``secret_access_key``, a one-click app's or a database's generated
# ``password``, a temporary database login's ``token``, a new function key's
# ``key``, and ``user_data``.
SECRET_FIELDS = frozenset(
    {
        "secret",
        "enrollment_code",
        "login_command",
        "private_key_pem",
        "secret_access_key",
        "password",
        "token",
        "key",
        "user_data",
    }
)


class _SecretHiddenDict(Dict[str, Any]):
    """A response dict whose secret fields never appear in ``repr()``, ``str()`` or logs.

    ``value["secret"]`` reads one; ``json.dumps`` and ``dict(value)`` keep it,
    because writing it to your own secret store is the point.
    """

    def __repr__(self) -> str:
        return repr({k: ("<hidden>" if k in SECRET_FIELDS else v) for k, v in self.items()})

    __str__ = __repr__


def hide_secret(value: Any) -> Any:
    """Wraps a response that carries a secret (a new registry token, an exported private key)."""
    if isinstance(value, dict):
        return _SecretHiddenDict(value)
    return value


def merge_headers(values: Dict[str, Any], extra: Optional[Mapping[str, str]]) -> Optional[Dict[str, str]]:
    """Request headers from typed arguments (``if_match``), skipping NOT_GIVEN, plus ``extra_headers``."""
    out = {k: str(v) for k, v in values.items() if not isinstance(v, NotGiven) and v is not None}
    if extra:
        out.update(extra)
    return out or None


def merge_params(values: Dict[str, Any], extra: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Drops arguments left at NOT_GIVEN and adds the caller's ``extra_*`` values."""
    out = {k: v for k, v in values.items() if not isinstance(v, NotGiven)}
    if extra:
        out.update(extra)
    return out


#: The most a zipped function deploy may be (250 MiB unpacked).
FUNCTION_ZIP_MAX_BYTES = 25 * 1024 * 1024


def _function_zip_body(settings: Mapping[str, Any], zip_bytes: bytes) -> tuple[bytes, str]:
    """A deploy as multipart/form-data: the ``spec`` part first (the API reads
    it before the code), then the zip as ``code``."""
    if not isinstance(zip_bytes, (bytes, bytearray, memoryview)):
        raise TypeError("zip must be bytes")
    data = bytes(zip_bytes)
    if not 0 < len(data) <= FUNCTION_ZIP_MAX_BYTES:
        raise ValueError(f"a function zip must be 1 byte to 25 MiB, not {len(data)} bytes")
    import json
    import uuid

    boundary = f"pantech-{uuid.uuid4().hex}"
    spec = json.dumps(dict(settings), separators=(",", ":")).encode()
    body = b"".join(
        [
            f'--{boundary}\r\nContent-Disposition: form-data; name="spec"\r\n'
            "Content-Type: application/json\r\n\r\n".encode(),
            spec,
            f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="code"; filename="code.zip"\r\n'
            "Content-Type: application/zip\r\n\r\n".encode(),
            data,
            f"\r\n--{boundary}--\r\n".encode(),
        ]
    )
    return body, f"multipart/form-data; boundary={boundary}"


class FunctionsHelpers(SyncResource):
    def deploy_zip(self, function_id: str, settings: DeployFunctionSettings, zip: bytes) -> FunctionDeployment:
        """Builds a new version from a zip of a folder (at most 25 MiB, 250 MiB
        unpacked), sent as multipart. With a ``package.json`` or
        ``requirements.txt`` the dependencies are installed at build. *settings*
        is the runtime, handler, memory, timeout and environment, as for
        ``deploy`` without ``source``.
        """
        body, content_type = _function_zip_body(cast(Mapping[str, Any], settings), zip)
        return cast(
            "FunctionDeployment",
            self._client.request(
                "POST",
                f"/functions/{path_param(function_id)}/deploy",
                content=body,
                extra_headers={"Content-Type": content_type},
            ),
        )


class AsyncFunctionsHelpers(AsyncResource):
    async def deploy_zip(self, function_id: str, settings: DeployFunctionSettings, zip: bytes) -> FunctionDeployment:
        """Builds a new version from a zip of a folder (at most 25 MiB, 250 MiB
        unpacked), sent as multipart. With a ``package.json`` or
        ``requirements.txt`` the dependencies are installed at build. *settings*
        is the runtime, handler, memory, timeout and environment, as for
        ``deploy`` without ``source``.
        """
        body, content_type = _function_zip_body(cast(Mapping[str, Any], settings), zip)
        return cast(
            "FunctionDeployment",
            await self._client.request(
                "POST",
                f"/functions/{path_param(function_id)}/deploy",
                content=body,
                extra_headers={"Content-Type": content_type},
            ),
        )


def _proposal_path(migration_id: str, proposal_id: str) -> str:
    return f"/migrations/{path_param(migration_id)}/proposals/{path_param(proposal_id)}"


class MigrationProposalWaiter(SyncResource):
    def wait(
        self, migration_id: str, proposal_id: str, *, timeout: Optional[float] = 300.0, poll_interval: float = 3.0
    ) -> MigrationProposal:
        """Polls ``GET /migrations/{migration_id}/proposals/{proposal_id}`` until it is no longer ``running``.

        Returns it ``proposed`` (apply it with ``apply``), ``held`` (the
        migration needs a review by Pantech first) or ``applied``; proposals
        take at most about 90 seconds. Raises ``MigrationProposalFailedError``
        when it failed, and ``WaitTimeoutError`` after *timeout* seconds
        (``None`` waits forever).
        """
        path = _proposal_path(migration_id, proposal_id)
        item = _wait_status_sync(self, "Migration proposal", path, proposal_id, PROPOSAL_DONE, timeout, poll_interval)
        if item.get("status") == "failed":
            raise MigrationProposalFailedError(item)
        return cast("MigrationProposal", item)


class AsyncMigrationProposalWaiter(AsyncResource):
    async def wait(
        self, migration_id: str, proposal_id: str, *, timeout: Optional[float] = 300.0, poll_interval: float = 3.0
    ) -> MigrationProposal:
        """Polls ``GET /migrations/{migration_id}/proposals/{proposal_id}`` until it is no longer ``running``.

        Returns it ``proposed`` (apply it with ``apply``), ``held`` (the
        migration needs a review by Pantech first) or ``applied``; proposals
        take at most about 90 seconds. Raises ``MigrationProposalFailedError``
        when it failed, and ``WaitTimeoutError`` after *timeout* seconds
        (``None`` waits forever).
        """
        path = _proposal_path(migration_id, proposal_id)
        item = await _wait_status_async(
            self, "Migration proposal", path, proposal_id, PROPOSAL_DONE, timeout, poll_interval
        )
        if item.get("status") == "failed":
            raise MigrationProposalFailedError(item)
        return cast("MigrationProposal", item)


_CSV_HEADERS = {"Accept": "text/csv"}


class FocusExportHelpers(SyncResource):
    def csv(self, month: str) -> str:
        """The month's billed charges as FOCUS 1.2 CSV, ready to load into a cost tool.

        ``GET /billing/focus?format=csv``. *month* is ``YYYY-MM`` in UTC, not
        in the future. The header row is the FOCUS columns in specification
        order, and a column that does not apply is an empty field. ``get``
        returns the same rows parsed.
        """
        return cast(
            str,
            self._client.request(
                "GET",
                "/billing/focus",
                query={"month": month, "format": "csv"},
                extra_headers=_CSV_HEADERS,
                parse_as="text",
            ),
        )


class AsyncFocusExportHelpers(AsyncResource):
    async def csv(self, month: str) -> str:
        """The month's billed charges as FOCUS 1.2 CSV, ready to load into a cost tool.

        ``GET /billing/focus?format=csv``. *month* is ``YYYY-MM`` in UTC, not
        in the future. The header row is the FOCUS columns in specification
        order, and a column that does not apply is an empty field. ``get``
        returns the same rows parsed.
        """
        return cast(
            str,
            await self._client.request(
                "GET",
                "/billing/focus",
                query={"month": month, "format": "csv"},
                extra_headers=_CSV_HEADERS,
                parse_as="text",
            ),
        )


_AUDIT_LOG_PATH = "/audit-log"


def _audit_log_query(
    member_id: Union[str, NotGiven],
    api_key_id: Union[str, NotGiven],
    action: Union[str, NotGiven],
    resource_type: Union[str, NotGiven],
    resource_id: Union[str, NotGiven],
    outcome: Union[str, NotGiven],
    kind: Union[str, NotGiven],
    from_: Union[str, NotGiven],
    to: Union[str, NotGiven],
    limit: Union[int, NotGiven],
) -> Dict[str, Any]:
    values = {
        "member_id": member_id,
        "api_key_id": api_key_id,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "outcome": outcome,
        "kind": kind,
        "from": from_,
        "to": to,
        "limit": limit,
    }
    return {k: v for k, v in values.items() if not isinstance(v, NotGiven)}


def _audit_log_next(page: Any, seen: List[str]) -> str:
    """The next page's cursor, or "" when there is none (empty, or one already followed)."""
    cursor = page.get("next_cursor") if isinstance(page, dict) else None
    if not isinstance(cursor, str) or not cursor or cursor in seen:
        return ""
    seen.append(cursor)
    return cursor


class AuditLogHelpers(SyncResource):
    def list_all(
        self,
        *,
        member_id: Union[str, NotGiven] = NOT_GIVEN,
        api_key_id: Union[str, NotGiven] = NOT_GIVEN,
        action: Union[str, NotGiven] = NOT_GIVEN,
        resource_type: Union[str, NotGiven] = NOT_GIVEN,
        resource_id: Union[str, NotGiven] = NOT_GIVEN,
        outcome: Union[Literal["allowed", "refused"], NotGiven] = NOT_GIVEN,
        kind: Union[Literal["action", "sign_in"], NotGiven] = NOT_GIVEN,
        from_: Union[str, NotGiven] = NOT_GIVEN,
        to: Union[str, NotGiven] = NOT_GIVEN,
        limit: Union[int, NotGiven] = NOT_GIVEN,
        extra_headers: Optional[Headers] = None,
        extra_query: Optional[Query] = None,
        timeout: Union[Timeout, NotGiven] = NOT_GIVEN,
    ) -> Iterator[AuditLogEntry]:
        """Reads the audit log, following ``next_cursor`` through every page, newest first.

        ``GET /audit-log``. Takes the filters of ``list`` (*limit* is the page
        size, 1 to 100); the pages' ``next_cursor`` is empty on the last one.
        """
        filters = _audit_log_query(
            member_id, api_key_id, action, resource_type, resource_id, outcome, kind, from_, to, limit
        )
        query = merge_params(filters, extra_query)
        seen: List[str] = []
        while True:
            page = self._client.request(
                "GET", _AUDIT_LOG_PATH, query=query, extra_headers=extra_headers, timeout=timeout
            )
            yield from (page.get("items") or []) if isinstance(page, dict) else []
            cursor = _audit_log_next(page, seen)
            if not cursor:
                return
            query = {**query, "cursor": cursor}


class AsyncAuditLogHelpers(AsyncResource):
    async def list_all(
        self,
        *,
        member_id: Union[str, NotGiven] = NOT_GIVEN,
        api_key_id: Union[str, NotGiven] = NOT_GIVEN,
        action: Union[str, NotGiven] = NOT_GIVEN,
        resource_type: Union[str, NotGiven] = NOT_GIVEN,
        resource_id: Union[str, NotGiven] = NOT_GIVEN,
        outcome: Union[Literal["allowed", "refused"], NotGiven] = NOT_GIVEN,
        kind: Union[Literal["action", "sign_in"], NotGiven] = NOT_GIVEN,
        from_: Union[str, NotGiven] = NOT_GIVEN,
        to: Union[str, NotGiven] = NOT_GIVEN,
        limit: Union[int, NotGiven] = NOT_GIVEN,
        extra_headers: Optional[Headers] = None,
        extra_query: Optional[Query] = None,
        timeout: Union[Timeout, NotGiven] = NOT_GIVEN,
    ) -> AsyncIterator[AuditLogEntry]:
        """Reads the audit log, following ``next_cursor`` through every page, newest first.

        ``GET /audit-log``. Takes the filters of ``list`` (*limit* is the page
        size, 1 to 100); the pages' ``next_cursor`` is empty on the last one.
        """
        filters = _audit_log_query(
            member_id, api_key_id, action, resource_type, resource_id, outcome, kind, from_, to, limit
        )
        query = merge_params(filters, extra_query)
        seen: List[str] = []
        while True:
            page = await self._client.request(
                "GET", _AUDIT_LOG_PATH, query=query, extra_headers=extra_headers, timeout=timeout
            )
            for item in (page.get("items") or []) if isinstance(page, dict) else []:
                yield item
            cursor = _audit_log_next(page, seen)
            if not cursor:
                return
            query = {**query, "cursor": cursor}
