from __future__ import annotations

import json
import os
import threading
import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import Generic, Protocol, TypeVar

VM = TypeVar("VM", contravariant=True)


class MaljutSink(Protocol, Generic[VM]):
    """Adaptador fisico de salida en Assiah (DOM, GPU, Red o Persistencia)."""
    def materialize(self, view_model: VM) -> None: ...


class WriteAheadLogSink:
    """Write-Ahead Log atomico con LSN monotono, checksum CRC32 y truncado de cola corrupta."""

    def __init__(self, log_path: Path) -> None:
        self._path = log_path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        batches, valid_bytes = self._scan_valid_prefix()
        if self._path.exists() and valid_bytes < self._path.stat().st_size:
            os.truncate(self._path, valid_bytes)
        self._lsn = len(batches)

    def _scan_valid_prefix(self) -> tuple[list[list[str]], int]:
        if not self._path.exists():
            return [], 0
        batches: list[list[str]] = []
        valid_offset = 0
        raw_bytes = self._path.read_bytes()
        for raw_line in raw_bytes.splitlines(keepends=True):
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
        """Persiste un lote transaccional atomico con checksum CRC32 y fsync."""
        payload = json.dumps(list(records), ensure_ascii=False, separators=(",", ":"))
        crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
        with self._lock:
            next_lsn = self._lsn + 1
            frame = f"{next_lsn}|{crc:08x}|{payload}\n"
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(frame)
                fh.flush()
                os.fsync(fh.fileno())
            self._lsn = next_lsn
            return next_lsn

    def materialize(self, view_model: str) -> None:
        """Persiste un registro individual como lote atomico de longitud 1."""
        self.materialize_batch((view_model,))

    def recover_batches(self) -> list[list[str]]:
        """Recupera todos los lotes integros descartando escrituras truncadas o corruptas."""
        batches, _ = self._scan_valid_prefix()
        return batches

    def recover_records(self) -> list[str]:
        """Aplana todos los registros individuales de los lotes integros recuperados."""
        records: list[str] = []
        for batch in self.recover_batches():
            records.extend(batch)
        return records
