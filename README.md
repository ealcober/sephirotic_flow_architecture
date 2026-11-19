# Sephirotic Flow Architecture (SFA)

[![Python](https://img.shields.io/badge/Python-3.12%2B%20%7C%20mypy%20--strict-blue.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-0%20External%20%7C%20Stdlib%20Only-brightgreen.svg)](#executable-examples-and-local-verification)
[![Memory Model](https://img.shields.io/badge/Memory-Zero--GC%20%7C%205.47x%20Speedup-success.svg)](#benchmarks-zero-gc-vs-python-heap)
[![Formalism](https://img.shields.io/badge/Math-Category%20Theory%20%7C%20Banach%20Fixed--Point-purple.svg)](#macro-architecture-the-4-concentric-layers-olamot)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Sephirotic Flow Architecture (SFA)** is an industrial-grade hybrid architectural pattern that synthesizes **Clean Architecture**, **CQRS** (*Command Query Responsibility Segregation*), and **Unidirectional State Flow** over a Directed Acyclic Graph (DAG) topology of **4 concentric layers** (*Olamot*), **3 control columns** (*Kavim*), exactly **10 indexable functional nodes `0..9`** (*Sephirot*), **1 ephemeral transversal context bus** (*Daát*), and **22 bidirectional transformation channels** (*Netivot / ROTA*).

Implemented entirely on top of the **Python 3.12+ standard library** (zero third-party dependencies in production), SFA resolves the trilemma between **stochastic creativity, deterministic safety, and real-time performance** for mission-critical concurrent systems, **60+ FPS** simulations, and **Multi-Agent AI Swarms**.

> **Full Technical Specification (Whitepaper):** Consult the formal specification document at [`docs/paper/Arquitectura_Sefirotica_Actualizada_v1.1.0.docx`](docs/paper/Arquitectura_Sefirotica_Actualizada_v1.1.0.docx).

---

## Why SFA? Architectural Advantages

1. **Absolute Determinism and Mathematical Convergence:** Strictly separates optimistic or stochastic change generation (*Jésed*) from formal invariant validation (*Guevurá*). Through metric contraction (Banach Fixed-Point Theorem), every mutation converges toward a single consolidated, immutable state (*Tiféret*), eradicating race conditions.
2. **Bidirectional Traceability (ROTA Protocol):** The 22 communication pathways operate as **11 pairs of inverse middlewares** (`forward` / `backward`). Every downward transformation has an exact upward inverse, enabling forensic auditing, *Time-Travel Debugging*, and atomic rollbacks with zero data loss.
3. **Fractal Hyperscalability (Zero-GC Superposition):** Each functional node can recursively nest a complete instance of the architecture (order $N$) without causing combinatorial RAM explosion ($O(10^N)$). All subtrees operate over contiguous shared memory views (`multiprocessing.shared_memory.SharedMemory` + `memoryview`) indexed via bitwise offsets, eliminating dynamic heap allocations (**5.47x** measured speedup).
4. **Hallucination Control in Agentic AI (`sfa_ai`):** Isolates generative models (such as **GPT-6.1 Sol** via the Responses API or local models on Ollama/vLLM) inside the expansive column and subjects them to deterministic AST/SQL/domain guardrails in the restrictive column. An ephemeral entropy-assimilation middleware (*Daát / Shin*) intercepts validation rejections and enforces bounded self-correction cycles before authorizing any physical side effects (*Tool Calling*).

---

## Macro-Architecture: The 4 Concentric Layers (*Olamot*)

The system enforces a strict inward **Dependency Rule**: outer layers know about and depend on inner layers, whereas inner layers never import or depend on outer layers.

| World (SFA Layer) | Engineering Role | Responsibility & Purity | Classical Equivalent |
| :--- | :--- | :--- | :--- |
| **1. Atziluth** *(Archetype)* | **Invariants Core** | Pure mathematical axioms, immutable constants, and domain rules. Zero mutable state and zero I/O. | Domain Entities / Pure Core |
| **2. Briah** *(Creation)* | **Modeling & Schemas** | Data contracts (`Protocol`), strict parsers, and structural validation of incoming signals. | Use Cases / Schema Validators |
| **3. Yetzirah** *(Formation)* | **Orchestration & State** | Mutation engine, constraint solver, central store (*Tiféret*), and projection buffers. | State Store / Application Logic |
| **4. Assiah** *(Action)* | **Infrastructure & I/O** | Rendering (DOM, Canvas/WebGL), physical persistence (*Write-Ahead Log* with `fsync`), networking, and event capture. | Adapters / UI / Infrastructure |

---

## Flow Topology: 10 Sephirot (`0..9`) + Ephemeral *Daát* Bus

In accordance with the structural axiom (*"ten and not nine, ten and not eleven"*) and contiguous memory alignment, the system contains **exactly 10 persistent nodes indexed from `0` to `9`**. **Daát** (*The Abyss*) is not an eleventh Sephirah: it is an **ephemeral transversal context bus** (`contextvars.ContextVar`) that exists solely during the dispatch cycle, injects thread/coroutine-isolated dependencies, hosts the **Shin** (*YHSVH*) reconciler, and is torn down upon completion.

```text
[LAYER 1: INVARIANTS CORE - ATZILUTH]
┌───────────────────────────────────┐
│  0. KÉTER (Root Intent Dispatcher)│ ──► Single entry point for Intents
└───────────────────────────────────┘
                 │
[LAYER 2: MODELING & SCHEMAS - BRIAH]
                 ▼
┌───────────────────────────────────┐      ┌───────────────────────────────────┐
│  1. JOJMÁ (Raw Event Stream)      │ ───► │  2. BINÁ (Schema & Parser)        │
│  Ingests raw signals              │      │  Normalizes and types the payload │
└───────────────────────────────────┘      └───────────────────────────────────┘
                                                            │
[EPHEMERAL TRANSVERSAL BUS - BRIAH / YETZIRAH BOUNDARY]     ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  DAÁT / SHIN (ContextVar Bus & Harmonic Entropy Reconciler - YHSVH)          │
│  Injects thread/coroutine-isolated dependencies and absorbs validation       │
│  failures (Self-Healing Loop), tearing down at the end of the cycle.         │
└──────────────────────────────────────────────────────────────────────────────┘
                 ┌──────────────────────────────────────────┐
                 ▼                                          ▼
[LAYER 3: ORCHESTRATION & STATE - YETZIRAH]
┌───────────────────────────────────┐      ┌───────────────────────────────────┐
│  3. JÉSED (Optimistic Mutator)    │ ───► │  4. GUEVURÁ (Guardrails)          │
│  Proposes candidate state / LLM   │      │  Validates absolute invariants    │
└───────────────────────────────────┘      └───────────────────────────────────┘
                                                            │ (If valid)
                                                            ▼
                                           ┌───────────────────────────────────┐
                                           │  5. TIFÉRET (Core State Store)    │
                                           │  Single Source of Truth           │
                                           └───────────────────────────────────┘
        ┌───────────────────────────────────────────────────┼───────────────────────────────────────────────────┐
        ▼                                                   ▼                                                   ▼
┌───────────────────────────────────┐      ┌───────────────────────────────────┐      ┌───────────────────────────────────┐
│  6. NÉTSAJ (Fixed-Step Scheduler) │      │  7. HOD (Telemetry & Audit Log)   │      │  8. YESOD (ViewModel Buffer)      │
│  60+ FPS simulation & async tasks │      │  Serialization & Undo history     │      │  Decoupled GUI projection         │
└───────────────────────────────────┘      └───────────────────────────────────┘      └───────────────────────────────────┘
                                                                                                                │
[LAYER 4: INFRASTRUCTURE & I/O - ASSIAH]                                                                        ▼
                                                                                               ┌───────────────────────────────────┐
                                                                                               │  9. MALJÚT (I/O Sink & Renderer)  │
                                                                                               │  DOM / WebGL / Network / WAL      │
                                                                                               └───────────────────────────────────┘
```

### Bidirectional Dynamics (Adjoint Functors $F \dashv G$)

* **Downward Flow (*Lightning Flash* — $F$):** An intent enters through **Kéter (0)**, is structured in **Jojmá/Biná (1–2)**, receives ephemeral context in **Daát**, generates a candidate proposal in **Jésed (3)**, and passes through the guardrails of **Guevurá (4)**. If all invariants hold, it crystallizes in **Tiféret (5)**, triggers asynchronous tasks in **Nétsaj (6)**, records audit traces in **Hod (7)**, projects the *ViewModel* in **Yesod (8)**, and executes physical I/O in **Maljút (9)**.
* **Upward Flow (*Return Path* — $G$):** A physical event captured in **Maljút (9)** is decoupled from the platform in **Yesod (8)**, translated into a domain intent in **Tiféret (5)**, and re-enters through **Kéter (0)** to initiate a new deterministic cycle.

---

## Quick Start: Anti-Hallucination Agentic Swarm (`GPT-6.1 Sol`)

The `sfa_ai` module connects reasoning models (via `urllib.request` + `json`, with zero external SDKs) to deterministic symbolic validators in *Guevurá* and bounded self-correction in *Shin*:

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

# 2. Deterministic guardrails in Guevura (4)
guard = CompositeGuevuraGuard(
    rules=(
        ToolAllowlistGuard(frozenset({"sql_query", "python_exec"})),
        SqlReadOnlyGuard(),      # Blocks DROP, DELETE, UPDATE, INSERT, ALTER...
        AstCodeSafetyGuard(),    # Parses the AST and blocks os, subprocess, eval, exec...
    )
)

# 3. Orchestrator with bounded reconciliation in Daat/Shin
swarm = SwarmOrchestrator(planner=planner, guard=guard, max_reflection_steps=3)
approved = swarm.execute_goal("Audit active users without modifying the database")
```

For air-gapped or local environments, simply replace `build_gpt61_sol_planner()` with `build_local_ollama_planner(model="qwen2.5-coder:14b")`.

---

## Benchmarks: Zero-GC vs. Python Heap

Running `python benchmarks/bench_zero_gc.py` across a **3-level fractal topology (30 Sephirotic nodes)** for **5,000 ticks**:

| Metric | `ZeroGCBuffer` (`SharedMemory`) | Immutable Heap Objects | Improvement |
| :--- | :--- | :--- | :--- |
| **Throughput** | **227,567 ticks/s** | 41,569 ticks/s | **5.47x faster** |
| **Mean Latency (`avg`)** | **4.39 µs** | 24.06 µs | **-81.7% latency** |
| **Tail Latency (`p99`)** | **13.26 µs** | 47.68 µs | **-72.2% jitter** |
| **Heap Allocation (`tracemalloc`)** | **0 bytes** | 4,352 bytes | **True Zero-GC** |

---

## Repository Structure

```text
sephirotic_flow_architecture/
├── benchmarks/
│   └── bench_zero_gc.py                  # Latency and memory benchmark: Zero-GC vs. Heap
├── docs/
│   └── paper/                            # Full technical whitepaper (v1.1.0 .docx)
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
├── tests/                                # Full test suite (34 typed files, 19 passing tests)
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

# 1. Strict static type checking (34 files) and full test suite (19 tests)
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