from __future__ import annotations

import tracemalloc
from time import perf_counter, sleep
from sfa.atziluth.axioms import SephirotNode
from sfa.yetzirah.engine import ZeroGCBuffer

LEVELS = 3
STRIDE_BYTES = 8  # 1 float64 (8 bytes) por nodo Sefirotico


class FractalGameLoop:
    """Simulacion fractal de 3 niveles x 10 Sefirot sobre memoria contigua Zero-GC."""
    def __init__(self, levels: int = LEVELS) -> None:
        self.levels = levels
        total_slots = ((1 << levels) * 10) + 10
        self.buffer = ZeroGCBuffer(byte_size=total_slots * STRIDE_BYTES)
        self._typed_slices: list[memoryview[float]] = []
        for level in range(levels):
            for node in SephirotNode:
                raw_slice = self.buffer.slice_fractal(level=level, node=node, stride=STRIDE_BYTES)
                float_view = raw_slice.cast("d")
                float_view[0] = float(level * 10 + int(node))
                self._typed_slices.append(float_view)

    def step(self, delta: float) -> None:
        for idx, slot in enumerate(self._typed_slices):
            slot[0] += delta * ((idx % 10) + 1)

    def close(self) -> None:
        for slot in self._typed_slices:
            slot.release()
        self._typed_slices.clear()
        self.buffer.close()


def measure_hot_loop(frames: int = 600) -> int:
    loop = FractalGameLoop()
    try:
        for _ in range(10):
            loop.step(1.0 / 60.0)
        tracemalloc.start()
        for _ in range(frames):
            loop.step(1.0 / 60.0)
        snapshot = tracemalloc.take_snapshot()
        tracemalloc.stop()
        step_bytes = sum(
            stat.size
            for stat in snapshot.statistics("filename")
            if stat.traceback[0].filename == __file__
            and stat.traceback[0].lineno in (26, 27, 28)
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


if __name__ == "__main__":
    run_demo()
