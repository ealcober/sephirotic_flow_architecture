from __future__ import annotations
from dataclasses import dataclass
from typing import Generic, Literal, Protocol, TypeVar
from sfa.atziluth.axioms import SephirotNode

S = TypeVar("S")
I = TypeVar("I")
O = TypeVar("O")


class RotaPath(Protocol, Generic[I, O]):
    """Canal bidireccional con transformacion directa e inversa (Protocolo ROTA)."""
    @property
    def path_id(self) -> int: ...
    @property
    def origin(self) -> SephirotNode: ...
    @property
    def target(self) -> SephirotNode: ...
    def forward(self, data: I) -> O: ...
    def backward(self, data: O) -> I: ...


def verify_rota_roundtrip(path: RotaPath[I, O], sample: I) -> bool:
    """Verifica la propiedad algebraica de ida y vuelta: backward(forward(x)) == x."""
    return bool(path.backward(path.forward(sample)) == sample)


class ShinReconciler(Protocol, Generic[S]):
    """Operador Shin en Daat: asimilacion de errores de validacion en ciclo acotado."""
    def assimilate_entropy(self, candidate: S, errors: list[str], attempt: int) -> S: ...


@dataclass(frozen=True, slots=True)
class ValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()


DispatchStatus = Literal["committed", "rejected", "cas_conflict"]


@dataclass(frozen=True, slots=True)
class DispatchOutcome(Generic[S]):
    """Resultado detallado de un ciclo de despacho en SephiroticEngine."""
    accepted: bool
    status: DispatchStatus
    state: S
    version: int
