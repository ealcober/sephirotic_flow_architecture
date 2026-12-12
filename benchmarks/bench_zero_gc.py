from __future__ import annotations

import statistics
import tracemalloc
from dataclasses import dataclass
from time import perf_counter
from sfa.atziluth.axioms import NODES_PER_TREE, SephirotNode
from sfa.yetzirah.engine import ZeroGCBuffer

STRIDE_BYTES = 16  # 2 float64 por nodo (energia, velocidad)


@dataclass(frozen=True, slots=True)
class HeapFractalNode:
    level: int
    node_id: int
    energy: float
    velocity: float


@dataclass(frozen=True, slots=True)
class BenchmarkReport:
    levels: int
    total_nodes: int
    iterations: int
    zgc_ticks_per_sec: float
    heap_ticks_per_sec: float
    list_ticks_per_sec: float
    repeats: int
    speedup_factor: float
    zgc_avg_us: float
    heap_avg_us: float
    zgc_p99_us: float
    heap_p99_us: float
    zgc_hot_heap_net_bytes: int
    zgc_hot_heap_peak_bytes: int
    heap_hot_heap_peak_bytes: int


def _measure_zgc(levels: int, iterations: int) -> tuple[float, float, float, int, int]:
    total_slots = levels * NODES_PER_TREE
    buf = ZeroGCBuffer(byte_size=total_slots * STRIDE_BYTES, stride=STRIDE_BYTES)
    slices: list[memoryview[float]] = []

    try:
        for lvl in range(levels):
            for node in SephirotNode:
                sv = buf.slice_typed(level=lvl, node=node, format_char="d")
                sv[0] = 100.0
                sv[1] = 0.25
                slices.append(sv)

        # Warmup
        for _ in range(50):
            for sv in slices:
                sv[0] += sv[1]

        # 1. Medicion de memoria pura en el bucle caliente
        tracemalloc.start()
        for _ in range(iterations):
            for sv in slices:
                sv[0] += sv[1]
        net_bytes, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        # 2. Medicion de latencia por tick
        latencies_ns: list[int] = [0] * iterations
        t_start = perf_counter()
        for i in range(iterations):
            ts = perf_counter()
            for sv in slices:
                sv[0] += sv[1]
            latencies_ns[i] = int((perf_counter() - ts) * 1e9)
        elapsed = perf_counter() - t_start

        latencies_ns.sort()
        ticks_per_sec = iterations / elapsed
        avg_us = (elapsed / iterations) * 1e6
        p99_us = latencies_ns[int(iterations * 0.99)] / 1000.0
        return ticks_per_sec, avg_us, p99_us, net_bytes, peak_bytes
    finally:
        slices.clear()
        buf.close()


def _measure_heap(levels: int, iterations: int) -> tuple[float, float, float, int]:
    nodes: list[HeapFractalNode] = [
        HeapFractalNode(level=lvl, node_id=int(node), energy=100.0, velocity=0.25)
        for lvl in range(levels)
        for node in SephirotNode
    ]

    # Warmup
    for _ in range(50):
        nodes = [
            HeapFractalNode(n.level, n.node_id, n.energy + n.velocity, n.velocity)
            for n in nodes
        ]

    # 1. Medicion de presion en heap al clonar estados inmutables
    tracemalloc.start()
    for _ in range(iterations):
        nodes = [
            HeapFractalNode(n.level, n.node_id, n.energy + n.velocity, n.velocity)
            for n in nodes
        ]
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # 2. Medicion de latencia por tick
    latencies_ns: list[int] = [0] * iterations
    t_start = perf_counter()
    for i in range(iterations):
        ts = perf_counter()
        nodes = [
            HeapFractalNode(n.level, n.node_id, n.energy + n.velocity, n.velocity)
            for n in nodes
        ]
        latencies_ns[i] = int((perf_counter() - ts) * 1e9)
    elapsed = perf_counter() - t_start

    latencies_ns.sort()
    ticks_per_sec = iterations / elapsed
    avg_us = (elapsed / iterations) * 1e6
    p99_us = latencies_ns[int(iterations * 0.99)] / 1000.0
    return ticks_per_sec, avg_us, p99_us, peak_bytes


def _measure_mutable_list(levels: int, iterations: int) -> float:
    """Linea base mutable en el heap del proceso: misma actualizacion en sitio sobre listas."""
    slots: list[list[float]] = [[100.0, 0.25] for _ in range(levels * NODES_PER_TREE)]
    for _ in range(50):
        for sv in slots:
            sv[0] += sv[1]
    t_start = perf_counter()
    for _ in range(iterations):
        for sv in slots:
            sv[0] += sv[1]
    return iterations / (perf_counter() - t_start)


def run_benchmark(levels: int = 3, iterations: int = 5000, repeats: int = 5) -> BenchmarkReport:
    """Mediana de `repeats` ejecuciones por variante; bytes de heap: maximo observado."""
    if repeats < 1:
        raise ValueError("repeats debe ser mayor que cero.")
    zgc_runs = [_measure_zgc(levels, iterations) for _ in range(repeats)]
    heap_runs = [_measure_heap(levels, iterations) for _ in range(repeats)]
    list_runs = [_measure_mutable_list(levels, iterations) for _ in range(repeats)]
    zgc_tps = statistics.median(r[0] for r in zgc_runs)
    zgc_avg = statistics.median(r[1] for r in zgc_runs)
    zgc_p99 = statistics.median(r[2] for r in zgc_runs)
    zgc_net = max(r[3] for r in zgc_runs)
    zgc_peak = max(r[4] for r in zgc_runs)
    heap_tps = statistics.median(r[0] for r in heap_runs)
    heap_avg = statistics.median(r[1] for r in heap_runs)
    heap_p99 = statistics.median(r[2] for r in heap_runs)
    heap_mem = max(r[3] for r in heap_runs)
    return BenchmarkReport(
        levels=levels,
        total_nodes=levels * NODES_PER_TREE,
        iterations=iterations,
        zgc_ticks_per_sec=zgc_tps,
        heap_ticks_per_sec=heap_tps,
        list_ticks_per_sec=statistics.median(list_runs),
        repeats=repeats,
        speedup_factor=zgc_tps / heap_tps if heap_tps > 0 else 0.0,
        zgc_avg_us=zgc_avg,
        heap_avg_us=heap_avg,
        zgc_p99_us=zgc_p99,
        heap_p99_us=heap_p99,
        zgc_hot_heap_net_bytes=zgc_net,
        zgc_hot_heap_peak_bytes=zgc_peak,
        heap_hot_heap_peak_bytes=heap_mem,
    )


def main() -> None:
    report = run_benchmark(levels=3, iterations=5000)
    print("=== SFA Zero-GC SharedMemory vs Python Heap Benchmark ===")
    print(f"Topologia fractal : {report.levels} niveles ({report.total_nodes} nodos Sefiroticos)")
    print(f"Iteraciones       : {report.iterations} ticks (mediana de {report.repeats} ejecuciones)")
    print("-" * 58)
    print(f"Zero-GC Throughput: {report.zgc_ticks_per_sec:,.0f} ticks/s")
    print(f"Heap Throughput   : {report.heap_ticks_per_sec:,.0f} ticks/s (dataclasses inmutables)")
    print(f"List Throughput   : {report.list_ticks_per_sec:,.0f} ticks/s (listas mutables, un proceso)")
    print(f"Speedup Zero-GC   : {report.speedup_factor:.2f}x")
    print("-" * 58)
    print(f"Zero-GC Latencia  : avg={report.zgc_avg_us:.2f} us | p99={report.zgc_p99_us:.2f} us")
    print(f"Heap Latencia     : avg={report.heap_avg_us:.2f} us | p99={report.heap_p99_us:.2f} us")
    print("-" * 58)
    print(f"Zero-GC Heap Net  : {report.zgc_hot_heap_net_bytes} bytes (iterator frame peak: {report.zgc_hot_heap_peak_bytes} bytes)")
    print(f"Heap Objects Peak : {report.heap_hot_heap_peak_bytes:,} bytes")


if __name__ == "__main__":
    main()
