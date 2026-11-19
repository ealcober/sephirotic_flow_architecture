# Sephirotic Flow Architecture (SFA)

[![Python](https://img.shields.io/badge/Python-3.12%2B%20%7C%20mypy%20--strict-blue.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-0%20External%20%7C%20Stdlib%20Only-brightgreen.svg)](#executable-examples-and-local-verification)
[![Memory Model](https://img.shields.io/badge/Memory-Zero--GC%20%7C%205.5x--7.1x%20Speedup-success.svg)](#benchmarks-zero-gc-vs-python-heap)
[![Security & Integrity](https://img.shields.io/badge/Integrity-2PC%20%7C%20HMAC--WAL%20%7C%20RLIMIT%20Sandbox-purple.svg)](#security--institutional-threat-model)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Sephirotic Flow Architecture (SFA)** is a deterministic, zero-dependency software architectural pattern and reference implementation in **Python 3.12+** (~2,650 LOC across `src/` on the Python standard library) that synthesizes **Clean Architecture** inward dependency rules, **CQRS**, **Atomic Two-Phase Commits (2PC)**, and **Unidirectional State Flow** over a 4-layer (*Olamot*) and 10-node (*Sephirot `0..9`*) topology connected by **11 canonical dual channel pairs (`22` bidirectional ROTA paths)**.

Implemented exclusively on top of the **Python standard library**, SFA provides an auditable control loop for **low-jitter deterministic state updates** (via contiguous, IPC-synchronized `SharedMemory` buffers) and **bounded self-healing orchestration for Agentic AI** (`sfa_ai`) with pre-execution AST/SQL allowlist guardrails and OS-level `RLIMIT` subprocess sandboxing.

> **Full Technical Specification (Whitepaper):** Consult the formal specification document at [`docs/paper/SFA_English_Whitepaper_v1.1.0.docx`](docs/paper/SFA_English_Whitepaper_v1.1.0.docx).

---

## Why SFA? Institutional Architectural Guarantees

1. **Atomic Two-Phase Commits (Zero *Read Uncommitted*) & Non-Blocking I/O:** `SephiroticEngine` separates optimistic proposal generation (*Jésed*) and invariant validation (*Guevurá*) from state locking (`_lock`) and external I/O (`_io_lock`). External side effects (`before_commit` and `external_materialize`) complete *before* `_tiferet_state` is published, preventing concurrent readers from ever observing unmaterialized states, while providing native `asyncio` support (`dispatch_async()`, `execute_goal_async()`).
2. **Canonical 22-Channel ROTA Topology & Runtime Algebraic Verification:** `CANONICAL_ROTA_PAIRS` defines the 11 bidirectional channel pairs (`forward` / `backward`) across nodes `0..9`, verified for contiguity and graph connectivity via BFS in `validate_topology_axioms()`. At runtime (`verify_rota=True`), `SephiroticEngine` enforces the left-inverse invariant `backward(forward(state)) == state` on every history snapshot, while `verify_rota_laws()` verifies left-inverse and idempotency properties across sample sets.
3. **Tamper-Evident $O(1)$ Write-Ahead Log (`WriteAheadLogSink`):** Persists frames formatted as `LSN|CRC32|CHAIN_HASH|JSON_PAYLOAD
` with `SHA-256` / `HMAC-SHA256` hash chaining, `os.fsync()`, parent directory `fsync`, cross-platform file locking (`fcntl.flock` / `msvcrt.locking`), $O(1)$ EOF tail-seek for multi-writer LSN discovery, $O(1)$-RAM streaming startup recovery, Group Commit mode (`sync_mode="deferred"` + `flush_sync()`), and bounded chunked compaction (`compact(..., chunk_size=256)`).
4. **Contiguous IPC-Synchronized Memory (`ZeroGCBuffer`):** Operates over pre-allocated `multiprocessing.shared_memory.SharedMemory` segments sliced into cached, typed `memoryview` buffers (`offset = (level * nodes_per_level + node) * stride`) with inter-process `ipc_lock()`, eliminating dynamic heap object churn inside hot loops (**5.47x–7.10x** measured speedup with **0 bytes** net heap growth).
5. **Allowlist Guardrails & `RLIMIT` Subprocess Sandbox (`sfa_ai`):** Isolates generative models (OpenAI Responses API with native `json_schema` Structured Outputs or local Ollama/vLLM endpoints) inside *Jésed*, validates every tool call in *Guevurá* via strict allowlists (AST stdlib allowlists, interprocedural sequence/dataflow cycle detection, HOF recursion tracking, SQL `SELECT`/`WITH` + function allowlist + recursive subquery table allowlist), and executes approved Python code inside `SubprocessPythonSandbox` (`python -I -S`, `env={}`, `RLIMIT_CPU`, `RLIMIT_AS`/`DATA`/`RSS`, `RLIMIT_FSIZE=0`).

---

## Macro-Architecture: The 4 Concentric Layers (*Olamot*)

The codebase enforces an inward **Dependency Rule**: outer layers depend on inner layers, while inner layers never import or depend on outer layers (verified via AST inspection in `tests/test_architecture.py`).

| World (SFA Layer) | Package Path | Engineering Role & Purity | Classical Equivalent |
| :--- | :--- | :--- | :--- |
| **1. Atziluth** *(Archetype)* | `src/sfa/atziluth/` | Pure axioms, `SephirotNode` (`0..9`), `CANONICAL_ROTA_PAIRS` (`22` channels), and BFS connectivity check `validate_topology_axioms()`. Zero mutable state, zero I/O. | Domain Entities / Pure Axioms |
| **2. Briah** *(Creation)* | `src/sfa/briah/` | Typed contracts (`RotaPath`, `ShinReconciler`), `ValidationResult`, `DispatchOutcome`, and algebraic verifiers (`verify_rota_roundtrip`, `verify_rota_laws`). Imports only from Atziluth. | Use Cases / Schema Contracts |
| **3. Yetzirah** *(Formation)* | `src/sfa/yetzirah/` | 2PC `SephiroticEngine` (sync & `async`), `DAAT_ABYSS_BUS` (`ContextVar`), ROTA-verified *Hod* history, and IPC-locked `ZeroGCBuffer`. | State Store / Application Engine |
| **4. Assiah** *(Action)* | `src/sfa/assiah/` | Physical I/O adapters (`MaljutSink`) and `WriteAheadLogSink` (`CRC32`, `HMAC-SHA256` hash chain, Group Commit, chunked compaction). | Adapters / Infrastructure |

---

## Flow Topology: 10 Sephirot (`0..9`) + Ephemeral *Daát* Bus

The system defines **10 canonical node indices `0..9`** connected by **11 dual ROTA pairs (22 bidirectional channels)**. **Daát** (*The Abyss*) is not an eleventh node: it is an **ephemeral transversal context bus** (`contextvars.ContextVar`) initialized at the start of `SephiroticEngine.dispatch_outcome()`, used to pass thread/coroutine-isolated metadata and host the **Shin** reconciler during bounded error recovery, and automatically reset in a `finally` block.

```text
[LAYER 1: INVARIANTS CORE - ATZILUTH]
┌───────────────────────────────────┐
│  0. KÉTER (Root Intent Dispatcher)│ ──► Single entry point for Intents
└───────────────────────────────────┘
                 │
[LAYER 2: MODELING & CONTRACTS - BRIAH]
                 ▼
┌───────────────────────────────────┐      ┌───────────────────────────────────┐
│  1. JOJMÁ (Raw Event Stream)      │ ───► │  2. BINÁ (Schema & Parser)        │
│  Ingests raw signals              │      │  Normalizes and types the payload │
└───────────────────────────────────┘      └───────────────────────────────────┘
                                                            │
[EPHEMERAL TRANSVERSAL BUS - BRIAH / YETZIRAH BOUNDARY]     ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  DAÁT / SHIN (ContextVar Bus & Bounded Entropy Reconciler)                   │
│  Injects thread/coroutine-isolated context and coordinates bounded           │
│  self-healing retries, resetting deterministically when dispatch exits.      │
└──────────────────────────────────────────────────────────────────────────────┘
                 ┌──────────────────────────────────────────┐
                 ▼                                          ▼
[LAYER 3: ORCHESTRATION & STATE - YETZIRAH]
┌───────────────────────────────────┐      ┌───────────────────────────────────┐
│  3. JÉSED (Optimistic Mutator)    │ ───► │  4. GUEVURÁ (Guardrails)          │
│  Proposes candidate state / LLM   │      │  Validates strict allowlists      │
└───────────────────────────────────┘      └───────────────────────────────────┘
                                                            │ (Phase 1: Maljút I/O)
                                                            ▼ (Phase 2: Atomic Commit)
                                           ┌───────────────────────────────────┐
                                           │  5. TIFÉRET (Core State Store)    │
                                           │  2PC Thread-Safe Source of Truth  │
                                           └───────────────────────────────────┘
        ┌───────────────────────────────────────────────────┼───────────────────────────────────────────────────┐
        ▼                                                   ▼                                                   ▼
┌───────────────────────────────────┐      ┌───────────────────────────────────┐      ┌───────────────────────────────────┐
│  6. NÉTSAJ (Post-Commit Hooks)    │      │  7. HOD (ROTA Audit History)      │      │  8. YESOD (ViewModel Buffer)      │
│  Fixed-step & async tasks         │      │  Bounded deque Undo/Redo log      │      │  Decoupled GUI/DTO projection     │
└───────────────────────────────────┘      └───────────────────────────────────┘      └───────────────────────────────────┘
                                                                                                                │
[LAYER 4: INFRASTRUCTURE & I/O - ASSIAH]                                                                        ▼
                                                                                               ┌───────────────────────────────────┐
                                                                                               │  9. MALJÚT (I/O Sink & Sandbox)   │
                                                                                               │  WAL / RLIMIT Sandbox / Network   │
                                                                                               └───────────────────────────────────┘
```

---

## Quick Start: Agentic Swarm with Allowlist Guardrails & `RLIMIT` Sandbox

```python
from sfa_ai import (
    AstCodeSafetyGuard,
    CompositeGuevuraGuard,
    SqlReadOnlyGuard,
    SubprocessPythonSandbox,
    SwarmOrchestrator,
    ToolAllowlistGuard,
    build_gpt61_sol_planner,
)

# 1. Planner in Jesed (3) using OpenAI Responses API with Structured Outputs
planner = build_gpt61_sol_planner(reasoning_effort="medium")

# 2. Strict allowlist guardrails in Guevura (4)
guard = CompositeGuevuraGuard(
    rules=(
        ToolAllowlistGuard(frozenset({"sql_query", "python_exec"})),
        SqlReadOnlyGuard(allowed_tables=frozenset({"users", "orders"}), max_tables=4),
        AstCodeSafetyGuard(),
    )
)

# 3. Orchestrator with 2PC atomicity, bounded Shin retries, and surgical plan_id rollback
swarm = SwarmOrchestrator(planner=planner, guard=guard, max_reflection_steps=3)
approved = swarm.execute_goal("Summarize active orders without modifying data")

# 4. Isolated subprocess execution with OS resource limits (RLIMIT_CPU / RLIMIT_AS / FSIZE=0)
sandbox = SubprocessPythonSandbox(timeout_seconds=2.0, max_memory_mb=128)
result = sandbox.execute_code("import math
print(math.gcd(48, 18))")
```

For local or air-gapped environments, replace `build_gpt61_sol_planner()` with `build_local_ollama_planner(model="qwen2.5-coder:14b")`.

---

## Security & Institutional Threat Model

SFA enforces **defense-in-depth** across every execution boundary and defines explicit extension seams for enterprise infrastructure:

| Architectural Boundary | Standard Core Contract (Zero-Dependency Stdlib) | Enterprise Production Adapter |
| :--- | :--- | :--- |
| **Execution Sandbox (`Maljút` / Python)** | `SubprocessPythonSandbox` (`python -I -S`, `env={}`, purged `sys.modules`, `RLIMIT_CPU/AS/DATA/FSIZE=0`) | Firecracker microVMs, gVisor (`runsc`), or Wasmtime |
| **Database Boundary (`Maljút` / SQL)** | `SqlReadOnlyGuard` (`SELECT`/`WITH` allowlist, function allowlist, subquery/backtick/bracket table allowlist, join cap) | Dedicated `READ ONLY` DB role + `statement_timeout` + AST SQL parser (`sqlglot`) |
| **Tamper-Evident Persistence (`WriteAheadLogSink`)** | $O(1)$ tail-seek `LSN|CRC32|SHA256_CHAIN|JSON` + `HMAC-SHA256` + Group Commit + chunked compaction | PostgreSQL / SQLite WAL mode / EventStoreDB for multi-node consensus |
| **Concurrency & Async (`Yetzirah`)** | Atomic 2PC (`external_materialize` before state commit, zero *Read Uncommitted*), `dispatch_async()`, surgical `rollback_plan(plan_id)` | Temporal / Ray actor runtime for distributed horizontal sharding |
| **Shared Memory IPC (`ZeroGCBuffer`)** | Contiguous `[levels][nodes_per_level]` `SharedMemory` with `create=True/False`, bounded slice cache, and `ipc_lock()` (`flock` / `msvcrt`) | POSIX shared memory with lock-free C/Rust atomics for ultra-low-latency HFT |

---

## Benchmarks: Zero-GC vs. Python Heap

Running `python benchmarks/bench_zero_gc.py` across a **3-level topology (30 Sephirotic slots)** for **5,000 ticks**:

| Metric | `ZeroGCBuffer` (`SharedMemory`) | Immutable Heap Objects | Improvement |
| :--- | :--- | :--- | :--- |
| **Throughput** | **139,046 – 227,567 ticks/s** | 19,595 – 41,569 ticks/s | **5.47x – 7.10x faster** |
| **Mean Latency (`avg`)** | **4.39 – 7.19 µs** | 24.06 – 51.03 µs | **-81% to -86% latency** |
| **Hot-Loop Heap Allocation (`tracemalloc`)** | **0 bytes net** (≤256 B iterator frame) | 4,352 bytes | **Zero object churn in hot loop** |

---

## Repository Structure

```text
sephirotic_flow_architecture/
├── .github/
│   └── workflows/
│       └── ci.yml                        # Automated CI: mypy --strict, pytest & examples
├── benchmarks/
│   └── bench_zero_gc.py                  # Latency and memory benchmark: Zero-GC vs. Heap
├── docs/
│   └── paper/
│       └── SFA_English_Whitepaper_v1.1.0.docx  # Complete formal technical specification
├── examples/
│   ├── ex01_sudoku_kabbalistico/         # Rule engine, Shin reconciliation, and ROTA Undo/Redo
│   ├── ex02_ai_swarm_demo/               # Unsafe SQL/AST blocking and Shin convergence
│   ├── ex03_zero_gc_game_loop/           # Fixed-step 60 Hz loop with 0 bytes allocated on heap
│   ├── ex04_wal_resilient_ledger/        # Double-entry ledger with fsync Write-Ahead Log
│   ├── ex05_gpt61_sol_reconciliation/    # Multi-scenario suite (mock & --live GPT-6.1 Sol)
│   └── ex06_hybrid_ledger_ai_pipeline/   # Hybrid AI Agent + double-entry accounting + WAL
├── src/
│   ├── sfa/                              # Core architecture organized across the 4 Worlds
│   │   ├── atziluth/                     # Layer 1: Axioms, 0..9 nodes, 22 ROTA pairs, BFS check
│   │   ├── briah/                        # Layer 2: ROTA protocols, Shin, algebraic law verifiers
│   │   ├── yetzirah/                     # Layer 3: 2PC SephiroticEngine, Daát Bus, ZeroGCBuffer
│   │   └── assiah/                       # Layer 4: MaljutSink & HMAC-chained WriteAheadLogSink
│   └── sfa_ai/                           # Agentic extension (adapters, guardrails, sandbox, reconciler)
├── tests/                                # Full test & red-team audit suite (37 files, 50 tests)
├── CITATION.cff                          # Academic citation metadata
├── claude.md                             # Architectural guide & invariants for LLM assistants
├── LICENSE                               # MIT License
├── pyproject.toml                        # Package configuration and mypy --strict setup
└── README.md
```

---

## Executable Examples and Local Verification

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 1. Strict static type checking (37 files) and full test suite (50 tests)
mypy src tests examples benchmarks && pytest -v

# 2. Deterministic execution of all 6 reference examples
python examples/ex01_sudoku_kabbalistico/main.py
python examples/ex02_ai_swarm_demo/main.py
python examples/ex03_zero_gc_game_loop/main.py
python examples/ex04_wal_resilient_ledger/main.py
python examples/ex05_gpt61_sol_reconciliation/main.py
python examples/ex06_hybrid_ledger_ai_pipeline/main.py

# 3. Zero-GC memory and throughput benchmark
python benchmarks/bench_zero_gc.py
```

---

## Academic Citation

```bibtex
@techreport{SFA2026,
  author      = {Alcober, E.},
  title       = {Sephirotic Flow Architecture (SFA): Zero-Dependency Deterministic State & Symbolic AI Guardrail Pattern},
  institution = {Independent Systems Architecture Research},
  year        = {2026},
  version     = {1.1.0},
  url         = {https://github.com/ealcober/sephirotic_flow_architecture}
}
```
