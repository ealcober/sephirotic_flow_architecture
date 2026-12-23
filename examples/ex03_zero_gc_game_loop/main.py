from __future__ import annotations

import os
import subprocess
import sys
import tracemalloc
from collections.abc import Callable
from time import perf_counter, sleep
from sfa.atziluth.axioms import SephirotNode
from sfa.yetzirah.engine import ZeroGCBuffer

LEVELS = 3
STRIDE_BYTES = 8  # 1 float64 (8 bytes) por nodo Sefirotico


class FractalGameLoop:
    """Simulacion fractal de 3 niveles x 10 Sefirot sobre memoria contigua Zero-GC."""
    def __init__(self, levels: int = LEVELS) -> None:
        self.levels = levels
        total_slots = levels * 10
        self.buffer = ZeroGCBuffer(byte_size=total_slots * STRIDE_BYTES, stride=STRIDE_BYTES)
        self._typed_slices: list[memoryview[float]] = []
        for level in range(levels):
            for node in SephirotNode:
                float_view = self.buffer.slice_typed(level=level, node=node, format_char="d")
                float_view[0] = float(level * 10 + int(node))
                self._typed_slices.append(float_view)

    def step(self, delta: float) -> None:
        for idx, slot in enumerate(self._typed_slices):
            slot[0] += delta * ((idx % 10) + 1)

    def close(self) -> None:
        self._typed_slices.clear()
        self.buffer.close()


def measure_hot_loop(frames: int = 600, loop_factory: Callable[[], FractalGameLoop] = FractalGameLoop) -> int:
    """Bytes que siguen vivos tras `frames` pasos y que se asignaron dentro de `step()`."""
    loop = loop_factory()
    try:
        for _ in range(10):
            loop.step(1.0 / 60.0)
        tracemalloc.start()
        for _ in range(frames):
            loop.step(1.0 / 60.0)
        snapshot = tracemalloc.take_snapshot()
        tracemalloc.stop()
        # Las lineas de step() salen de su codigo y la estadistica se agrupa por linea:
        # agrupada por fichero, tracemalloc deja lineno a 0 y ningun filtro por linea coincide.
        code = type(loop).step.__code__
        step_lines = {line for _, _, line in code.co_lines() if line is not None}
        step_bytes = sum(
            stat.size
            for stat in snapshot.statistics("lineno")
            if stat.traceback[0].filename == code.co_filename
            and stat.traceback[0].lineno in step_lines
        )
        return step_bytes
    finally:
        loop.close()


def run_demo(frames: int = 60, fixed_hz: int = 60) -> int:
    loop = FractalGameLoop()
    try:
        interval = 1.0 / fixed_hz
        for _ in range(frames):
            frame_start = perf_counter()
            loop.step(interval)
            sleep(max(0.0, interval - (perf_counter() - frame_start)))
    finally:
        loop.close()
    allocated = measure_hot_loop(frames)
    print(f"Netsaj (6): {frames} pasos a {fixed_hz} Hz")
    print(f"Heap asignado dentro de step() (tracemalloc): {allocated} bytes")
    return allocated


_SHARED_READER = (
    "import sys, time\n"
    "from sfa.atziluth.axioms import SephirotNode\n"
    "from sfa.yetzirah.engine import ZeroGCBuffer\n"
    "name, size, stride, increments = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])\n"
    "with ZeroGCBuffer(byte_size=size, name=name, stride=stride, create=False) as buf:\n"
    "    cell = buf.slice_typed(level=0, node=SephirotNode.MALJUT, format_char='d')\n"
    "    ready = buf.slice_typed(level=0, node=SephirotNode.KETER, format_char='d')\n"
    "    go = buf.slice_typed(level=0, node=SephirotNode.JOJMA, format_char='d')\n"
    "    with buf.ipc_lock():\n"
    "        ready[0] += 1.0\n"
    "    while go[0] == 0.0:\n"
    "        time.sleep(0.0005)\n"
    "    for _ in range(increments):\n"
    "        with buf.ipc_lock():\n"
    "            cell[0] += 1.0\n"
)


def run_shared_reader(readers: int = 2, increments: int = 20_000) -> float:
    """Varios procesos se adjuntan al mismo segmento y suman una celda bajo ipc_lock().

    Devuelve el valor final de la celda: con el cerrojo, exactamente readers * increments.
    Los lectores esperan una senal de salida comun, asi que sus incrementos se solapan siempre.
    """
    loop = FractalGameLoop(levels=1)
    try:
        cell = loop.buffer.slice_typed(level=0, node=SephirotNode.MALJUT, format_char="d")
        ready = loop.buffer.slice_typed(level=0, node=SephirotNode.KETER, format_char="d")
        go = loop.buffer.slice_typed(level=0, node=SephirotNode.JOJMA, format_char="d")
        with loop.buffer.ipc_lock():
            cell[0] = ready[0] = go[0] = 0.0
        argv = [sys.executable, "-c", _SHARED_READER, loop.buffer.name, str(10 * STRIDE_BYTES)]
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
        procs = [
            subprocess.Popen([*argv, str(STRIDE_BYTES), str(increments)], env=env) for _ in range(readers)
        ]
        try:
            deadline = perf_counter() + 60.0
            while ready[0] < readers:  # cada lector se anota, bajo el cerrojo, al adjuntarse
                if perf_counter() > deadline or any(proc.poll() is not None for proc in procs):
                    raise RuntimeError("Los lectores no llegaron a adjuntarse.")
                sleep(0.001)
            go[0] = 1.0
            for proc in procs:
                if proc.wait(timeout=60) != 0:
                    raise RuntimeError(f"El lector termino con codigo {proc.returncode}.")
        finally:
            for proc in procs:
                if proc.poll() is None:
                    proc.kill()
        with loop.buffer.ipc_lock():
            return cell[0]
    finally:
        loop.close()


if __name__ == "__main__":
    run_demo()
    print(f"Celda compartida entre 2 procesos con ipc_lock(): {run_shared_reader()}")
