from __future__ import annotations
from contextvars import ContextVar
from dataclasses import dataclass
from enum import IntEnum
from multiprocessing.shared_memory import SharedMemory
from typing import Callable, Generic, Protocol, TypeVar

S = TypeVar("S")
I = TypeVar("I")
O = TypeVar("O")


class SephirotNode(IntEnum):
    """Las 10 Sefirot canonicas (indices 0..9 para alineacion Zero-GC)."""
    KETER = 0
    JOJMA = 1
    BINA = 2
    JESED = 3
    GUEVURA = 4
    TIFERET = 5
    NETSAJ = 6
    HOD = 7
    YESOD = 8
    MALJUT = 9


# DAAT: Bus contextual transversal efimero (no es una Sefira persistente)
DAAT_ABYSS_BUS: ContextVar[dict[str, object] | None] = ContextVar(
    "daat_abyss_bus", default=None
)


def get_daat_context() -> dict[str, object]:
    """Permite a cualquier nodo leer el contexto inyectado en Daat sin acoplamiento."""
    ctx = DAAT_ABYSS_BUS.get()
    if ctx is None:
        raise RuntimeError("Acceso a Daat fuera de un ciclo de ejecucion activo.")
    return ctx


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


class ZeroGCBuffer:
    """Superposicion fractal de 10 nodos por nivel sobre memoria contigua."""
    NODES_PER_TREE = 10

    def __init__(self, byte_size: int, name: str | None = None) -> None:
        self._shm = SharedMemory(create=True, size=byte_size, name=name)
        if self._shm.buf is None:
            raise RuntimeError("No se pudo asignar el buffer de memoria compartida.")
        self.view: memoryview = self._shm.buf
        self._slices: list[memoryview] = []

    def slice_fractal(self, level: int, node: SephirotNode, stride: int) -> memoryview:
        offset = ((1 << level) * self.NODES_PER_TREE + int(node)) * stride
        subview = self.view[offset : offset + stride]
        self._slices.append(subview)
        return subview

    def close(self) -> None:
        for s in self._slices:
            s.release()
        self._slices.clear()
        self.view.release()
        self._shm.close()
        self._shm.unlink()


class SephiroticEngine(Generic[S, I]):
    """Motor Sefirotico Determinista con convergencia en Tiferet."""
    def __init__(
        self,
        initial_state: S,
        jesed_mutate: Callable[[S, I], S],
        guevura_validate: Callable[[S, S], ValidationResult],
        shin_reconciler: ShinReconciler[S] | None = None,
        max_reconciliation_steps: int = 3,
    ) -> None:
        self._tiferet_state: S = initial_state
        self._hod_history: list[S] = []
        self._jesed = jesed_mutate
        self._guevura = guevura_validate
        self._shin = shin_reconciler
        self._max_steps = max_reconciliation_steps

    @property
    def state(self) -> S:
        return self._tiferet_state

    def dispatch(self, intent: I, daat_context: dict[str, object] | None = None) -> bool:
        token = DAAT_ABYSS_BUS.set(daat_context if daat_context is not None else {})
        try:
            candidate = self._jesed(self._tiferet_state, intent)

            for attempt in range(1, self._max_steps + 1):
                verdict = self._guevura(candidate, self._tiferet_state)
                if verdict.valid:
                    self._hod_history.append(self._tiferet_state)
                    self._tiferet_state = candidate
                    return True

                if self._shin is not None:
                    candidate = self._shin.assimilate_entropy(
                        candidate, list(verdict.errors), attempt
                    )
                else:
                    break

            return False
        finally:
            DAAT_ABYSS_BUS.reset(token)

    def undo(self) -> bool:
        if not self._hod_history:
            return False
        self._tiferet_state = self._hod_history.pop()
        return True
