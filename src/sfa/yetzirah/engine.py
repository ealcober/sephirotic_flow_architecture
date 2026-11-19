from __future__ import annotations

import collections
import threading
import weakref
from contextvars import ContextVar
from multiprocessing.shared_memory import SharedMemory
from typing import Callable, Generic, Literal, TypeVar, overload
from sfa.atziluth.axioms import NODES_PER_TREE, SephirotNode
from sfa.briah.contracts import RotaPath, ShinReconciler, ValidationResult

S = TypeVar("S")
I = TypeVar("I")

DAAT_ABYSS_BUS: ContextVar[dict[str, object] | None] = ContextVar(
    "daat_abyss_bus", default=None
)


def get_daat_context() -> dict[str, object]:
    """Permite leer el contexto inyectado en Daat durante un ciclo activo."""
    ctx = DAAT_ABYSS_BUS.get()
    if ctx is None:
        raise RuntimeError("Acceso a Daat fuera de un ciclo de ejecucion activo.")
    return ctx


def _cleanup_shm(shm: SharedMemory) -> None:
    try:
        shm.close()
    except Exception:
        pass
    try:
        shm.unlink()
    except Exception:
        pass


class ZeroGCBuffer:
    """Buffer contiguo 2D [niveles][10 nodos] sobre SharedMemory sin heap en hot loop."""

    NODES_PER_TREE: int = NODES_PER_TREE

    def __init__(
        self,
        byte_size: int,
        name: str | None = None,
        stride: int | None = None,
    ) -> None:
        if byte_size <= 0:
            raise ValueError("byte_size debe ser mayor que cero.")
        if stride is not None and stride <= 0:
            raise ValueError("stride debe ser mayor que cero.")
        self._shm = SharedMemory(create=True, size=byte_size, name=name)
        if self._shm.buf is None:
            raise RuntimeError("No se pudo asignar el buffer de memoria compartida.")
        self.view: memoryview[int] = self._shm.buf
        self._fixed_stride: int | None = stride
        self._slices: list[memoryview[int] | memoryview[float]] = []
        self._closed = False
        self._finalizer = weakref.finalize(self, _cleanup_shm, self._shm)

    def __enter__(self) -> ZeroGCBuffer:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()

    def slice_fractal(
        self,
        level: int,
        node: SephirotNode,
        stride: int | None = None,
    ) -> memoryview[int]:
        if self._closed:
            raise RuntimeError("El buffer Zero-GC ya fue cerrado.")
        if level < 0:
            raise ValueError("level debe ser no negativo.")
        effective_stride = stride if stride is not None else self._fixed_stride
        if effective_stride is None or effective_stride <= 0:
            raise ValueError("stride debe ser mayor que cero.")
        if self._fixed_stride is None:
            self._fixed_stride = effective_stride
        elif effective_stride != self._fixed_stride:
            raise ValueError(
                f"Stride inconsistente ({effective_stride} != {self._fixed_stride}): "
                "previene solapamiento silencioso de memoria."
            )
        offset = (level * self.NODES_PER_TREE + int(node)) * effective_stride
        if offset + effective_stride > self._shm.size:
            raise ValueError("La vista solicitada excede el tamano del buffer.")
        subview = self.view[offset : offset + effective_stride]
        self._slices.append(subview)
        return subview

    @overload
    def slice_typed(
        self,
        level: int,
        node: SephirotNode,
        format_char: Literal["f", "@f", "d", "@d"] = ...,
        stride: int | None = None,
    ) -> memoryview[float]: ...

    @overload
    def slice_typed(
        self,
        level: int,
        node: SephirotNode,
        format_char: Literal["b", "B", "h", "H", "i", "I", "l", "L", "q", "Q"],
        stride: int | None = None,
    ) -> memoryview[int]: ...

    def slice_typed(
        self,
        level: int,
        node: SephirotNode,
        format_char: Literal[
            "f", "@f", "d", "@d", "b", "B", "h", "H", "i", "I", "l", "L", "q", "Q"
        ] = "d",
        stride: int | None = None,
    ) -> memoryview[float] | memoryview[int]:
        """Devuelve una vista tipada (ej. 'd' para float64) rastreada para cierre seguro."""
        raw_view = self.slice_fractal(level=level, node=node, stride=stride)
        try:
            typed_view: memoryview[float] | memoryview[int] = raw_view.cast(format_char)
        except BaseException:
            self._slices.pop()
            raw_view.release()
            raise
        self._slices.append(typed_view)
        return typed_view

    def close(self) -> None:
        if self._closed:
            return
        for s in reversed(self._slices):
            s.release()
        self._slices.clear()
        self.view.release()
        self._finalizer.detach()
        self._shm.close()
        self._shm.unlink()
        self._closed = True


class SephiroticEngine(Generic[S, I]):
    """Motor Sefirotico Determinista con CAS optimista, WAL pre-commit y Undo/Redo atomico."""

    def __init__(
        self,
        initial_state: S,
        jesed_mutate: Callable[[S, I], S],
        guevura_validate: Callable[[S, S], ValidationResult],
        shin_reconciler: ShinReconciler[S] | None = None,
        max_reconciliation_steps: int = 3,
        max_history: int = 1000,
        max_cas_retries: int = 8,
        on_commit: Callable[[S], S] | None = None,
        before_commit: Callable[[S], None] | None = None,
        on_undo: Callable[[S], None] | None = None,
    ) -> None:
        if max_history <= 0:
            raise ValueError("max_history debe ser mayor que cero.")
        if max_cas_retries <= 0:
            raise ValueError("max_cas_retries debe ser mayor que cero.")
        self._tiferet_state: S = initial_state
        self._version: int = 0
        self._hod_history: collections.deque[S] = collections.deque(maxlen=max_history)
        self._redo_history: collections.deque[S] = collections.deque(maxlen=max_history)
        self._lock = threading.RLock()
        self._jesed = jesed_mutate
        self._guevura = guevura_validate
        self._shin = shin_reconciler
        self._max_steps = max_reconciliation_steps
        self._max_cas_retries = max_cas_retries
        self._on_commit = on_commit
        self._before_commit = before_commit
        self._on_undo = on_undo

    @property
    def state(self) -> S:
        with self._lock:
            return self._tiferet_state

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def dispatch_result(
        self,
        intent: I,
        daat_context: dict[str, object] | None = None,
    ) -> tuple[bool, S]:
        token = DAAT_ABYSS_BUS.set(daat_context if daat_context is not None else {})
        try:
            for _cas_attempt in range(self._max_cas_retries):
                with self._lock:
                    base_state = self._tiferet_state
                    expected_version = self._version

                candidate = self._jesed(base_state, intent)
                accepted_candidate: S | None = None

                for attempt in range(1, self._max_steps + 1):
                    verdict = self._guevura(candidate, base_state)
                    if verdict.valid:
                        accepted_candidate = candidate
                        break
                    if self._shin is not None and attempt < self._max_steps:
                        candidate = self._shin.assimilate_entropy(
                            candidate, list(verdict.errors), attempt
                        )
                    else:
                        break

                if accepted_candidate is None:
                    return False, self.state

                with self._lock:
                    if self._version != expected_version:
                        continue
                    committed = (
                        self._on_commit(accepted_candidate)
                        if self._on_commit is not None
                        else accepted_candidate
                    )
                    if self._before_commit is not None:
                        self._before_commit(committed)
                    self._hod_history.append(self._tiferet_state)
                    self._redo_history.clear()
                    self._tiferet_state = committed
                    self._version += 1
                    return True, committed

            return False, self.state
        finally:
            DAAT_ABYSS_BUS.reset(token)

    def dispatch(self, intent: I, daat_context: dict[str, object] | None = None) -> bool:
        accepted, _ = self.dispatch_result(intent, daat_context=daat_context)
        return accepted

    def undo(self) -> bool:
        with self._lock:
            if not self._hod_history:
                return False
            previous_state = self._hod_history[-1]
            if self._before_commit is not None:
                self._before_commit(previous_state)
            self._hod_history.pop()
            self._redo_history.append(self._tiferet_state)
            self._tiferet_state = previous_state
            self._version += 1
            if self._on_undo is not None:
                self._on_undo(previous_state)
            return True

    def redo(self) -> bool:
        with self._lock:
            if not self._redo_history:
                return False
            next_state = self._redo_history[-1]
            if self._before_commit is not None:
                self._before_commit(next_state)
            self._redo_history.pop()
            self._hod_history.append(self._tiferet_state)
            self._tiferet_state = next_state
            self._version += 1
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
