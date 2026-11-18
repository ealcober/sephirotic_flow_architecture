from __future__ import annotations

import tracemalloc
from time import perf_counter, sleep
from sfa.yetzirah.engine import ZeroGCBuffer

SHIP_COUNT = 10
SUBSYSTEM_COUNT = 10
FLOATS_PER_SHIP = SUBSYSTEM_COUNT


class FractalGameLoop:
    def __init__(self, ship_count: int = SHIP_COUNT) -> None:
        self.ship_count = ship_count
        self.buffer = ZeroGCBuffer(byte_size=ship_count * SUBSYSTEM_COUNT * 8)
        raw = memoryview(self.buffer.view).cast("d")
        self.values = raw
        for index in range(len(raw)):
            raw[index] = float(index)

    def step(self, delta: float) -> None:
        raw = self.values
        for ship in range(self.ship_count):
            base = ship * FLOATS_PER_SHIP
            for subsystem in range(SUBSYSTEM_COUNT):
                index = base + subsystem
                raw[index] += delta * (subsystem + 1)

    def close(self) -> None:
        self.values.release()
        self.buffer.close()


def measure_hot_loop(frames: int = 600) -> int:
    loop = FractalGameLoop()
    try:
        for _ in range(10):
            loop.step(1.0 / 60.0)
        tracemalloc.start()
        tracemalloc.reset_peak()
        for _ in range(frames):
            loop.step(1.0 / 60.0)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        return peak
    finally:
        loop.close()


def run_demo(frames: int = 60, fixed_hz: int = 60) -> int:
    loop = FractalGameLoop()
    try:
        started = perf_counter()
        interval = 1.0 / fixed_hz
        for _ in range(frames):
            frame_start = perf_counter()
            loop.step(interval)
            sleep(max(0.0, interval - (perf_counter() - frame_start)))
        print(f"Nétsaj 6: {frames} pasos a {fixed_hz} Hz")
        print("Heap asignado en bucle caliente: midiendose con tracemalloc")
        return measure_hot_loop(frames)
    finally:
        loop.close()


if __name__ == "__main__":
    allocated = run_demo()
    print(f"pico tracemalloc: {allocated} bytes")
