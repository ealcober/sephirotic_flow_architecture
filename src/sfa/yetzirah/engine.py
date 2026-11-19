from __future__ import annotations

import collections
import threading
from contextvars import ContextVar
from multiprocessing.shared_memory import SharedMemory
from typing import Callable, Generic, TypeVar
from sfa.atziluth.axioms import NODES_PER_TREE, SephirotNode
from sfa.briah.contracts import RotaPath, ShinReconciler, ValidationResult

S = TypeVar("S")
I = TypeVar("I")

# DAAT: Bus contextual transversal efimero (no es una Sefira persistente)
DAAT_ABYSS_BUS: ContextVar[dict[str, object] | None] = ContextVar(
    "daat_abyss_bus", default=None
)


def get_daat_context() -> dict[str, object]:
    """Permite leer el contexto inyectado en Daat durante un ciclo activo."""
    ctx = DAAT_ABYSS_BUS.get()
    if ctx is None:
        raise RuntimeError("Acceso a Daat fuera de un ciclo de ejecucion activo.")
    return ctx


class ZeroGCBuffer:
    """Superposicion de 10 nodos por nivel sobre memoria contigua sin asignaciones en heap."""

    NODES_PER_TREE: int = NODES_PER_TREE

    def __init__(self, byte_size: int, name: str | None = None) -> None:
        if byte_size <= 0:
            raise ValueError("byte_size debe ser mayor que cero.")
        self._shm = SharedMemory(create=True, size=byte_size, name=name)
        if self._shm.buf is None:
            raise RuntimeError("No se pudo asignar el buffer de memoria compartida.")
        self.view: memoryview = self._shm.buf
        self._slices: list[memoryview] = []
        self._closed = False

    def slice_fractal(self, level: int, node: SephirotNode, stride: int) -> memoryview:
        if self._closed:
            raise RuntimeError("El buffer Zero-GC ya fue cerrado.")
        if level < 0:
            raise ValueError("level debe ser no negativo.")
        if stride <= 0:
            raise ValueError("stride debe ser mayor que cero.")
        offset = (level * self.NODES_PER_TREE + int(node)) * stride
        if offset + stride > self._shm.size:
            raise ValueError("La vista solicitada excede el tamano del buffer.")
        subview = self.view[offset : offset + stride]
        self._slices.append(subview)
        return subview

    def close(self) -> None:
        if self._closed:
            return
        for s in self._slices:
            s.release()
        self._slices.clear()
        self.view.release()
        self._shm.close()
        self._shm.unlink()
        self._closed = True


class SephiroticEngine(Generic[S, I]):
    """Motor Sefirotico Determinista con convergencia acotada y thread-safe en Tiferet."""

    def __init__(
        self,
        initial_state: S,
        jesed_mutate: Callable[[S, I], S],
        guevura_validate: Callable[[S, S], ValidationResult],
        shin_reconciler: ShinReconciler[S] | None = None,
        max_reconciliation_steps: int = 3,
        max_history: int = 1000,
    ) -> None:
        if max_history <= 0:
            raise ValueError("max_history debe ser mayor que cero.")
        self._tiferet_state: S = initial_state
        self._hod_history: collections.deque[S] = collections.deque(maxlen=max_history)
        self._lock = threading.RLock()
        self._jesed = jesed_mutate
        self._guevura = guevura_validate
        self._shin = shin_reconciler
        self._max_steps = max_reconciliation_steps

    @property
    def state(self) -> S:
        with self._lock:
            return self._tiferet_state

    def dispatch(self, intent: I, daat_context: dict[str, object] | None = None) -> bool:
        token = DAAT_ABYSS_BUS.set(daat_context if daat_context is not None else {})
        try:
            with self._lock:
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
        with self._lock:
            if not self._hod_history:
                return False
            self._tiferet_state = self._hod_history.pop()
            return True


__all__ = [
    "DAAT_ABYSS_BUS",
    "RotaPath",
    "SephirotNode",
    "SephiroticEngine",
    "ShinReconciler",
    "ValidationResult",
    "ZeroGCBuffer",
    "get_daat_context",
]
