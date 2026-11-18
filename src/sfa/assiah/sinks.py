from __future__ import annotations
import os
from pathlib import Path
from typing import Generic, Protocol, TypeVar

VM = TypeVar("VM", contravariant=True)


class MaljutSink(Protocol, Generic[VM]):
    """Adaptador fisico de salida en Assiah (DOM, GPU, Red o Persistencia)."""
    def materialize(self, view_model: VM) -> None: ...


class WriteAheadLogSink:
    """Persistencia atomica tolerante a fallos en Maljut."""
    def __init__(self, log_path: Path) -> None:
        self._path = log_path
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def materialize(self, view_model: str) -> None:
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(view_model + "\n")
            fh.flush()
            os.fsync(fh.fileno())
