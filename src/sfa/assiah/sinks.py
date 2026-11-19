from __future__ import annotations

import contextlib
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
from typing import Generic, Literal, Protocol, TypeVar

if sys.platform == "win32":  # pragma: no cover
    import msvcrt
else:
    import fcntl

VM = TypeVar("VM", contravariant=True)
GENESIS_HASH = "0" * 64
SyncMode = Literal["always", "deferred"]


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
            count, valid_bytes, tail_hash = self._count_valid_prefix()
            if existed and valid_bytes < self._path.stat().st_size:
                os.truncate(self._path, valid_bytes)
                _fsync_directory(self._path.parent)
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

    def _parse_frame(
        self,
        raw_line: bytes,
        expected_prev_hash: str | None = None,
    ) -> tuple[int, str, list[str]] | None:
        if not raw_line.endswith(b"\n"):
            return None
        line = raw_line[:-1].decode("utf-8", errors="replace")
        parts = line.split("|", 3)
        if len(parts) == 3:
            lsn_str, crc_hex, payload = parts
            if not lsn_str.isdigit() or len(crc_hex) != 8:
                return None
            if (zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF) != int(crc_hex, 16):
                return None
            try:
                decoded = json.loads(payload)
            except json.JSONDecodeError:
                return None
            if not isinstance(decoded, list) or not all(isinstance(x, str) for x in decoded):
                return None
            lsn_val = int(lsn_str)
            chain_hash = self._compute_chain_digest(
                lsn_val, expected_prev_hash or GENESIS_HASH, payload
            )
            return lsn_val, chain_hash, decoded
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
        with self._path.open("rb") as fh:
            pos = size
            buf = b""
            while pos > 0:
                read_len = min(4096, pos)
                pos -= read_len
                fh.seek(pos)
                buf = fh.read(read_len) + buf
                trimmed = buf[:-1] if buf.endswith(b"\n") else buf
                nl_idx = trimmed.rfind(b"\n")
                if nl_idx != -1:
                    last_line = trimmed[nl_idx + 1 :] + (b"\n" if buf.endswith(b"\n") else b"")
                    break
            else:
                last_line = buf
        parsed = self._parse_frame(last_line, expected_prev_hash=None)
        if parsed is not None:
            return parsed[0], parsed[1]
        count, _, tail_hash = self._count_valid_prefix()
        return count, tail_hash

    def _count_valid_prefix(self) -> tuple[int, int, str]:
        if not self._path.exists():
            return 0, 0, GENESIS_HASH
        count = 0
        valid_offset = 0
        prev_hash = GENESIS_HASH
        with self._path.open("rb") as fh:
            for raw_line in fh:
                parsed = self._parse_frame(raw_line, expected_prev_hash=prev_hash)
                if parsed is None:
                    break
                _, prev_hash, _ = parsed
                count += 1
                valid_offset += len(raw_line)
        return count, valid_offset, prev_hash

    def _scan_valid_prefix(self) -> tuple[list[list[str]], int]:
        if not self._path.exists():
            return [], 0
        batches: list[list[str]] = []
        valid_offset = 0
        prev_hash = GENESIS_HASH
        with self._path.open("rb") as fh:
            for raw_line in fh:
                parsed = self._parse_frame(raw_line, expected_prev_hash=prev_hash)
                if parsed is None:
                    break
                _, prev_hash, decoded = parsed
                batches.append(decoded)
                valid_offset += len(raw_line)
        return batches, valid_offset

    def materialize_batch(
        self,
        records: Sequence[str],
        force_sync: bool | None = None,
    ) -> int:
        payload = json.dumps(list(records), ensure_ascii=False, separators=(",", ":"))
        crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
        do_sync = (self._sync_mode == "always") if force_sync is None else force_sync
        with self._exclusive_file_lock():
            is_new_file = not self._path.exists()
            current_stat: tuple[int, int] | None = None
            if not is_new_file:
                st = self._path.stat()
                current_stat = (st.st_ino, st.st_size)
            if current_stat != self._known_stat:
                self._lsn, self._last_hash = self._read_tail_state()
            next_lsn = self._lsn + 1
            chain_hash = self._compute_chain_digest(next_lsn, self._last_hash, payload)
            frame = f"{next_lsn}|{crc:08x}|{chain_hash}|{payload}\n"
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(frame)
                fh.flush()
                if do_sync:
                    os.fsync(fh.fileno())
            if is_new_file and do_sync:
                _fsync_directory(self._path.parent)
            self._lsn = next_lsn
            self._last_hash = chain_hash
            self._refresh_stat_locked()
            return next_lsn

    def flush_sync(self) -> None:
        with self._exclusive_file_lock():
            if self._path.exists():
                with self._path.open("a", encoding="utf-8") as fh:
                    fh.flush()
                    os.fsync(fh.fileno())
                _fsync_directory(self._path.parent)

    def materialize(self, view_model: str) -> None:
        self.materialize_batch((view_model,))

    def compact(self, snapshot_records: Sequence[str], chunk_size: int = 256) -> int:
        if chunk_size <= 0:
            raise ValueError("chunk_size debe ser mayor que cero.")
        with self._exclusive_file_lock():
            fd, tmp_name = tempfile.mkstemp(
                dir=str(self._path.parent),
                prefix=f".{self._path.name}.",
                suffix=".tmp",
            )
            tmp_path = Path(tmp_name)
            try:
                next_lsn = 0
                prev_hash = GENESIS_HASH
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    items = list(snapshot_records)
                    for start in range(0, len(items), chunk_size):
                        chunk = items[start : start + chunk_size]
                        payload = json.dumps(chunk, ensure_ascii=False, separators=(",", ":"))
                        crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
                        next_lsn += 1
                        prev_hash = self._compute_chain_digest(next_lsn, prev_hash, payload)
                        fh.write(f"{next_lsn}|{crc:08x}|{prev_hash}|{payload}\n")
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
            batches, _ = self._scan_valid_prefix()
            self._lsn = len(batches)
            self._refresh_stat_locked()
            return batches

    def recover_records(self) -> list[str]:
        records: list[str] = []
        for batch in self.recover_batches():
            records.extend(batch)
        return records
