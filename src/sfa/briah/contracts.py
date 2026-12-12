from __future__ import annotations
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Generic, Literal, Protocol, TypeVar
from sfa.atziluth.axioms import SephirotNode

S = TypeVar("S")
I = TypeVar("I")
O = TypeVar("O")


class RotaPath(Protocol, Generic[I, O]):
    @property
    def path_id(self) -> int: ...
    @property
    def origin(self) -> SephirotNode: ...
    @property
    def target(self) -> SephirotNode: ...
    def forward(self, data: I) -> O: ...
    def backward(self, data: O) -> I: ...


def verify_rota_roundtrip(path: RotaPath[I, O], sample: I) -> bool:
    """Checks `backward(forward(x)) == x` (left inverse) and `forward(backward(forward(x))) == forward(x)` (forward stability) for one sample."""
    enc = path.forward(sample)
    dec = path.backward(enc)
    return bool(dec == sample and path.forward(dec) == enc)


def verify_rota_laws(path: RotaPath[I, O], samples: Sequence[I]) -> bool:
    return all(verify_rota_roundtrip(path, x) for x in samples)


class ShinReconciler(Protocol, Generic[S]):
    def assimilate_entropy(self, candidate: S, errors: list[str], attempt: int) -> S: ...


@dataclass(frozen=True, slots=True)
class ValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()


DispatchStatus = Literal["committed", "rejected", "cas_conflict"]


@dataclass(frozen=True, slots=True)
class DispatchOutcome(Generic[S]):
    accepted: bool
    status: DispatchStatus
    state: S
    version: int
