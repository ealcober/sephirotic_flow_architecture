# Sephirotic Flow Architecture (SFA)

[![Python](https://img.shields.io/badge/Python-3.12%2B%20%7C%20mypy%20--strict-blue.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-0%20External%20%7C%20Stdlib%20Only-brightgreen.svg)](#executable-examples-and-local-verification)
[![Memory Model](https://img.shields.io/badge/Memory-Zero--GC%20%7C%205.47x%20Speedup-success.svg)](#benchmarks-zero-gc-vs-python-heap)
[![Formalism](https://img.shields.io/badge/Formalism-Bounded%20Convergence%20%7C%20ROTA-purple.svg)](#macro-architecture-the-4-concentric-layers-olamot)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Sephirotic Flow Architecture (SFA)** is a deterministic, zero-dependency software architectural pattern in **Python 3.12+** that synthesizes **Clean Architecture**, **CQRS** (*Command Query Responsibility Segregation*), and **Unidirectional State Flow** over a Directed Acyclic Graph (DAG) topology of **4 concentric layers** (*Olamot*), **3 control columns** (*Kavim*), **10 canonical functional nodes `0..9`** (*Sephirot*), **1 ephemeral transversal context bus** (*Daát* via `contextvars.ContextVar`), and **22 bidirectional transformation channels** (*Netivot / ROTA*).

Implemented exclusively on top of the **Python standard library**, SFA provides an auditable control loop for **high-frequency deterministic state updates** (via contiguous `SharedMemory` views) and **bounded self-healing orchestration for Agentic AI** (`sfa_ai`).

> **Full Technical Specification (Whitepaper):** Consult the formal specification document at [`docs/paper/Arquitectura_Sefirotica_Actualizada_v1.1.0.docx`](docs/paper/Arquitectura_Sefirotica_Actualizada_v1.1.0.docx) (and its Markdown source at [`docs/paper/Arquitectura_Sefirotica_v1.1.0.md`](docs/paper/Arquitectura_Sefirotica_v1.1.0.md)).

---

## Why SFA? Architectural Principles

1. **Thread-Safe Deterministic State Transitions & Bounded Convergence:** Strictly separates optimistic or stochastic proposal generation (*Jésed*) from formal invariant validation (*Guevurá*). State commits into *Tiféret* are serialized via a reentrant lock (`threading.RLock`), and validation rejections trigger a bounded reconciliation loop (*Daát / Shin*) capped at `max_reconciliation_steps`, guaranteeing finite termination without infinite reflection loops.
2. **Bidirectional Traceability & Reversible Projections (ROTA Protocol):** Communication edges are modeled as 11 bidirectional channel pairs (`forward` / `backward`). State projection and serialization paths (such as *Tiféret ↔ Yesod* and *Hod ↔ Yesod*) implement exact mathematical inverses (`backward(forward(x)) == x`), enabling lossless *Undo/Redo* (backed by a bounded `collections.deque(maxlen=max_history)` to prevent memory leaks) and deterministic state rehydration.
3. **Contiguous Zero-GC Memory Buffer (`ZeroGCBuffer`):** High-frequency numeric loops operate over pre-allocated `multiprocessing.shared_memory.SharedMemory` segments sliced into typed `memoryview` buffers (`offset = (level * 10 + node) * stride`), eliminating dynamic heap allocations inside the hot loop (**5.47x–7.81x** measured speedup with **0 bytes** allocated on the traced Python heap).
4. **Application-Layer Pre-Execution Guardrails for Agentic AI (`sfa_ai`):** Isolates generative models (such as **GPT-6.1 Sol** via the OpenAI Responses API or local models via Ollama/vLLM) inside *Jésed* and validates every tool call in *Guevurá* using strict **allowlists** (AST module/attribute allowlisting for Python and `SELECT`/`WITH`/`EXPLAIN` prefix allowlisting for SQL) before *Maljút* can materialize any side effect.

---

## Macro-Architecture: The 4 Concentric Layers (*Olamot*)

The codebase enforces an inward **Dependency Rule**: outer layers depend on inner layers, while inner layers never import or depend on outer layers.

| World (SFA Layer) | Package Path | Engineering Role & Purity | Classical Equivalent |
| :--- | :--- | :--- | :--- |
| **1. Atziluth** *(Archetype)* | `src/sfa/atziluth/` | Pure axioms, immutable constants, and `SephirotNode` (`0..9`). Zero mutable state and zero I/O. | Domain Entities / Pure Core |
| **2. Briah** *(Creation)* | `src/sfa/briah/` | Typed contracts (`Protocol`), `ValidationResult`, `RotaPath`, and `ShinReconciler` interfaces. Imports only from Atziluth. | Use Cases / Schema Contracts |
| **3. Yetzirah** *(Formation)* | `src/sfa/yetzirah/` | Thread-safe `SephiroticEngine`, `DAAT_ABYSS_BUS` (`ContextVar`), bounded *Hod* history, and `ZeroGCBuffer`. | State Store / Application Engine |
| **4. Assiah** *(Action)* | `src/sfa/assiah/` | Physical I/O adapters (`MaljutSink` and `WriteAheadLogSink` with `fsync`). | Adapters / Infrastructure |

---

## Flow Topology: 10 Sephirot (`0..9`) + Ephemeral *Daát* Bus

The system defines **10 canonical node indices `0..9`**. **Daát** (*The Abyss*) is not an eleventh node: it is an **ephemeral transversal context bus** (`contextvars.ContextVar`) initialized at the start of `SephiroticEngine.dispatch()`, used to pass thread/coroutine-isolated metadata and host the **Shin** reconciler during error recovery, and automatically reset in a `finally` block.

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
│  self-healing retries, resetting deterministically when dispatch() exits.    │
└──────────────────────────────────────────────────────────────────────────────┘
                 ┌──────────────────────────────────────────┐
                 ▼                                          ▼
[LAYER 3: ORCHESTRATION & STATE - YETZIRAH]
┌───────────────────────────────────┐      ┌───────────────────────────────────┐
│  3. JÉSED (Optimistic Mutator)    │ ───► │  4. GUEVURÁ (Guardrails)          │
│  Proposes candidate state / LLM   │      │  Validates strict invariants      │
└───────────────────────────────────┘      └───────────────────────────────────┘
                                                            │ (If valid)
                                                            ▼
                                           ┌───────────────────────────────────┐
                                           │  5. TIFÉRET (Core State Store)    │
                                           │  Thread-Safe Source of Truth      │
                                           └───────────────────────────────────┘
        ┌───────────────────────────────────────────────────┼───────────────────────────────────────────────────┐
        ▼                                                   ▼                                                   ▼
┌───────────────────────────────────┐      ┌───────────────────────────────────┐      ┌───────────────────────────────────┐
│  6. NÉTSAJ (Fixed-Step Scheduler) │      │  7. HOD (Bounded Audit Log)       │      │  8. YESOD (ViewModel Buffer)      │
│  Fixed-step loops & async tasks   │      │  Bounded deque Undo/Replay log    │      │  Decoupled GUI/DTO projection     │
└───────────────────────────────────┘      └───────────────────────────────────┘      └───────────────────────────────────┘
                                                                                                                │
[LAYER 4: INFRASTRUCTURE & I/O - ASSIAH]                                                                        ▼
                                                                                               ┌───────────────────────────────────┐
                                                                                               │  9. MALJÚT (I/O Sink & Renderer)  │
                                                                                               │  DOM / WebGL / Network / WAL      │
                                                                                               └───────────────────────────────────┘
```

### Bidirectional Dynamics (Inspired by Adjoint Functors $F \dashv G$)

* **Downward Flow (*Lightning Flash* — $F$):** An intent enters via **Kéter (0)**, is parsed and typed in **Jojmá/Biná (1–2)**, receives isolated context in **Daát**, generates a candidate state in **Jésed (3)**, and is checked by **Guevurá (4)**. If valid, it commits atomically into **Tiféret (5)**, triggers scheduled work in **Nétsaj (6)**, appends a bounded snapshot in **Hod (7)**, projects an immutable *ViewModel* in **Yesod (8)**, and executes physical I/O in **Maljút (9)**.
* **Upward Flow (*Return Path* — $G$):** External events captured in **Maljút (9)** are normalized in **Yesod (8)** and re-dispatched as domain intents through **Kéter (0)**, while inverse `RotaPath.backward()` transformations enable lossless state rollback and WAL rehydration.

---

## Quick Start: Bounded Self-Healing Agentic Swarm (`GPT-6.1 Sol`)

The `sfa_ai` package connects reasoning models (using only `urllib.request` + `json`) with strict allowlist validators in *Guevurá* and bounded reflection cycles in *Shin*:

```python
from sfa_ai import (
    AstCodeSafetyGuard,
    CompositeGuevuraGuard,
    SqlReadOnlyGuard,
    SwarmOrchestrator,
    ToolAllowlistGuard,
    build_gpt61_sol_planner,
)

# 1. Planner in Jesed (3) using OpenAI Responses API (gpt-6.1-sol)
planner = build_gpt61_sol_planner(reasoning_effort="medium")

# 2. Strict allowlist guardrails in Guevura (4)
guard = CompositeGuevuraGuard(
    rules=(
        ToolAllowlistGuard(frozenset({"sql_query", "python_exec"})),
        SqlReadOnlyGuard(),      # Enforces SELECT/WITH/EXPLAIN prefix; blocks chaining & DDL/DML
        AstCodeSafetyGuard(),    # Enforces pure-stdlib module allowlist & blocks dunder attributes
    )
)

# 3. Orchestrator with bounded reconciliation in Daat/Shin
swarm = SwarmOrchestrator(planner=planner, guard=guard, max_reflection_steps=3)
approved = swarm.execute_goal("Audit active users without modifying the database")
```

For local or air-gapped environments, replace `build_gpt61_sol_planner()` with `build_local_ollama_planner(model="qwen2.5-coder:14b")`.

### Security & Production Threat Model

* **Application-Layer Guardrails vs. OS Sandboxing:** `AstCodeSafetyGuard` and `SqlReadOnlyGuard` provide deterministic pre-execution filtering at the application boundary to catch unsafe or hallucinated tool calls early. In production environments executing untrusted code or queries, always pair `sfa_ai` with OS/container isolation (e.g., gVisor, Firecracker, `seccomp`) and database-level `READ ONLY` credentials.
* **Single-Process Shared Memory:** `ZeroGCBuffer` is designed for single-process, low-jitter numeric loops (`float64` / fixed-size primitives). Sharing a `SharedMemory` segment across separate OS processes requires external inter-process synchronization primitives.

---

## Benchmarks: Zero-GC vs. Python Heap

Running `python benchmarks/bench_zero_gc.py` across a **3-level topology (30 Sephirotic slots)** for **5,000 ticks**:

| Metric | `ZeroGCBuffer` (`SharedMemory`) | Immutable Heap Objects | Improvement |
| :--- | :--- | :--- | :--- |
| **Throughput** | **227,567 ticks/s** | 41,569 ticks/s | **5.47x faster** |
| **Mean Latency (`avg`)** | **4.39 µs** | 24.06 µs | **-81.7% latency** |
| **Tail Latency (`p99`)** | **13.26 µs** | 47.68 µs | **-72.2% jitter** |
| **Hot-Loop Heap Allocation (`tracemalloc`)** | **0 bytes** | 4,352 bytes | **Zero-GC in hot loop** |

---

## Repository Structure

```text
sephirotic_flow_architecture/
├── benchmarks/
│   └── bench_zero_gc.py                  # Latency and memory benchmark: Zero-GC vs. Heap
├── docs/
│   └── paper/                            # Formal technical whitepaper (v1.1.0 .md & .docx)
├── examples/
│   ├── ex01_sudoku_kabbalistico/         # Rule engine, Shin reconciliation, and ROTA Undo/Redo
│   ├── ex02_ai_swarm_demo/               # Unsafe SQL/AST blocking and Shin convergence
│   ├── ex03_zero_gc_game_loop/           # Fixed-step 60 Hz loop with 0 bytes allocated on heap
│   ├── ex04_wal_resilient_ledger/        # Double-entry ledger with fsync Write-Ahead Log
│   ├── ex05_gpt61_sol_reconciliation/    # Multi-scenario suite (mock & --live GPT-6.1 Sol)
│   └── ex06_hybrid_ledger_ai_pipeline/   # Hybrid AI Agent + double-entry accounting + WAL
├── src/
│   ├── sfa/                              # Core architecture organized across the 4 Worlds
│   │   ├── atziluth/                     # Layer 1: Axioms, 0..9 indices, and pure constants
│   │   ├── briah/                        # Layer 2: ROTA protocols, Shin, and contracts
│   │   ├── yetzirah/                     # Layer 3: SephiroticEngine, Daát Bus, and ZeroGCBuffer
│   │   └── assiah/                       # Layer 4: I/O adapters and WriteAheadLogSink
│   └── sfa_ai/                           # Agentic extension (adapters, guardrails, reconciler)
├── tests/                                # Full test suite (34 typed files, 21 passing tests)
├── CITATION.cff                          # Academic citation metadata
├── claude.md                             # Architectural guide & invariants for LLM assistants
├── LICENSE                               # MIT License
├── pyproject.toml                        # Package configuration and mypy --strict setup
└── README.md
```

---

## Executable Examples and Local Verification

All examples and tests run offline without API keys or external network dependencies (`ex05` and `ex06` also support `--live` with `OPENAI_API_KEY` or `--ollama`):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 1. Strict static type checking (34 files) and full test suite (21 tests)
mypy src tests examples benchmarks && pytest -v

# 2. Deterministic execution of all 6 reference examples
python examples/ex01_sudoku_kabbalistico/main.py
python examples/ex02_ai_swarm_demo/main.py
python examples/ex03_zero_gc_game_loop/main.py
python examples/ex04_wal_resilient_ledger/main.py
python examples/ex05_gpt61_sol_reconciliation/main.py
python examples/ex06_hybrid_ledger_ai_pipeline/main.py

# 3. Live execution against GPT-6.1 Sol (optional, requires OPENAI_API_KEY)
python examples/ex05_gpt61_sol_reconciliation/main.py --live
python examples/ex06_hybrid_ledger_ai_pipeline/main.py --live

# 4. Zero-GC memory and throughput benchmark
python benchmarks/bench_zero_gc.py
```

---

## Academic Citation

If you reference this architecture in academic papers or engineering projects, use GitHub's **"Cite this repository"** button or the following BibTeX entry:

```bibtex
@techreport{SFA2026,
  author      = {Alcober, E.},
  title       = {Sephirotic Flow Architecture (SFA): Formalización Fractal, Categórica y Zero-GC para Sistemas Concurrentes Críticos e IA Agéntica},
  institution = {Independent Systems Architecture Research},
  year        = {2026},
  version     = {1.1.0},
  url         = {https://github.com/ealcober/sephirotic_flow_architecture}
}
```