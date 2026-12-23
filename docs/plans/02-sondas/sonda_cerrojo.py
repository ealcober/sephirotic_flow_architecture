"""P4 del plan 02: ¿que hace quien espera un cerrojo retenido mas de 10 segundos?

Solo lectura: no modifica el repositorio (trabaja en un directorio temporal).

    python docs/plans/02-sondas/sonda_cerrojo.py [segundos_retenido=12]

PRED (escrita antes de medir):
- POSIX (fcntl.flock): el que espera obtiene el cerrojo al soltarlo el otro, tras ~12 s, sin excepcion,
  en los dos casos (ipc_lock de ZeroGCBuffer y el cerrojo del WAL).
- Windows (msvcrt.locking con LK_LOCK): el que espera lanza OSError a los ~10 s, antes de que el
  otro suelte, en los dos casos.
Si Windows obtiene el cerrojo sin excepcion, el P4 se cae: no hay diferencia que arreglar.
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from sfa.assiah.sinks import WriteAheadLogSink
from sfa.yetzirah.engine import ZeroGCBuffer

HOLD = float(sys.argv[1]) if len(sys.argv) > 1 else 12.0
ENV = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}

HOLD_BUFFER = (
    "import sys, time\n"
    "from sfa.yetzirah.engine import ZeroGCBuffer\n"
    "with ZeroGCBuffer(byte_size=80, name=sys.argv[1], stride=8, create=False) as buf:\n"
    "    with buf.ipc_lock():\n"
    "        print('held', flush=True)\n"
    "        time.sleep(float(sys.argv[2]))\n"
)
HOLD_WAL = (
    "import sys, time\n"
    "from pathlib import Path\n"
    "from sfa.assiah.sinks import WriteAheadLogSink\n"
    "sink = WriteAheadLogSink(Path(sys.argv[1]))\n"
    "with sink._exclusive_file_lock():\n"
    "    print('held', flush=True)\n"
    "    time.sleep(float(sys.argv[2]))\n"
)


def wait_for(label: str, holder: subprocess.Popen[str], acquire: object) -> None:
    assert holder.stdout is not None and holder.stdout.readline().strip() == "held"
    start = time.perf_counter()
    try:
        acquire()  # type: ignore[operator]
        outcome = "obtenido sin excepcion"
    except OSError as exc:
        outcome = f"OSError: {exc}"
    waited = time.perf_counter() - start
    print(f"{label}: retenido {HOLD:.0f} s por otro proceso -> {outcome} tras {waited:.1f} s")
    holder.wait(timeout=HOLD + 30)


def take_ipc_lock(buf: ZeroGCBuffer) -> None:
    with buf.ipc_lock():
        pass


print(f"plataforma: {os.name} {sys.platform} {platform.platform()} | python {platform.python_version()}")
with ZeroGCBuffer(byte_size=80, stride=8) as owner:
    child = subprocess.Popen(
        [sys.executable, "-c", HOLD_BUFFER, owner.name, str(HOLD)], stdout=subprocess.PIPE, text=True, env=ENV
    )
    wait_for("ZeroGCBuffer.ipc_lock", child, lambda: take_ipc_lock(owner))

with tempfile.TemporaryDirectory() as tmp:
    wal_path = Path(tmp) / "sonda.wal"
    sink = WriteAheadLogSink(wal_path)
    sink.materialize("antes")
    child = subprocess.Popen(
        [sys.executable, "-c", HOLD_WAL, str(wal_path), str(HOLD)], stdout=subprocess.PIPE, text=True, env=ENV
    )
    wait_for("WriteAheadLogSink.materialize", child, lambda: sink.materialize("despues"))
