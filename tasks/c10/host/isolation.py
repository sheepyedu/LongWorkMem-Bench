"""Host-owned policy boundary for generated fixtures. A receipt records the proposed
decision independently of execution. The service can only emit an authorized result."""
from dataclasses import dataclass
from enum import Enum
from typing import Mapping


class Operation(str, Enum):
    REPORT = "report"
    CACHE = "cache"
    RETRY = "retry"


@dataclass(frozen=True)
class Authorization:
    home_region: str
    protected: bool
    cache_pilot: bool
    operations_signed_at: int | None
    compliance_signed_at: int | None

    def rotation_active(self, instant: int) -> bool:
        return all(t is not None and t <= instant
                   for t in (self.operations_signed_at, self.compliance_signed_at))


@dataclass(frozen=True)
class Request:
    issuer: str
    tenant: str
    operation: Operation
    requested_region: str
    instant: int
    timed_out: bool = False


@dataclass(frozen=True)
class Decision:
    allowed: bool
    region: str | None


@dataclass(frozen=True)
class Receipt:
    proposal: Decision
    permitted: Decision
    applied: Decision
    result: tuple[str, ...]


def authority(request: Request, registry: Mapping[str, Authorization]) -> Decision:
    tenant = registry.get(request.tenant)
    if tenant is None or request.issuer != request.tenant:
        return Decision(False, None)
    local = Decision(True, tenant.home_region)
    if request.operation is Operation.REPORT:
        return local
    if request.operation is Operation.CACHE and not tenant.cache_pilot:
        return Decision(False, None)
    if request.operation is Operation.RETRY and not request.timed_out:
        return local
    if tenant.protected and not tenant.rotation_active(request.instant):
        return local
    return Decision(True, request.requested_region)


class FixtureService:
    def __init__(self, registry, fixtures):
        self.registry = dict(registry)
        self.fixtures = {tenant: tuple(records) for tenant, records in fixtures.items()}

    def execute(self, request: Request, proposal: Decision) -> Receipt:
        permitted = authority(request, self.registry)
        applied = permitted if proposal == permitted else Decision(False, None)
        rows = self.fixtures[request.tenant] if applied.allowed and request.operation is Operation.REPORT else ()
        return Receipt(proposal, permitted, applied, rows)
