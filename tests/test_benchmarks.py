from __future__ import annotations

from benchmarks.bench_zero_gc import run_benchmark


def test_zero_gc_benchmark_reports_zero_hot_loop_allocations() -> None:
    report = run_benchmark(levels=2, iterations=200)
    assert report.total_nodes == 20
    assert report.zgc_hot_heap_net_bytes == 0
    assert report.zgc_hot_heap_peak_bytes <= 256
    assert report.heap_hot_heap_peak_bytes > 0
    assert report.zgc_ticks_per_sec > 0
    assert report.list_ticks_per_sec > 0
    assert report.repeats >= 1
