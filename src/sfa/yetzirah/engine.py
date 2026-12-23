from __future__ import annotations

import asyncio
import collections
import contextlib
import os
import sys
import tempfile
import threading
import weakref
from collections.abc import Iterator
from contextvars import ContextVar
from multiprocessing.shared_memory import SharedMemory
from pathlib import Path
from typing import BinaryIO, Callable, Generic, Literal, TypeVar, overload
from sfa.atziluth.axioms import (
    NODES_PER_TREE,
    LoopStatus,
    SephirotNode,
    StructuredDefect,
    validate_topology_axioms,
)
from sfa.briah.contracts import (
    DispatchOutcome,
    RotaPath,
    ShinReconciler,
    ValidationResult,
)

if sys.platform == "win32":
    import errno
    import msvcrt
    import time
else:
    import fcntl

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


def _cleanup_shm(shm: SharedMemory, unlink: bool, lock_fh: BinaryIO, lock_path: Path) -> None:
    lock_fh.close()
    try:
        shm.close()
    except Exception:
        pass
    if unlink:
        try:
            shm.unlink()
        except Exception:
            pass
        # El creador cierra el ciclo de vida: los procesos ya adjuntos conservan su descriptor
        # (mismo inodo) y ningun consumidor nuevo puede adjuntarse a un segmento sin nombre.
        lock_path.unlink(missing_ok=True)


class ZeroGCBuffer:
    """Buffer contiguo 2D [niveles][nodes_per_level] sobre SharedMemory (soporta IPC create=True/False)."""

    NODES_PER_TREE: int = NODES_PER_TREE

    def __init__(
        self,
        byte_size: int,
        name: str | None = None,
        stride: int | None = None,
        create: bool = True,
        nodes_per_level: int = NODES_PER_TREE,
        lock_dir: Path | None = None,
    ) -> None:
        if byte_size <= 0:
            raise ValueError("byte_size debe ser mayor que cero.")
        if stride is not None and stride <= 0:
            raise ValueError("stride debe ser mayor que cero.")
        if nodes_per_level <= 0:
            raise ValueError("nodes_per_level debe ser mayor que cero.")
        # Se comprueba antes de crear el segmento: un lock_dir que no existe no deja nada a medias.
        if lock_dir is not None and not lock_dir.is_dir():
            raise ValueError("lock_dir tiene que ser un directorio que exista.")
        if not create and not name:
            raise ValueError(
                "Se requiere 'name' para adjuntarse a un segmento existente (create=False)."
            )
        self._owns_segment = create
        self._nodes_per_level = nodes_per_level
        # Un consumidor (create=False) no registra el segmento en su resource_tracker: si lo
        # hiciera, el tracker haria unlink al terminar el proceso y destruiria el del creador.
        if sys.version_info >= (3, 13):
            self._shm = SharedMemory(create=create, size=byte_size, name=name, track=create)
        else:
            self._shm = SharedMemory(create=create, size=byte_size, name=name)
            if not create and os.name == "posix":
                from multiprocessing import resource_tracker

                resource_tracker.unregister(f"/{self._shm.name}", "shared_memory")
        if self._shm.buf is None:
            raise RuntimeError("No se pudo asignar el buffer de memoria compartida.")
        if self._shm.size < byte_size:
            self._shm.close()
            raise ValueError("El segmento existente es menor que byte_size.")
        self.view: memoryview[int] = self._shm.buf
        self._fixed_stride: int | None = stride
        self._raw_cache: dict[tuple[int, int, int], memoryview[int]] = {}
        self._typed_cache: dict[
            tuple[int, int, int, str], memoryview[int] | memoryview[float]
        ] = {}
        self._slices: list[memoryview[int] | memoryview[float]] = []
        self._closed = False
        # El cerrojo vive en `lock_dir` o, si no se indica, en el directorio temporal del proceso.
        # Creador y consumidores tienen que usar el mismo: pasarlo es la forma explicita de lograrlo.
        self._ipc_lock_path = (lock_dir or Path(tempfile.gettempdir())) / f"sfa_shm_{self._shm.name}.lock"
        # Descriptor abierto una vez: flock excluye procesos; el threading.Lock excluye hilos que
        # comparten este descriptor (flock no bloquea dos veces la misma descripcion de fichero).
        # Solo el creador crea el fichero: un consumidor que no lo encuentra llega tarde (el
        # creador ya cerro) o resuelve otro directorio temporal, y falla en vez de bloquear sobre
        # un fichero que nadie mas comparte.
        try:
            self._ipc_lock_fh: BinaryIO = self._ipc_lock_path.open("a+b" if create else "r+b")
        except FileNotFoundError as exc:
            self._shm.close()
            # La ruta sale de tempfile.gettempdir(), que depende del entorno de cada proceso: un
            # consumidor con otro TMPDIR/TEMP buscaria el cerrojo donde el creador no lo dejo.
            raise FileNotFoundError(
                f"No existe el cerrojo del creador en {self._ipc_lock_path}: el creador ya cerro, o "
                "este proceso resuelve otro directorio temporal (TMPDIR/TEMP) que el creador. Pasa el "
                "mismo lock_dir al creador y a los consumidores."
            ) from exc
        self._ipc_thread_lock = threading.Lock()
        self._finalizer = weakref.finalize(
            self, _cleanup_shm, self._shm, self._owns_segment, self._ipc_lock_fh, self._ipc_lock_path
        )

    @contextlib.contextmanager
    def ipc_lock(self) -> Iterator[None]:
        with self._ipc_thread_lock:
            fh = self._ipc_lock_fh
            if sys.platform == "win32":
                fh.seek(0)
                # LK_LOCK desiste a los 10 s (medido en Windows 11: OSError a los 9,1 s). Se sondea sin
                # bloqueo hasta obtenerlo, para esperar lo mismo que flock en POSIX; solo se reintenta
                # ante un cerrojo ocupado.
                while True:
                    try:
                        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                        break
                    except OSError as exc:
                        if exc.errno not in (errno.EACCES, errno.EDEADLK):
                            raise
                        time.sleep(0.01)
            else:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                if sys.platform == "win32":
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

    @property
    def name(self) -> str:
        return self._shm.name

    def __enter__(self) -> ZeroGCBuffer:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()

    def slice_fractal(
        self,
        level: int,
        node: SephirotNode | int,
        stride: int | None = None,
    ) -> memoryview[int]:
        if self._closed:
            raise RuntimeError("El buffer Zero-GC ya fue cerrado.")
        if level < 0:
            raise ValueError("level debe ser no negativo.")
        node_idx = int(node)
        if node_idx < 0 or node_idx >= self._nodes_per_level:
            raise ValueError(f"node index {node_idx} fuera de rango 0..{self._nodes_per_level - 1}.")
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
        cache_key = (level, node_idx, effective_stride)
        cached = self._raw_cache.get(cache_key)
        if cached is not None:
            return cached
        offset = (level * self._nodes_per_level + node_idx) * effective_stride
        if offset + effective_stride > self._shm.size:
            raise ValueError("La vista solicitada excede el tamano del buffer.")
        subview = self.view[offset : offset + effective_stride]
        self._raw_cache[cache_key] = subview
        self._slices.append(subview)
        return subview

    @overload
    def slice_typed(
        self,
        level: int,
        node: SephirotNode | int,
        format_char: Literal["f", "@f", "d", "@d"] = ...,
        stride: int | None = None,
    ) -> memoryview[float]: ...

    @overload
    def slice_typed(
        self,
        level: int,
        node: SephirotNode | int,
        format_char: Literal["b", "B", "h", "H", "i", "I", "l", "L", "q", "Q"],
        stride: int | None = None,
    ) -> memoryview[int]: ...

    def slice_typed(
        self,
        level: int,
        node: SephirotNode | int,
        format_char: Literal[
            "f", "@f", "d", "@d", "b", "B", "h", "H", "i", "I", "l", "L", "q", "Q"
        ] = "d",
        stride: int | None = None,
    ) -> memoryview[float] | memoryview[int]:
        """Devuelve una vista tipada (ej. 'd' para float64) cacheada y rastreada para cierre seguro."""
        raw_view = self.slice_fractal(level=level, node=node, stride=stride)
        effective_stride = self._fixed_stride if self._fixed_stride is not None else 0
        typed_key = (level, int(node), effective_stride, format_char)
        cached_typed = self._typed_cache.get(typed_key)
        if cached_typed is not None:
            return cached_typed
        try:
            typed_view: memoryview[float] | memoryview[int] = raw_view.cast(format_char)
        except BaseException:
            raw_key = (level, int(node), effective_stride)
            self._raw_cache.pop(raw_key, None)
            if self._slices and self._slices[-1] is raw_view:
                self._slices.pop()
            raw_view.release()
            raise
        self._typed_cache[typed_key] = typed_view
        self._slices.append(typed_view)
        return typed_view

    def close(self) -> None:
        if self._closed:
            return
        for s in reversed(self._slices):
            s.release()
        self._slices.clear()
        self._raw_cache.clear()
        self._typed_cache.clear()
        self.view.release()
        self._finalizer.detach()
        _cleanup_shm(self._shm, self._owns_segment, self._ipc_lock_fh, self._ipc_lock_path)
        self._closed = True


class SephiroticEngine(Generic[S, I]):
    """Motor Sefirotico Determinista con I/O no bloqueante para lectores, OCC y soporte async.

    Guevura validates every candidate against its base state. When `on_commit` returns a
    different object, Tiferet sends it back to Guevura (canonical pair 6) before any side
    effect; an invalid result is rejected. `reconcile_concurrent` must preserve the Guevura
    invariant (in `SwarmOrchestrator` it only retracts approved plans).
    """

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
        rota_codec: RotaPath[S, str] | None = None,
        verify_rota: bool = True,
        merge_on_conflict: Callable[[S, S, I], S | None] | None = None,
        keter_dispatch: Callable[[I], I] | None = None,
        jojma_ingest: Callable[[I], I] | None = None,
        bina_parse: Callable[[I], I] | None = None,
        netsaj_schedule: Callable[[S], None] | None = None,
        yesod_project: Callable[[S], object] | None = None,
        maljut_sink: Callable[[object], None] | None = None,
        stall_patience: int | None = None,
    ) -> None:
        if not validate_topology_axioms():
            raise RuntimeError("Axiomas topologicos SFA inconsistentes.")
        if max_history <= 0:
            raise ValueError("max_history debe ser mayor que cero.")
        if max_cas_retries <= 0:
            raise ValueError("max_cas_retries debe ser mayor que cero.")
        if max_reconciliation_steps < 1:
            raise ValueError("max_reconciliation_steps debe ser mayor que cero.")
        if stall_patience is not None and stall_patience < 1:
            raise ValueError("stall_patience debe ser mayor que cero.")
        # None: el bucle agota su presupuesto aunque Guevura repita el mismo defecto.
        self._stall_patience = stall_patience
        self._tiferet_state: S = initial_state
        self._version: int = 0
        self._rota_codec = rota_codec
        self._verify_rota = verify_rota
        self._hod_history: collections.deque[S | str] = collections.deque(maxlen=max_history)
        self._redo_history: collections.deque[S | str] = collections.deque(maxlen=max_history)
        self._lock = threading.RLock()
        self._io_lock = threading.RLock()
        self._keter = keter_dispatch
        self._jojma = jojma_ingest
        self._bina = bina_parse
        self._jesed = jesed_mutate
        self._guevura = guevura_validate
        self._shin = shin_reconciler
        self._netsaj = netsaj_schedule
        self._yesod = yesod_project
        self._maljut = maljut_sink
        self._max_steps = max_reconciliation_steps
        self._max_cas_retries = max_cas_retries
        self._on_commit = on_commit
        self._before_commit = before_commit
        self._on_undo = on_undo
        self._merge_on_conflict = merge_on_conflict
        self._last_yesod_projection: object = (
            yesod_project(initial_state) if yesod_project is not None else initial_state
        )

    def active_nodes(self) -> tuple[SephirotNode, ...]:
        """Devuelve la tupla canonica de las 10 Sefirot (0..9) soportadas por el motor."""
        return tuple(SephirotNode)

    def _encode_snapshot(self, state: S) -> S | str:
        if self._rota_codec is not None:
            enc = self._rota_codec.forward(state)
            if self._verify_rota and self._rota_codec.backward(enc) != state:
                raise ValueError("RotaPath invariant violated: backward(forward(state)) != state.")
            return enc
        return state

    def _decode_snapshot(self, entry: S | str) -> S:
        if self._rota_codec is not None:
            if not isinstance(entry, str):
                raise TypeError("Se esperaba snapshot codificado como str desde RotaPath.")
            return self._rota_codec.backward(entry)
        return entry  # type: ignore[return-value]

    @property
    def state(self) -> S:
        with self._lock:
            return self._tiferet_state

    @property
    def yesod_view(self) -> object:
        with self._lock:
            return self._last_yesod_projection

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def _normalize_intent(self, raw_intent: I) -> I:
        signal = self._keter(raw_intent) if self._keter is not None else raw_intent
        ingested = self._jojma(signal) if self._jojma is not None else signal
        return self._bina(ingested) if self._bina is not None else ingested

    def _emit_post_commit_projections(self, committed: S, hod_snapshot: S | str) -> None:
        """Desciende desde Tiferet en el orden del Arbol: Netsaj (6) -> Hod (7) -> Yesod (8) -> Maljut (9).

        Se ejecuta bajo _io_lock: ningun undo/redo/abort observa el hueco entre la publicacion
        del estado y el registro de Hod.
        """
        try:
            if self._netsaj is not None:
                self._netsaj(committed)
        finally:
            # Hod registra el estado anterior aunque Netsaj falle: la transicion publicada
            # sigue siendo reversible con undo().
            with self._lock:
                self._hod_history.append(hod_snapshot)
        projected: object = (
            self._yesod(committed) if self._yesod is not None else committed
        )
        with self._lock:
            self._last_yesod_projection = projected
        if self._maljut is not None:
            self._maljut(projected)

    def dispatch_outcome(
        self,
        intent: I,
        daat_context: dict[str, object] | None = None,
        external_materialize: Callable[[S], None] | None = None,
    ) -> DispatchOutcome[S]:
        token = DAAT_ABYSS_BUS.set(daat_context if daat_context is not None else {})
        try:
            normalized_intent = self._normalize_intent(intent)
            for _cas_attempt in range(self._max_cas_retries):
                with self._lock:
                    base_state = self._tiferet_state
                    expected_version = self._version

                candidate = self._jesed(base_state, normalized_intent)
                # La aceptacion es una bandera: un estado None que Guevura valida es un estado.
                accepted = False
                loop_status = LoopStatus.REJECTED
                defects: tuple[StructuredDefect, ...] = ()
                history: list[frozenset[tuple[str, str]]] = []
                attempt = 0

                for attempt in range(1, self._max_steps + 1):
                    verdict = self._guevura(candidate, base_state)
                    if verdict.valid:
                        accepted = True
                        break
                    defects = verdict.structured()
                    history.append(frozenset(d.fingerprint for d in defects))
                    if any(d.is_blocking for d in defects):
                        loop_status = LoopStatus.BLOCKED
                        break
                    patience = self._stall_patience
                    if (
                        patience is not None
                        and len(history) > patience
                        and len(set(history[-(patience + 1):])) == 1
                    ):
                        loop_status = LoopStatus.STALLED
                        break
                    if self._shin is None:
                        break
                    if attempt == self._max_steps:
                        loop_status = LoopStatus.EXHAUSTED
                        break
                    # Las ordenes de trabajo estructuradas viajan por el bus Daat; la firma de
                    # Shin no cambia.
                    daat = get_daat_context()
                    daat["shin_defects"] = defects
                    try:
                        candidate = self._shin.assimilate_entropy(candidate, verdict.messages(), attempt)
                    finally:
                        # Solo existen mientras Shin trabaja: el diccionario del llamante no las conserva.
                        daat.pop("shin_defects", None)

                if not accepted:
                    with self._lock:
                        return DispatchOutcome(
                            accepted=False,
                            status="rejected",
                            state=self._tiferet_state,
                            version=self._version,
                            loop_status=loop_status,
                            defects=defects,
                            defect_history=tuple(history),
                            attempts=attempt,
                        )

                # Serializar solo el tramo I/O sin bloquear lectores de engine.state ni Jesed
                with self._io_lock:
                    with self._lock:
                        candidate_to_commit = candidate
                        if self._version != expected_version:
                            if self._merge_on_conflict is None:
                                continue
                            merged = self._merge_on_conflict(
                                candidate, self._tiferet_state, normalized_intent
                            )
                            if merged is None:
                                continue
                            recheck = self._guevura(merged, self._tiferet_state)
                            if not recheck.valid:
                                continue
                            candidate_to_commit = merged
                        committed = (
                            self._on_commit(candidate_to_commit)
                            if self._on_commit is not None
                            else candidate_to_commit
                        )
                        # Si on_commit transforma el estado, Tiferet lo devuelve a Guevura (par
                        # canonico 6) antes de cualquier efecto externo. Un on_commit que devuelve
                        # el mismo objeto no ha cambiado nada: el descenso 0 -> 9 sigue intacto.
                        if committed is not candidate_to_commit:
                            post_commit = self._guevura(committed, self._tiferet_state)
                            if not post_commit.valid:
                                return DispatchOutcome(
                                    accepted=False,
                                    status="rejected",
                                    state=self._tiferet_state,
                                    version=self._version,
                                    defects=post_commit.structured(),
                                    defect_history=tuple(history),
                                    attempts=attempt,
                                )
                        # El snapshot de Hod se codifica y verifica (ROTA) antes de cualquier
                        # efecto externo; bajo _io_lock ningun otro mutador cambia el estado.
                        hod_snapshot = self._encode_snapshot(self._tiferet_state)

                    # I/O de persistencia previa fuera de _lock para no congelar lecturas
                    if self._before_commit is not None:
                        self._before_commit(committed)
                    if external_materialize is not None:
                        external_materialize(committed)

                    with self._lock:
                        self._redo_history.clear()
                        self._tiferet_state = committed
                        self._version += 1
                        new_version = self._version

                    self._emit_post_commit_projections(committed, hod_snapshot)
                    return DispatchOutcome(
                        accepted=True,
                        status="committed",
                        state=committed,
                        version=new_version,
                        defect_history=tuple(history),
                        attempts=attempt,
                    )

            with self._lock:
                return DispatchOutcome(
                    accepted=False,
                    status="cas_conflict",
                    state=self._tiferet_state,
                    version=self._version,
                )
        finally:
            DAAT_ABYSS_BUS.reset(token)

    async def dispatch_outcome_async(
        self,
        intent: I,
        daat_context: dict[str, object] | None = None,
    ) -> DispatchOutcome[S]:
        """Ejecuta dispatch_outcome sin bloquear el event loop de asyncio (propaga ContextVar)."""
        return await asyncio.to_thread(
            self.dispatch_outcome, intent, daat_context=daat_context
        )

    async def dispatch_async(
        self,
        intent: I,
        daat_context: dict[str, object] | None = None,
    ) -> bool:
        """Ejecuta dispatch sin bloquear el event loop de asyncio."""
        outcome = await self.dispatch_outcome_async(intent, daat_context=daat_context)
        return outcome.accepted

    def dispatch_result(
        self,
        intent: I,
        daat_context: dict[str, object] | None = None,
    ) -> tuple[bool, S]:
        outcome = self.dispatch_outcome(intent, daat_context=daat_context)
        return outcome.accepted, outcome.state

    def dispatch(self, intent: I, daat_context: dict[str, object] | None = None) -> bool:
        return self.dispatch_outcome(intent, daat_context=daat_context).accepted

    def abort_unmaterialized_commit(
        self,
        expected_state: S,
        reconcile_concurrent: Callable[[S], S] | None = None,
    ) -> bool:
        """Revierte un commit cuya materializacion externa fallo, incluso si otro hilo avanzo despues.

        Se serializa con los commits en curso (`_io_lock`), igual que undo y redo.
        """
        with self._io_lock, self._lock:
            if self._tiferet_state == expected_state and self._hod_history:
                previous_state = self._decode_snapshot(self._hod_history.pop())
                self._tiferet_state = previous_state
                self._version += 1
                self._last_yesod_projection = (
                    self._yesod(previous_state)
                    if self._yesod is not None
                    else previous_state
                )
                return True
            if reconcile_concurrent is not None:
                cleaned = reconcile_concurrent(self._tiferet_state)
                self._tiferet_state = cleaned
                self._version += 1
                if self._hod_history:
                    cleaned_hist = [
                        self._encode_snapshot(reconcile_concurrent(self._decode_snapshot(entry)))
                        for entry in self._hod_history
                    ]
                    self._hod_history.clear()
                    self._hod_history.extend(cleaned_hist)
                self._last_yesod_projection = (
                    self._yesod(cleaned)
                    if self._yesod is not None
                    else cleaned
                )
                return True
            return False

    def undo(self) -> bool:
        with self._io_lock:
            with self._lock:
                if not self._hod_history:
                    return False
                previous_state = self._decode_snapshot(self._hod_history[-1])
                redo_snapshot = self._encode_snapshot(self._tiferet_state)
            if self._on_undo is not None:
                self._on_undo(previous_state)
            with self._lock:
                if not self._hod_history:
                    return False
                self._hod_history.pop()
                self._redo_history.append(redo_snapshot)
                self._tiferet_state = previous_state
                self._version += 1
                self._last_yesod_projection = (
                    self._yesod(previous_state)
                    if self._yesod is not None
                    else previous_state
                )
                return True

    def redo(self, external_materialize: Callable[[S], None] | None = None) -> bool:
        with self._io_lock:
            with self._lock:
                if not self._redo_history:
                    return False
                next_state = self._decode_snapshot(self._redo_history[-1])
                hod_snapshot = self._encode_snapshot(self._tiferet_state)
            if self._before_commit is not None:
                self._before_commit(next_state)
            # Fase 1, como en un despacho: el efecto externo de este redo corre antes de publicar.
            if external_materialize is not None:
                external_materialize(next_state)
            with self._lock:
                if not self._redo_history:
                    return False
                self._redo_history.pop()
                self._tiferet_state = next_state
                self._version += 1
            self._emit_post_commit_projections(next_state, hod_snapshot)
            return True


__all__ = [
    "DAAT_ABYSS_BUS",
    "DispatchOutcome",
    "RotaPath",
    "SephirotNode",
    "SephiroticEngine",
    "ShinReconciler",
    "ValidationResult",
    "ZeroGCBuffer",
    "get_daat_context",
]
