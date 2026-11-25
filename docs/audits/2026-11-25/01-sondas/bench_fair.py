"""Distribucion del speedup (10 ejecuciones) y lineas base justas en heap mutable."""
from __future__ import annotations

import statistics
import sys
from array import array
from time import perf_counter

from benchmarks.bench_zero_gc import run_benchmark

ITER = 5000
SLOTS = 30

speed = [run_benchmark(3, ITER).speedup_factor for _ in range(10)]
print("speedup runs:", [round(s, 2) for s in speed])
print(f"min={min(speed):.2f} median={statistics.median(speed):.2f} max={max(speed):.2f}")


def tps(update) -> float:
    for _ in range(50):
        update()
    t0 = perf_counter()
    for _ in range(ITER):
        update()
    return ITER / (perf_counter() - t0)


from sfa.yetzirah.engine import ZeroGCBuffer
buf = ZeroGCBuffer(byte_size=SLOTS * 16, stride=16)
shm_views = [buf.slice_typed(lvl, n, "d") for lvl in range(3) for n in range(10)]
for v in shm_views:
    v[0], v[1] = 100.0, 0.25
def u_shm() -> None:
    for sv in shm_views:
        sv[0] += sv[1]

heap_arr = array("d", [100.0, 0.25] * SLOTS)
mv = memoryview(heap_arr)
arr_views = [mv[i * 2:(i + 1) * 2] for i in range(SLOTS)]
def u_arr() -> None:
    for sv in arr_views:
        sv[0] += sv[1]

lists = [[100.0, 0.25] for _ in range(SLOTS)]
def u_list() -> None:
    for sv in lists:
        sv[0] += sv[1]

results = {}
for name, fn in (("shared_memory", u_shm), ("array_heap_memoryview", u_arr), ("plain_list", u_list)):
    results[name] = statistics.median(tps(fn) for _ in range(7))
for k, v in results.items():
    print(f"{k:24s} {v:12,.0f} ticks/s")
shm_views.clear(); buf.close()
print(sys.version)
