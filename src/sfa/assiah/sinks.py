from __future__ import annotations

import contextlib
import json
import os
import sys
import tempfile
import threading
import zlib
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Generic, Protocol, TypeVar

if sys.platform == "win32":  # pragma: no cover
    import msvcrt
else:
    import fcntl

VM = TypeVar("VM", contravariant=True)


class MaljutSink(Protocol, Generic[VM]):
    """Adaptador fisico de salida en Assiah (DOM, GPU, Red o Persistencia)."""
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


class WriteAheadLogSink:
    """Write-Ahead Log atomico O(1) con LSN, CRC32, tail-seek multi-escritor y compactacion."""

    def __init__(self, log_path: Path) -> None:
        self._path = log_path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock_path = log_path.with_name(log_path.name + ".lock")
        self._thread_lock = threading.Lock()
        self._lsn: int = 0
        self._known_stat: tuple[int, int] | None = None
        with self._exclusive_file_lock():
            existed = self._path.exists()
            count, valid_bytes = self._count_valid_prefix()
            if existed and valid_bytes < self._path.stat().st_size:
                os.truncate(self._path, valid_bytes)
                _fsync_directory(self._path.parent)
            self._lsn = count
            self._refresh_stat_locked()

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
                if sys.platform == "win32":  # pragma: no cover
                    lock_fh.seek(0)
                    msvcrt.locking(lock_fh.fileno(), msvcrt.LK_LOCK, 1)
                else:
                    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    if sys.platform == "win32":  # pragma: no cover
                        lock_fh.seek(0)
                        msvcrt.locking(lock_fh.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)

    def _read_last_lsn_from_tail(self) -> int:
        """Lee unicamente la ultima trama desde EOF en O(1) sin reescanear el fichero."""
        if not self._path.exists():
            return 0
        size = self._path.stat().st_size
        if size == 0:
            return 0
        with self._path.open("rb") as fh:
            chunk_size = 4096
            pos = size
            buf = b""
            while pos > 0:
                read_len = min(chunk_size, pos)
                pos -= read_len
                fh.seek(pos)
                buf = fh.read(read_len) + buf
                trimmed = buf[:-1] if buf.endswith(b"\n") else buf
                nl_idx = trimmed.rfind(b"\n")
                if nl_idx != -1:
                    last_line = trimmed[nl_idx + 1 :]
                    break
            else:
                last_line = buf[:-1] if buf.endswith(b"\n") else buf

        line = last_line.decode("utf-8", errors="replace")
        parts = line.split("|", 2)
        if len(parts) == 3 and parts[0].isdigit():
            return int(parts[0])
        count, _ = self._count_valid_prefix()
        return count

    def _count_valid_prefix(self) -> tuple[int, int]:
        """Cuenta tramas validas en streaming O(1) RAM sin retener registros en memoria."""
        if not self._path.exists():
            return 0, 0
        count = 0
        valid_offset = 0
        with self._path.open("rb") as fh:
            for raw_line in fh:
                if not raw_line.endswith(b"\n"):
                    break
                line = raw_line[:-1].decode("utf-8", errors="replace")
                parts = line.split("|", 2)
                if len(parts) != 3:
                    break
                lsn_str, crc_hex, payload = parts
                if not lsn_str.isdigit() or len(crc_hex) != 8:
                    break
                expected_crc = int(crc_hex, 16)
                actual_crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
                if expected_crc != actual_crc:
                    break
                try:
                    decoded = json.loads(payload)
                except json.JSONDecodeError:
                    break
                if not isinstance(decoded, list) or not all(isinstance(x, str) for x in decoded):
                    break
                count += 1
                valid_offset += len(raw_line)
        return count, valid_offset

    def _scan_valid_prefix(self) -> tuple[list[list[str]], int]:
        """Recupera tramas validas en streaming para rehidratacion explicita."""
        if not self._path.exists():
            return [], 0
        batches: list[list[str]] = []
        valid_offset = 0
        with self._path.open("rb") as fh:
            for raw_line in fh:
                if not raw_line.endswith(b"\n"):
                    break
                line = raw_line[:-1].decode("utf-8", errors="replace")
                parts = line.split("|", 2)
                if len(parts) != 3:
                    break
                lsn_str, crc_hex, payload = parts
                if not lsn_str.isdigit() or len(crc_hex) != 8:
                    break
                expected_crc = int(crc_hex, 16)
                actual_crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
                if expected_crc != actual_crc:
                    break
                try:
                    decoded = json.loads(payload)
                except json.JSONDecodeError:
                    break
                if not isinstance(decoded, list) or not all(isinstance(x, str) for x in decoded):
                    break
                batches.append(decoded)
                valid_offset += len(raw_line)
        return batches, valid_offset

    def materialize_batch(self, records: Sequence[str]) -> int:
        """Persiste un lote transaccional atomico en O(1) incluso con multiples escritores."""
        payload = json.dumps(list(records), ensure_ascii=False, separators=(",", ":"))
        crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
        with self._exclusive_file_lock():
            is_new_file = not self._path.exists()
            current_stat: tuple[int, int] | None = None
            if not is_new_file:
                st = self._path.stat()
                current_stat = (st.st_ino, st.st_size)
            if current_stat != self._known_stat:
                self._lsn = self._read_last_lsn_from_tail()

            next_lsn = self._lsn + 1
            frame = f"{next_lsn}|{crc:08x}|{payload}\n"
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(frame)
                fh.flush()
                os.fsync(fh.fileno())
            if is_new_file:
                _fsync_directory(self._path.parent)
            self._lsn = next_lsn
            self._refresh_stat_locked()
            return next_lsn

    def materialize(self, view_model: str) -> None:
        """Persiste un registro individual como lote atomico de longitud 1."""
        self.materialize_batch((view_model,))

    def compact(self, snapshot_records: Sequence[str]) -> int:
        """Reescribe el WAL atomica y duraderamente con el snapshot consolidado actual."""
        with self._exclusive_file_lock():
            fd, tmp_name = tempfile.mkstemp(
                dir=str(self._path.parent),
                prefix=f".{self._path.name}.",
                suffix=".tmp",
            )
            tmp_path = Path(tmp_name)
            try:
                next_lsn = 0
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    if snapshot_records:
                        payload = json.dumps(
                            list(snapshot_records), ensure_ascii=False, separators=(",", ":")
                        )
                        crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
                        next_lsn = 1
                        fh.write(f"1|{crc:08x}|{payload}\n")
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp_path, self._path)
                _fsync_directory(self._path.parent)
                self._lsn = next_lsn
                self._refresh_stat_locked()
                return next_lsn
            except BaseException:
                if tmp_path.exists():
                    tmp_path.unlink()
                raise

    def recover_batches(self) -> list[list[str]]:
        """Recupera todos los lotes integros descartando escrituras truncadas o corruptas."""
        with self._exclusive_file_lock():
            batches, _ = self._scan_valid_prefix()
            self._lsn = len(batches)
            self._refresh_stat_locked()
            return batches

    def recover_records(self) -> list[str]:
        """Aplana todos los registros individuales de los lotes integros recuperados."""
        records: list[str] = []
        for batch in self.recover_batches():
            records.extend(batch)
        return records
