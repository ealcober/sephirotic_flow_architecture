from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import hmac
import json
import os
import sys
import tempfile
import threading
import zlib
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Callable, Generic, Literal, Protocol, TypeVar

from sfa.briah.contracts import Approval, ApprovalPackage

if sys.platform == "win32":
    import errno
    import msvcrt
    import time
else:
    import fcntl

VM = TypeVar("VM", contravariant=True)
GENESIS_HASH = "0" * 64
SyncMode = Literal["always", "deferred"]


class WalIntegrityError(RuntimeError):
    """Una linea completa del WAL no supera CRC32/cadena/JSON: el fichero se deja intacto."""


class WalHeadMismatch(RuntimeError):
    """La cabeza del WAL (LSN y hash de cola) no es la esperada: otro escritor anadio o compacto."""


class MaljutSink(Protocol, Generic[VM]):
    def materialize(self, view_model: VM) -> None: ...


def _fsync_directory(directory: Path) -> None:
    if os.name != "posix":
        return
    try:
        dir_fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass


def _truncate_durably(path: Path, size: int) -> None:
    """Trunca y hace fsync del fichero y de su directorio para que el nuevo tamano sea durable."""
    os.truncate(path, size)
    with path.open("r+b") as fh:
        os.fsync(fh.fileno())
    _fsync_directory(path.parent)


class WriteAheadLogSink:
    def __init__(
        self,
        log_path: Path,
        hmac_key: bytes | None = None,
        sync_mode: SyncMode = "always",
    ) -> None:
        self._path = log_path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock_path = log_path.with_name(log_path.name + ".lock")
        self._thread_lock = threading.Lock()
        self._hmac_key = hmac_key
        self._sync_mode: SyncMode = sync_mode
        self._lsn: int = 0
        self._last_hash: str = GENESIS_HASH
        self._known_stat: tuple[int, int] | None = None
        with self._exclusive_file_lock():
            existed = self._path.exists()
            count, valid_bytes, tail_hash, _ = self._scan_locked(collect=False)
            # Solo una ultima linea sin '\n' (escritura interrumpida) llega aqui: las lineas
            # completas invalidas ya lanzaron WalIntegrityError sin tocar el fichero.
            if existed and valid_bytes < self._path.stat().st_size:
                _truncate_durably(self._path, valid_bytes)
            self._lsn = count
            self._last_hash = tail_hash
            self._refresh_stat_locked()

    def _compute_chain_digest(self, lsn: int, prev_hash: str, payload: str) -> str:
        msg = f"{lsn}|{prev_hash}|{payload}".encode("utf-8")
        if self._hmac_key is not None:
            return hmac.new(self._hmac_key, msg, hashlib.sha256).hexdigest()
        return hashlib.sha256(msg).hexdigest()

    def _refresh_stat_locked(self) -> None:
        if self._path.exists():
            st = self._path.stat()
            self._known_stat = (st.st_ino, st.st_size)
        else:
            self._known_stat = None

    @contextlib.contextmanager
    def _exclusive_file_lock(self) -> Iterator[None]:
        with self._thread_lock:
            with self._lock_path.open("a+b") as lock_fh:
                if sys.platform == "win32":
                    lock_fh.seek(0)
                    # LK_LOCK desiste a los 10 s (medido en Windows 11: OSError a los 9,1 s). Se sondea sin
                    # bloqueo hasta obtenerlo, para esperar lo mismo que flock en POSIX; solo se reintenta
                    # ante un cerrojo ocupado.
                    while True:
                        try:
                            msvcrt.locking(lock_fh.fileno(), msvcrt.LK_NBLCK, 1)
                            break
                        except OSError as exc:
                            if exc.errno not in (errno.EACCES, errno.EDEADLK):
                                raise
                            time.sleep(0.01)
                else:
                    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    if sys.platform == "win32":
                        lock_fh.seek(0)
                        msvcrt.locking(lock_fh.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)

    def _parse_frame(
        self,
        raw_line: bytes,
        expected_prev_hash: str | None = None,
    ) -> tuple[int, str, list[str]] | None:
        if not raw_line.endswith(b"\n"):
            return None
        line = raw_line[:-1].decode("utf-8", errors="replace")
        parts = line.split("|", 3)
        if len(parts) == 4:
            lsn_str, crc_hex, chain_hex, payload = parts
            if not lsn_str.isdigit() or len(crc_hex) != 8 or len(chain_hex) != 64:
                return None
            if (zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF) != int(crc_hex, 16):
                return None
            lsn_val = int(lsn_str)
            if expected_prev_hash is not None:
                expected_digest = self._compute_chain_digest(
                    lsn_val, expected_prev_hash, payload
                )
                if not hmac.compare_digest(chain_hex, expected_digest):
                    return None
            try:
                decoded = json.loads(payload)
            except json.JSONDecodeError:
                return None
            if not isinstance(decoded, list) or not all(isinstance(x, str) for x in decoded):
                return None
            return lsn_val, chain_hex, decoded
        return None

    def _read_tail_state(self) -> tuple[int, str]:
        if not self._path.exists():
            return 0, GENESIS_HASH
        size = self._path.stat().st_size
        if size == 0:
            return 0, GENESIS_HASH
        # Lee hacia atras por bloques de 4 KB hasta tener enteras las dos ultimas lineas
        # completas (o el principio del fichero).
        with self._path.open("rb") as fh:
            pos = size
            buf = b""
            while pos > 0:
                read_len = min(4096, pos)
                pos -= read_len
                fh.seek(pos)
                buf = fh.read(read_len) + buf
                last_nl = buf.rfind(b"\n")
                if last_nl != -1 and (pos == 0 or buf.count(b"\n", 0, last_nl) >= 2):
                    break
        last_nl = buf.rfind(b"\n")
        complete_end = 0 if last_nl == -1 else pos + last_nl + 1
        # Bajo el flock exclusivo ningun escritor SFA esta a mitad de trama: una cola sin '\n'
        # es una escritura interrumpida y se trunca antes de anadir la trama nueva.
        if complete_end < size:
            _truncate_durably(self._path, complete_end)
        if complete_end == 0:
            return 0, GENESIS_HASH
        lines = buf[:last_nl].split(b"\n")
        if len(lines) == 1:
            prev_hash = GENESIS_HASH
        else:
            prev_parts = lines[-2].split(b"|", 3)
            prev_hash = prev_parts[2].decode("ascii", "replace") if len(prev_parts) == 4 else ""
        # La ultima trama se verifica contra el hash de la penultima antes de encadenar encima:
        # con hmac_key, quien no tenga la clave no puede fabricar una cola valida.
        parsed = self._parse_frame(lines[-1] + b"\n", expected_prev_hash=prev_hash)
        if parsed is not None:
            return parsed[0], parsed[1]
        count, _, tail_hash, _ = self._scan_locked(collect=False)
        return count, tail_hash

    def _scan_locked(self, collect: bool) -> tuple[int, int, str, list[list[str]]]:
        """Recorre el WAL verificando CRC32 y cadena trama a trama (O(1) RAM si collect=False).

        Devuelve (tramas_validas, offset_valido, hash_de_cola, lotes). Una ultima linea sin '\\n'
        es una escritura interrumpida y termina el recorrido; una linea completa invalida lanza
        WalIntegrityError sin modificar el fichero.
        """
        batches: list[list[str]] = []
        if not self._path.exists():
            return 0, 0, GENESIS_HASH, batches
        count = 0
        valid_offset = 0
        prev_hash = GENESIS_HASH
        with self._path.open("rb") as fh:
            for raw_line in fh:
                if not raw_line.endswith(b"\n"):
                    break
                parsed = self._parse_frame(raw_line, expected_prev_hash=prev_hash)
                # Los LSN son contiguos desde 1: un hueco es una trama invalida.
                if parsed is None or parsed[0] != count + 1:
                    raise WalIntegrityError(
                        f"Invalid WAL frame #{count + 1} at byte {valid_offset} in "
                        f"{self._path}; file left untouched."
                    )
                _, prev_hash, decoded = parsed
                if collect:
                    batches.append(decoded)
                count += 1
                valid_offset += len(raw_line)
        return count, valid_offset, prev_hash, batches

    def materialize_batch(
        self,
        records: Sequence[str],
        force_sync: bool | None = None,
    ) -> int:
        return self._append(records, force_sync, None)[0]

    def append_if_head(
        self,
        records: Sequence[str],
        expected_head: tuple[int, str],
        force_sync: bool | None = None,
    ) -> tuple[int, str]:
        """Anade una trama solo si la cabeza es `expected_head`; si no, `WalHeadMismatch` sin escribir."""
        return self._append(records, force_sync, expected_head)

    def _sync_tail_locked(self) -> None:
        current_stat: tuple[int, int] | None = None
        if self._path.exists():
            st = self._path.stat()
            current_stat = (st.st_ino, st.st_size)
        if current_stat != self._known_stat:
            self._lsn, self._last_hash = self._read_tail_state()

    def _append(
        self,
        records: Sequence[str],
        force_sync: bool | None,
        expected_head: tuple[int, str] | None,
    ) -> tuple[int, str]:
        payload = json.dumps(list(records), ensure_ascii=False, separators=(",", ":"))
        crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
        do_sync = (self._sync_mode == "always") if force_sync is None else force_sync
        with self._exclusive_file_lock():
            is_new_file = not self._path.exists()
            self._sync_tail_locked()
            # La comparacion y la escritura van bajo el mismo cerrojo: nadie escribe entre ellas.
            if expected_head is not None and (self._lsn, self._last_hash) != expected_head:
                raise WalHeadMismatch(f"cabeza {(self._lsn, self._last_hash)} en lugar de {expected_head}")
            next_lsn = self._lsn + 1
            chain_hash = self._compute_chain_digest(next_lsn, self._last_hash, payload)
            frame = f"{next_lsn}|{crc:08x}|{chain_hash}|{payload}\n"
            # Binario: ninguna plataforma traduce '\n' y el CRC32 cubre exactamente estos bytes.
            with self._path.open("ab") as fh:
                fh.write(frame.encode("utf-8"))
                fh.flush()
                if do_sync:
                    os.fsync(fh.fileno())
            if is_new_file and do_sync:
                _fsync_directory(self._path.parent)
            self._lsn = next_lsn
            self._last_hash = chain_hash
            self._refresh_stat_locked()
            return next_lsn, chain_hash

    def flush_sync(self) -> None:
        with self._exclusive_file_lock():
            if self._path.exists():
                with self._path.open("ab") as fh:
                    fh.flush()
                    os.fsync(fh.fileno())
                _fsync_directory(self._path.parent)

    def materialize(self, view_model: str) -> None:
        self.materialize_batch((view_model,))

    def head(self) -> tuple[int, str]:
        """(LSN, hash de cola) del fichero: anclarlo fuera del WAL detecta truncados de cola."""
        with self._exclusive_file_lock():
            current_stat: tuple[int, int] | None = None
            if self._path.exists():
                st = self._path.stat()
                current_stat = (st.st_ino, st.st_size)
            if current_stat != self._known_stat:
                self._lsn, self._last_hash = self._read_tail_state()
                self._refresh_stat_locked()
            return self._lsn, self._last_hash

    def compact(
        self,
        snapshot_records: Sequence[str],
        chunk_size: int = 256,
        expected_head: tuple[int, str] | None = None,
    ) -> int:
        if chunk_size <= 0:
            raise ValueError("chunk_size debe ser mayor que cero.")
        with self._exclusive_file_lock():
            if expected_head is not None:
                self._sync_tail_locked()
                if (self._lsn, self._last_hash) != expected_head:
                    raise WalHeadMismatch(f"cabeza {(self._lsn, self._last_hash)} en lugar de {expected_head}")
            fd, tmp_name = tempfile.mkstemp(
                dir=str(self._path.parent),
                prefix=f".{self._path.name}.",
                suffix=".tmp",
            )
            tmp_path = Path(tmp_name)
            try:
                next_lsn = 0
                prev_hash = GENESIS_HASH
                with os.fdopen(fd, "wb") as fh:
                    items = list(snapshot_records)
                    for start in range(0, len(items), chunk_size):
                        chunk = items[start : start + chunk_size]
                        payload = json.dumps(chunk, ensure_ascii=False, separators=(",", ":"))
                        crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
                        next_lsn += 1
                        prev_hash = self._compute_chain_digest(next_lsn, prev_hash, payload)
                        fh.write(f"{next_lsn}|{crc:08x}|{prev_hash}|{payload}\n".encode("utf-8"))
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp_path, self._path)
                _fsync_directory(self._path.parent)
                self._lsn = next_lsn
                self._last_hash = prev_hash
                self._refresh_stat_locked()
                return next_lsn
            except BaseException:
                if tmp_path.exists():
                    tmp_path.unlink()
                raise

    def recover_batches(self) -> list[list[str]]:
        with self._exclusive_file_lock():
            count, _, tail_hash, batches = self._scan_locked(collect=True)
            self._lsn = count
            self._last_hash = tail_hash
            self._refresh_stat_locked()
            return batches

    def recover_with_head(self) -> tuple[list[str], tuple[int, str]]:
        """Los registros y la cabeza, leidos en la misma seccion critica."""
        with self._exclusive_file_lock():
            count, _, tail_hash, batches = self._scan_locked(collect=True)
            self._lsn = count
            self._last_hash = tail_hash
            self._refresh_stat_locked()
            return [record for batch in batches for record in batch], (count, tail_hash)

    def recover_records(self) -> list[str]:
        records: list[str] = []
        for batch in self.recover_batches():
            records.extend(batch)
        return records


ActionState = Literal["absent", "prepared", "committed"]


def derive_action_id(run_id: str, node_id: str, artifact_version: int, tool_call_index: int) -> str:
    """Identificador determinista de un efecto externo: la misma accion da el mismo id tras una caida."""
    canonical = json.dumps([run_id, node_id, artifact_version, tool_call_index])
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def package_action_id(package: ApprovalPackage[object]) -> str:
    """Identificador del efecto de un paquete: el mismo paquete da el mismo id; otro contenido da otro id."""
    return derive_action_id(
        f"{package.contract_hash}:{package.artifact.content_hash}", package.artifact.artifact_id, package.artifact.version, 0
    )


class IdempotentActionLog:
    """Registro en WAL de efectos externos de Maljut: cada `action_id` se ejecuta como mucho una vez.

    Escribe `PREPARED` antes del efecto y `COMMITTED` despues. Una accion que queda `prepared`
    (el proceso cayo, o el efecto lanzo) esta en duda: no se repite, y `resolve` la cierra.
    `execute_package` exige ademas la aprobacion humana de un paquete y la deja escrita con la accion.
    """

    # Varias instancias y procesos pueden compartir un log: cada escritura se condiciona a la cabeza
    # del WAL (LSN y hash de cola) bajo su cerrojo exclusivo. ponytail: ante una escritura ajena se
    # relee el log entero, O(n); con procesos que se alternan sobre un log grande, leer desde la
    # posicion de la cabeza.
    def __init__(self, wal: WriteAheadLogSink) -> None:
        self._wal = wal
        self._lock = threading.Lock()
        self._states: dict[str, ActionState] = {}
        self._approvals: dict[str, Approval] = {}
        self._head: tuple[int, str] = (0, GENESIS_HASH)
        self._reload()

    def _reload(self) -> None:
        records, self._head = self._wal.recover_with_head()
        self._states.clear()
        self._approvals.clear()
        for record in records:
            self._apply(record)

    def _apply(self, record: str) -> None:
        # Un registro que no es una accion valida es un problema de integridad del log, tenga la
        # forma que tenga: texto que no es JSON, otro tipo, o un objeto sin sus claves.
        try:
            entry = json.loads(record)
            action_id, phase = str(entry["action"]), str(entry["phase"])
            approval = Approval(**entry["approval"]) if "approval" in entry else None
            if approval is not None and not all(isinstance(v, str) for v in dataclasses.astuple(approval)):
                raise TypeError("los campos de una aprobacion son cadenas")
        except (ValueError, KeyError, TypeError) as exc:
            raise WalIntegrityError(f"Registro de accion invalido: {record!r}.") from exc
        if phase == "PREPARED":
            self._states[action_id] = "prepared"
        elif phase == "COMMITTED":
            self._states[action_id] = "committed"
        elif phase == "ABORTED":
            self._states.pop(action_id, None)
            self._approvals.pop(action_id, None)
        else:
            raise WalIntegrityError(f"Fase de accion desconocida en {record!r}.")
        if approval is not None and phase != "ABORTED":
            self._approvals[action_id] = approval

    @staticmethod
    def _encode(action_id: str, phase: str, approval: Approval | None) -> str:
        entry: dict[str, object] = {"action": action_id, "phase": phase}
        if approval is not None:
            entry["approval"] = dataclasses.asdict(approval)
        return json.dumps(entry, sort_keys=True)

    def _write(self, action_id: str, phase: str, approval: Approval | None, guard: Callable[[], bool]) -> bool:
        """Escribe si `guard()` se cumple sobre el estado del fichero. Devuelve False si deja de cumplirse."""
        record = self._encode(action_id, phase, approval)
        while True:
            if not guard():
                # Una guarda que no se cumple solo es definitiva si la memoria esta al dia con el fichero.
                if self._wal.head() == self._head:
                    return False
                self._reload()
                continue
            try:
                self._head = self._wal.append_if_head([record], self._head)
            except WalHeadMismatch:
                self._reload()
                continue
            self._apply(record)
            return True

    def state(self, action_id: str) -> ActionState:
        return self._states.get(action_id, "absent")

    def approval_of(self, action_id: str) -> Approval | None:
        """La aprobacion registrada con la accion, si la hay."""
        return self._approvals.get(action_id)

    def execute(self, action_id: str, effect: Callable[[str], None]) -> bool:
        """Ejecuta `effect(action_id)` si la accion no consta. Devuelve True solo si lo ejecuto ahora."""
        return self._execute(action_id, effect, None)

    def execute_package(
        self, package: ApprovalPackage[object], effect: Callable[[str], None], approval: Approval | None = None
    ) -> bool:
        """Ejecuta el efecto de un paquete como mucho una vez (Maljut).

        Si el paquete exige aprobacion humana, solo con una `Approval` que nombre el contenido de su
        artefacto. La aprobacion queda escrita en el registro `PREPARED`, antes de que corra el efecto.
        """
        if approval is not None and approval.content_hash != package.artifact.content_hash:
            raise PermissionError("APPROVAL_MISMATCH: la aprobacion nombra otro contenido que el del paquete.")
        if package.requires_human_approval and approval is None:
            raise PermissionError("APPROVAL_REQUIRED: el paquete exige aprobacion humana.")
        return self._execute(package_action_id(package), effect, approval)

    def _execute(self, action_id: str, effect: Callable[[str], None], approval: Approval | None) -> bool:
        # Comprobar y registrar PREPARED es atomico entre hilos: dos llamadas con el mismo id no
        # pueden ver las dos `absent`. El efecto corre fuera del cerrojo.
        with self._lock:
            if not self._write(action_id, "PREPARED", approval, lambda: self.state(action_id) == "absent"):
                return False
        effect(action_id)
        with self._lock:
            self._write(action_id, "COMMITTED", None, lambda: True)
        return True

    def resolve(self, action_id: str, committed: bool) -> None:
        """Cierra una accion en duda: la da por hecha, o la devuelve a `absent` para reintentarla."""
        with self._lock:
            phase = "COMMITTED" if committed else "ABORTED"
            if not self._write(action_id, phase, None, lambda: self.state(action_id) == "prepared"):
                raise ValueError(f"La accion {action_id} no esta en duda: {self.state(action_id)}.")

    def compact(self) -> int:
        """Reescribe el log con un registro por accion que consta. Devuelve cuantas conserva."""
        with self._lock:
            # El fichero manda sobre la memoria: otra instancia pudo anadir acciones despues de abrir
            # esta, y compactar desde un estado desfasado las borraria.
            while True:
                self._reload()
                records = [
                    self._encode(action_id, "COMMITTED" if state == "committed" else "PREPARED", self._approvals.get(action_id))
                    for action_id, state in self._states.items()
                ]
                try:
                    self._wal.compact(records, expected_head=self._head)
                except WalHeadMismatch:
                    continue
                self._reload()
                return len(records)
