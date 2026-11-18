from __future__ import annotations
from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar
from sfa.atziluth.axioms import SephirotNode

S = TypeVar("S")
I = TypeVar("I")
O = TypeVar("O")


class RotaPath(Protocol, Generic[I, O]):
    """Par de middlewares inversos (Protocolo ROTA: F -| G)."""
    @property
    def path_id(self) -> int: ...
    @property
    def origin(self) -> SephirotNode: ...
    @property
    def target(self) -> SephirotNode: ...
    def forward(self, data: I) -> O: ...
    def backward(self, data: O) -> I: ...


class ShinReconciler(Protocol, Generic[S]):
    """Operador Shin en Daat: asimilacion de entropia y reconciliacion armonica."""
    def assimilate_entropy(self, candidate: S, errors: list[str], attempt: int) -> S: ...


@dataclass(frozen=True, slots=True)
class ValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()
