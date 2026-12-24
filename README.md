# Sephirotic Flow Architecture (SFA)

[![Python](https://img.shields.io/badge/Python-3.12%2B%20%7C%20mypy%20--strict-blue.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-0%20External%20%7C%20Stdlib%20Only-brightgreen.svg)](#executable-examples-and-local-verification)
[![Memory Model](https://img.shields.io/badge/Memory-Zero--Alloc%20Hot%20Loop-success.svg)](#benchmarks-zero-gc-vs-python-heap)
[![Security & Integrity](https://img.shields.io/badge/Integrity-Write--Ahead%20Commit%20%7C%20HMAC--WAL%20%7C%20RLIMIT%20Sandbox-purple.svg)](#security--institutional-threat-model)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Sephirotic Flow Architecture (SFA)** is a deterministic, zero-dependency software architectural pattern and reference implementation in **Python 3.12+** that synthesizes **Clean Architecture** inward dependency rules, **CQRS**, **write-ahead commits in two phases**, and **Unidirectional State Flow** over a 4-layer (*Olamot*) and 10-node (*Sephirot `0..9`*) topology connected by **11 canonical channel pairs (11 undirected edges, 22 directed arcs)**, walked in both directions of the Tree: descending (*Or Yashar*) and ascending (*Or Chozer*).

Implemented exclusively on top of the **Python standard library**, SFA provides an auditable control loop for **low-jitter deterministic state updates** (via contiguous, IPC-synchronized `SharedMemory` buffers) and **bounded self-healing orchestration for Agentic AI** (`sfa_ai`) with pre-execution AST/SQL allowlist guardrails and OS-level `RLIMIT` subprocess sandboxing. On top of the engine, a sealed `RunContract`, a repair loop that stops with a reason and a work-graph runtime with selective invalidation (see [Work Graphs, Bounded Loops & Harness](#work-graphs-bounded-loops--harness)) carry long-running agentic work.

> **Full Technical Specification (Whitepaper):** Consult the formal specification document at [`docs/paper/SFA_English_Whitepaper_v1.4.0.docx`](docs/paper/SFA_English_Whitepaper_v1.4.0.docx) or its PDF, [`docs/paper/SFA_English_Whitepaper_v1.4.0.pdf`](docs/paper/SFA_English_Whitepaper_v1.4.0.pdf).

---

## Why SFA? Institutional Architectural Guarantees

1. **Write-Ahead Commit in Two Phases & Non-Blocking I/O:** `SephiroticEngine` separates optimistic proposal generation (*Jésed*) and invariant validation (*Guevurá*) from state locking (`_lock`) and external I/O (`_io_lock`). Phase 1 (under `_io_lock`): `before_commit` and `external_materialize` receive the validated candidate, whose Hod snapshot is already encoded and ROTA-verified. Phase 2 (under `_lock`): the state is published and the version incremented. Readers of `engine.state` only observe states whose Phase 1 completed. When `external_materialize` raises, the state is not published; the caller compensates `before_commit` effects by wrapping `external_materialize` (as `SwarmOrchestrator._materialize_candidate` does). `redo()` runs Phase 1 again: `before_commit` and the `external_materialize` passed to `redo()`. A dispatch's own `external_materialize` is not stored; pass the effect to `redo()` when the undone dispatch carried one. Native `asyncio` support: `dispatch_async()`, `execute_goal_async()`. Guevura validates every candidate against its base state. When `on_commit` returns a different object, Tiferet sends it back to Guevura (canonical pair 6) before any side effect; an invalid result is rejected. `reconcile_concurrent` must preserve the Guevura invariant (in `SwarmOrchestrator` it only retracts approved plans). The repair loop stops with a reason: `blocked` (a blocking defect, no retry), `stalled` (same defect fingerprint repeated, opt-in via `stall_patience`), `exhausted` (budget spent) or `rejected` (no reconciler). The last invalid draft is never published. Structured defects reach Shin through the Daat bus.
2. **Canonical Flow Map & Runtime Algebraic Verification:** The 10 nodes name the stages of `SephiroticEngine`'s pipeline. The 11 canonical pairs (11 undirected edges, i.e. 22 directed arcs) form the conceptual flow map, validated structurally by `validate_topology_axioms()`: contiguous indices 0..9, distinct edges and BFS connectivity. The engine runs a fixed pipeline of optional stage hooks; the topology documents that flow without constraining execution. At runtime (`verify_rota=True`), every Hod snapshot is checked to decode back to the exact state (`backward(forward(state)) == state`) before any side effect runs, and the algebraic verifiers `verify_rota_roundtrip()` / `verify_rota_laws()` check left inverse and forward stability over sample sets.
3. **Tamper-Evident $O(1)$ Write-Ahead Log (`WriteAheadLogSink`):** Persists frames formatted as `LSN|CRC32|CHAIN_HASH|JSON_PAYLOAD\n` with `SHA-256` / `HMAC-SHA256` hash chaining, `os.fsync()`, parent directory `fsync`, cross-platform file locking (`fcntl.flock` / `msvcrt.locking`), $O(1)$ EOF tail-seek for multi-writer LSN discovery, $O(1)$-RAM streaming startup recovery, Group Commit mode (`sync_mode="deferred"` + `flush_sync()`), and compaction into frames of at most `chunk_size` records (`compact(..., chunk_size=256)`; the snapshot is held in memory). On open, the WAL streams every frame verifying CRC32 and the hash chain. An incomplete last line (interrupted write) is truncated and fsynced together with its directory. Any complete invalid line stops the open with `WalIntegrityError` and leaves the file untouched for analysis. Frames have exactly four fields, `LSN|CRC32|CHAIN|JSON`; any other shape fails verification. Under the exclusive lock, an incomplete tail left by an interrupted writer is truncated before the next frame is appended. Every writer of a log file uses `WriteAheadLogSink`; the `.lock` file is cooperative. Before appending, the last frame is verified against its predecessor in $O(1)$; full chain verification runs on open and in `recover_batches()`. Frames are numbered contiguously from 1; a gap fails verification. Each frame is chained with SHA-256 (detects accidental corruption) or, with `hmac_key`, HMAC-SHA256 (detects tampering by anyone without the key). Tail truncation is detected by anchoring `head()` outside the file and comparing it after opening. `IdempotentActionLog` records `PREPARED` and `COMMITTED` per `action_id` in a WAL: an external effect runs at most once across restarts, and an action left `prepared` is reported instead of repeated. Several instances and processes may share one log: every write is conditioned on the WAL head under its exclusive lock. `WriteAheadLogSink.append_if_head()` appends only when the log head is the expected one and raises `WalHeadMismatch` otherwise; `recover_with_head()` returns the records and the head read together. `compact()` re-reads the log and rewrites it with one record per recorded action (committed or in doubt); re-anchor `head()` after compacting.
4. **Contiguous IPC-Synchronized Memory (`ZeroGCBuffer`):** Operates over pre-allocated `multiprocessing.shared_memory.SharedMemory` segments sliced into cached, typed `memoryview` buffers (`offset = (level * nodes_per_level + node) * stride`) with inter-process `ipc_lock()`. The state is shared across processes without copies and updated in place: `tracemalloc` measures 0 net bytes in the hot loop.
5. **Allowlist Guardrails & `RLIMIT` Subprocess Sandbox (`sfa_ai`):** Isolates generative models (OpenAI Responses API with native `json_schema` Structured Outputs (`strict=False` for open tool arguments) or local Ollama/vLLM endpoints) inside *Jésed*, validates every tool call in *Guevurá* via strict allowlists (AST stdlib allowlists, interprocedural sequence/dataflow cycle detection, HOF recursion tracking, formatting widths and precisions of the `%` operator and f-string format specs bounded by `MAX_STRING_LITERAL_LEN`, SQL `SELECT`/`WITH` + function allowlist + from-clause table allowlist). `SqlReadOnlyGuard` is a lexical defense-in-depth filter: it compacts whitespace-separated qualified names (`schema . table` → `schema.table`), evaluates function allowlists and forbidden system catalogs over unquoted identifiers while preserving quoted keyword column names, tracks table positions and lexically scoped CTEs in `FROM`/`JOIN` clauses (including parenthesized joins, `FROM (WITH ...)` subqueries, and CTE join fan-out against `max_tables`), compares fully qualified names against `allowed_tables`, and rejects `TABLE`, `#` and `--` without trailing whitespace. Read-only enforcement belongs to the database: a `READ ONLY` role with `statement_timeout` on PostgreSQL/MySQL, or `sqlite3.Connection.set_authorizer` on SQLite. Approved Python code runs inside `SubprocessPythonSandbox` (`python -I -S`, `env={}`, restricted builtins and an allowlist import hook in a single isolated module namespace, `RLIMIT_CPU`, `RLIMIT_FSIZE=0` and one memory limit, `RLIMIT_AS` or `RLIMIT_DATA` where `AS` is unavailable). With `strict_rlimits=True` (default) any limit that cannot be applied stops execution with exit code 125; with `False` it runs and reports `SFA_RLIMIT_NOT_APPLIED` on stderr. Non-positive `cpu_seconds`, `max_memory_mb` or `timeout_seconds` raise `ValueError` at construction. The parent reads at most `max_output_bytes` (65,536) per stream; beyond that the child is killed and the result is `SANDBOX_OUTPUT_LIMIT_EXCEEDED`. `HarnessPolicyGate` enforces the `RunContract` outside the prompt at execution time: allowed tools, allowed sources, argument shape (required and declared optional arguments) and the tool-call budget. Failures are structured (`ToolFailure`).

---

## Where It Fits

SFA is a control plane, not a model: it decides what may run, checks what was produced and records what happened. Each line names the mechanism, the example that runs it, and what stays with whoever deploys it.

**With LLM agents**

- **Research and due diligence with checkable citations.** A `RunContract` fixes the corpus, parallel branches gather evidence for and against, Guevura rejects any claim without an approved source, and a verifier invalidates only the branch with stale sources. *Example:* `ex07`. *Yours:* the corpus and the freshness rule.
- **Accounting and ERP automation under symbolic invariants.** The model proposes entries, Guevura enforces domain rules (double entry balanced to zero), Shin returns the exact imbalance, and the write-ahead log persists the approved batch. *Example:* `ex06`. *Yours:* the accounting rules and the ERP adapter.
- **Governed text-to-SQL analytics.** Guards filter every SQL query and every Python step before execution, the sandbox runs the approved code, and tool output returns as untrusted data. *Example:* `ex02` (the guards). *Yours:* a `READ ONLY` database role with `statement_timeout`: it is the enforcement boundary, and the SQL guard is defense in depth.
- **Module-by-module code migration.** Agent nodes propose patches and deterministic nodes run the compiler or the type checker; an integration failure invalidates only the module responsible. *Example:* none yet; the mechanism is the one `ex07` runs. *Yours:* the verifiers.
- **Incident remediation behind a human gate.** Read-only branches collect evidence, a node proposes the action, the `ApprovalPackage` carries its lineage and `requires_human_approval`, and `IdempotentActionLog` runs the action at most once. *Example:* `ex07`, which publishes through `IdempotentActionLog.execute_package()`. *Yours:* who approves and how the approval is obtained.
- **Case review with an audit trail.** Missing data stops the run as `blocked` instead of being invented, disagreements travel as `limitations`, and every decision is a `DecisionTraceRecord`. *Example:* `benchmarks/eval_workflows.py`. *Yours:* storing the trace.

**Without agents**

- **Incremental data pipelines.** `SephiroticGraphRuntime` versions each artifact and re-runs only the branch a downstream check invalidates. *Example:* `ex07`. *Yours:* persisting graph state across restarts; the runtime lives in one process.
- **Fixed-step loops and local telemetry.** `ZeroGCBuffer` shares typed memory across processes with `ipc_lock()` and allocates 0 bytes in the hot loop. *Example:* `ex03` and `benchmarks/bench_zero_gc.py`. *Yours:* timing guarantees; the benchmark measures allocations, not latency.
- **Embedded transactional state.** `SephiroticEngine` (versioned OCC, undo and redo) over the hash-chained `WriteAheadLogSink`. *Example:* `ex04`. *Yours:* a single host, where every writer of a log uses `WriteAheadLogSink`.
- **Critical configuration and state machines.** Every change passes its validators before it is published, readers observe only materialized states, and `undo()` restores the previous one. *Example:* `ex01`. *Yours:* the validators.

**Limits.** One host, no distributed consensus, no real-time guarantees and no regulatory certification.

---

## Macro-Architecture: The 4 Concentric Layers (*Olamot*)

The codebase enforces an inward **Dependency Rule**: outer layers depend on inner layers, while inner layers never import or depend on outer layers (verified via AST inspection in `tests/test_architecture.py`).

| World (SFA Layer) | Package Path | Engineering Role & Purity | Classical Equivalent |
| :--- | :--- | :--- | :--- |
| **1. Atziluth** *(Archetype)* | `src/sfa/atziluth/` | Pure axioms, `SephirotNode` (`0..9`), `CANONICAL_ROTA_PAIRS` (11 edges / 22 arcs), structural check `validate_topology_axioms()` (distinct edges, BFS connectivity), the loop and graph vocabulary (`LoopStatus`, `StructuredDefect`, `NodeStatus`) and `validate_flow_graph()`. Zero mutable state, zero I/O. | Domain Entities / Pure Axioms |
| **2. Briah** *(Creation)* | `src/sfa/briah/` | Typed contracts (`RotaPath`, `ShinReconciler`), the sealed `RunContract`, `ValidationResult`, `DispatchOutcome`, `ArtifactEnvelope`, `ApprovalPackage`, `Approval`, `DecisionTraceRecord`, and algebraic verifiers (`verify_rota_roundtrip`, `verify_rota_laws`). Imports only from Atziluth. | Use Cases / Schema Contracts |
| **3. Yetzirah** *(Formation)* | `src/sfa/yetzirah/` | Write-ahead `SephiroticEngine` (sync & `async`), `DAAT_ABYSS_BUS` (`ContextVar`), ROTA-verified *Hod* history, IPC-locked `ZeroGCBuffer`, and the work-graph runtime `SephiroticGraphRuntime`. | State Store / Application Engine |
| **4. Assiah** *(Action)* | `src/sfa/assiah/` | Physical I/O adapters (`MaljutSink`), `WriteAheadLogSink` (`CRC32`, `HMAC-SHA256` hash chain, Group Commit, chunked compaction) and `IdempotentActionLog` (at-most-once external effects, human-approval gate, compaction). Imports only from Atziluth and Briah. | Adapters / Infrastructure |

---

## Flow Topology: 10 Sephirot (`0..9`) + Ephemeral *Daát* Bus

The system defines **10 canonical node indices `0..9`** connected by **11 canonical pairs (11 undirected edges, 22 directed arcs)**. **Daát** (*The Abyss*) is not an eleventh node: it is an **ephemeral transversal context bus** (`contextvars.ContextVar`) initialized at the start of `SephiroticEngine.dispatch_outcome()`, used to pass thread/coroutine-isolated metadata and host the **Shin** reconciler during bounded error recovery, and automatically reset in a `finally` block.

![The Tree of Life of SFA: ten Sephirot with their Latin and Hebrew names, traditional colours and planets, eleven canonical pairs and four layers](docs/diagrams/01-tree-names-and-layers.svg)

**The supernal triad is one unit.** Keter, Jojma and Bina act as one sealed unit: a single immutable `RunContract` carries the goal and budgets, the declared artifacts and the tool and source boundaries. It is sealed once, before the descent, and reaches Guevura through canonical pair 4 (Bina–Guevura); nothing below rewrites it.

**Descending flow (*Or Yashar*).** Every dispatch walks the tree from 0 to 9: Keter (0) dispatches the intent, Jojma (1) ingests it and Bina (2) parses it, inside the Daat bus; Jesed (3) proposes the candidate and Guevura (4) validates it; Tiferet (5) prepares the ROTA-verified Hod snapshot, materializes and publishes the state; then Netsaj (6) runs the post-commit hook, Hod (7) records the previous state in the audit history, Yesod (8) projects the view and Maljut (9) delivers it. Jesed receives, with the intent, the state Tiferet published in the previous cycle: it is the input of the cycle, not one of its channels.

**Ascending flow (*Or Chozer*).** Returns travel back along canonical pairs: Guevura (4) returns its errors through Daat/Shin to Jesed (3) until the candidate is valid or the K budget ends; on `undo()` Hod (7) restores Tiferet (5) and re-projects Yesod (8). Maljut (9) closes the circle back to Keter (0) when `execute_with_observation()` feeds tool observations into the next intent, and compensation sinks undo the external effects of a plan. Whatever returns from below re-enters from the top: observations as data inside the next intent, graph invalidations as work orders for a declared ancestor. The topology documents this flow without constraining execution: the engine runs a fixed pipeline of optional stage hooks.

![The flow through the Tree: the descent from 0 to 9, the returns, the sealing of the supernal triad and the role of each stage](docs/diagrams/02-tree-flow-and-tzimtzum.svg)

**Engineering view.** Each node with its engine hook, the two phases of the write-ahead commit, the Daát bus, the repair loop, work graphs and the harness:

![Engineering view of the Tree: engine hooks per node, the two commit phases, the Daat context bus, the repair loop, work graphs and the harness](docs/diagrams/03-tree-engineering.svg)

The three diagrams are generated from the axioms by `docs/diagrams/build_diagrams.py`; `tests/test_diagrams.py` fails if a diagram and the code disagree.

---

## Work Graphs, Bounded Loops & Harness

Long-running work is expressed as a contract, a loop and a graph, each in its own layer:

- **Contract (Briah).** `RunContract` is the supernal triad as data: goal and budgets (Keter), declared artifacts (Jojma), tool and source boundaries (Bina). `contract_hash()` identifies it in every approval package and trace record. `CompositeGuevuraGuard.from_contract()` and `SwarmOrchestrator.from_contract()` derive the guard and the retry budget from it.
- **Loop (Yetzirah).** `DispatchOutcome` reports `loop_status`, the structured `defects`, the `defect_history` fingerprints and the `attempts` used.
- **Graph (Yetzirah).** `SephiroticGraphRuntime` runs a validated work graph in waves: a node runs when all its dependencies are valid, independent nodes run in parallel, and every node writes one versioned artifact with its lineage. A verifier can invalidate a declared ancestor: only that node and its transitive dependents are re-run, sibling branches keep their artifacts, and rewinds are bounded by `max_graph_rewinds`.
- **Approval (Yesod).** `ApprovalPackage` is Yesod's projection of a graph: the final artifact, its exact version lineage, non-blocking limitations and the checks passed. It is refused when any artifact depends on a superseded version. A graph with several sinks yields one `ApprovalPackage` per sink in `GraphRunResult.packages`; `package` is the single one and raises `GRAPH_MULTIPLE_SINKS` when there are several. `requires_human_approval` travels in the package and `IdempotentActionLog.execute_package()` enforces it: the effect runs only with an `Approval` that names the artifact's content hash, and the approval is recorded with the action in the WAL.
- **Trace.** Every graph decision emits a `DecisionTraceRecord` (contract hash, input artifacts, proposed and executed operation, verdict, defects, controller decision and responsible layer), serializable as JSONL.
- **Harness (`sfa_ai`).** `HarnessPolicyGate` executes tool calls under the contract, `HarnessRunState` keeps a run outside the transcript (phase, artifact references, unresolved defects, budgets) and `HarnessRunStateRota` checkpoints it through Hod. Tool observations return to Keter inside a single-line JSON envelope marked as untrusted data. Pass `gate.invoke` as the tool executor: a tool failure never converges a turn, and a non-recoverable one ends the observation loop. `ex08` runs it end to end.

```python
from sfa import GraphNode, NodeResult, RunContract, SephiroticGraphRuntime, StructuredDefect

contract = RunContract(
    task_id="brief",
    allowed_tools=frozenset({"read_corpus"}),
    allowed_sources=frozenset({"corpus"}),
    max_attempts=3,
    max_tool_calls=4,
    require_human_approval=True,
)


def discover(contract, inputs, feedback):
    # Work orders from a verifier arrive as structured defects.
    return NodeResult(payload=("src-1",) if feedback else ("src-1", "src-stale"))


def verify(contract, inputs, feedback):
    if "src-stale" in inputs["discover"].payload:
        stale = StructuredDefect("STALE_SOURCE", "discover:src-stale", "drop src-stale")
        return NodeResult(defects=(stale,), invalidate=("discover",))
    return NodeResult(payload="verified", checks=("fresh-sources",))


runtime = SephiroticGraphRuntime(
    contract,
    [
        GraphNode("discover", discover),
        GraphNode("challenge", lambda contract, inputs, feedback: NodeResult(payload=("counter-1",))),
        GraphNode("verify", verify, depends_on=("discover", "challenge"), may_invalidate=("discover",)),
    ],
)
result = runtime.run()
assert result.status == "accepted" and result.rewinds == 1
assert dict(result.executions) == {"discover": 2, "challenge": 1, "verify": 2}
package = result.package  # ApprovalPackage: artifact, lineage, limitations, checks passed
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

# 1. Planner in Jesed (3) using OpenAI Responses API with JSON Schema Structured Outputs (strict=False)
planner = build_gpt61_sol_planner(reasoning_effort="medium")

# 2. Strict allowlist guardrails in Guevura (4)
guard = CompositeGuevuraGuard(
    rules=(
        ToolAllowlistGuard(frozenset({"sql_query", "python_exec"})),
        SqlReadOnlyGuard(allowed_tables=frozenset({"users", "orders"}), max_tables=4),
        AstCodeSafetyGuard(),
    )
)

# 3. Orchestrator with write-ahead materialization, bounded Shin retries, and plan_id rollback
swarm = SwarmOrchestrator(planner=planner, guard=guard, max_reflection_steps=3)
approved = swarm.execute_goal("Summarize active orders without modifying data")

# 4. Isolated subprocess execution with OS resource limits (RLIMIT_CPU / RLIMIT_AS / FSIZE=0)
sandbox = SubprocessPythonSandbox(timeout_seconds=2.0, max_memory_mb=128)
result = sandbox.execute_code("import math\nprint(math.gcd(48, 18))")
```

For local or air-gapped environments, replace `build_gpt61_sol_planner()` with `build_local_ollama_planner(model="qwen2.5-coder:14b")`.

---

## Security & Institutional Threat Model

SFA enforces **defense-in-depth** across every execution boundary and defines explicit extension seams for enterprise infrastructure:

| Architectural Boundary | Standard Core Contract (Zero-Dependency Stdlib) | Enterprise Production Adapter |
| :--- | :--- | :--- |
| **Execution Sandbox (`Maljút` / Python)** | `SubprocessPythonSandbox` (`python -I -S`, `env={}`, restricted builtins + allowlist import hook in a single isolated module namespace, `RLIMIT_CPU`, `RLIMIT_FSIZE=0`, `RLIMIT_AS` or `RLIMIT_DATA`; `strict_rlimits=True` by default exits 125 when a limit cannot be applied; output bounded by `max_output_bytes` per stream). With `isolate_network=True` the child runs in its own user and network namespaces (`os.unshare`, Linux); if they cannot be created it exits with 125. Filesystem-read isolation comes from the deployment layer | Firecracker microVMs, gVisor (`runsc`), or Wasmtime |
| **Tool Boundary (Harness / `Guevurá` → `Maljút`)** | `HarnessPolicyGate` enforces the `RunContract` outside the prompt at execution time: allowed tools, allowed sources, argument shape (required and declared optional arguments) and the tool-call budget; failures are structured (`ToolFailure`). Tool observations travel as untrusted data in a single-line JSON envelope | Policy engine (OPA) and per-tool credentials scoped by the platform |
| **Database Boundary (`Maljút` / SQL)** | Required: dedicated `READ ONLY` DB role + `statement_timeout` (or `sqlite3.Connection.set_authorizer` on SQLite). Defense in depth: `SqlReadOnlyGuard` (`SELECT`/`WITH` allowlist, unquoted function & catalog allowlist/denylist, dot-compacted from-clause state machine with fully qualified table allowlist, join cap). The table-allowlist bypass vectors are verified against SQLite 3, PostgreSQL 16 and MySQL 8.0. The case rule is also verified against Firebird 3, which folds unquoted names to uppercase: there list each table as the engine stores it (`USERS`) and quote it in queries, because an unquoted `users` reaches `USERS`. Quoted identifiers are never read as keywords, cannot contain a dot and are tokens of their own (`users"_public"` is the table `users` with an alias); table names are compared verbatim against `allowed_tables`: a quoted name must match exactly, and an unquoted name is accepted only in lowercase, the spelling that names the same table whether the engine folds case (PostgreSQL), ignores it (SQLite) or preserves it (MySQL on Linux), and a CTE is recognized only when it is referenced with the exact spelling and quoting of its definition | AST SQL parser (`sqlglot`) per dialect |
| **Tamper-Evident Persistence (`WriteAheadLogSink`)** | $O(1)$ tail-seek `LSN\|CRC32\|SHA256_CHAIN\|JSON` + `HMAC-SHA256` + external anchoring of `head()` + Group Commit + chunked compaction; `IdempotentActionLog` for at-most-once external effects, with the `Approval` recorded when the package requires one | PostgreSQL / SQLite WAL mode / EventStoreDB for multi-node consensus |
| **Concurrency & Async (`Yetzirah`)** | Write-ahead commit (`before_commit` → `external_materialize` → publish; readers only observe materialized states), `dispatch_async()`, `rollback_plan(plan_id)` serialized with in-flight commits, retracting the plan from the state and from Hod history | Temporal / Ray actor runtime for distributed horizontal sharding |
| **Shared Memory IPC (`ZeroGCBuffer`)** | Contiguous `[levels][nodes_per_level]` `SharedMemory` with `create=True/False`, bounded slice cache, and `ipc_lock()` (`flock` / `msvcrt`). Consumer processes attach without registering the segment in their `resource_tracker`; the segment lifecycle (unlink) belongs to the creator. Creator and consumers must resolve the same temporary directory (`tempfile.gettempdir()`), where the lock file lives; a consumer that resolves another one fails with `FileNotFoundError`, or pass the same `lock_dir` to the creator and to every consumer | POSIX shared memory with lock-free C/Rust atomics for ultra-low-latency HFT |

**Reporting a vulnerability.** Report vulnerabilities through GitHub's private vulnerability reporting. The guards are defense in depth: the database role and the deployment sandbox are the enforcement boundaries.

---

## Benchmarks: Zero-GC vs. Python Heap

Running `python benchmarks/bench_zero_gc.py` across a **3-level topology (30 Sephirotic slots)** for **5,000 ticks**, reporting the **median of 5 runs** (Python 3.14, Linux):

| Metric | `ZeroGCBuffer` (`SharedMemory`) | Immutable dataclasses rebuilt per tick | Mutable `list` (single process) |
| :--- | :--- | :--- | :--- |
| **Throughput** | **220,901 ticks/s** | 39,184 ticks/s | 746,721 ticks/s |
| **Mean Latency (`avg`)** | **4.53 µs** | 25.52 µs | — |
| **Hot-Loop Heap Allocation (`tracemalloc`)** | **0 bytes net** | 4,352 bytes peak | — |

`ZeroGCBuffer` keeps numeric state in one contiguous `SharedMemory` segment shared across processes and updates it in place. Against immutable snapshots it runs 5.64× faster; within a single process a mutable `list` is faster and a heap `array('d')` performs the same, so the buffer's value is zero-copy sharing across processes. `ipc_lock()` adds 3.9 µs per critical section (one cached descriptor per buffer: `flock` excludes processes, a `threading.Lock` excludes threads sharing the buffer). The owner's `close()` removes the lock file.

---

## Repository Structure

```text
sephirotic_flow_architecture/
├── benchmarks/
│   ├── bench_zero_gc.py                  # Latency and memory benchmark: Zero-GC vs. Heap
│   └── eval_workflows.py                 # Deterministic workflow scenarios and their metrics
├── docs/
│   ├── audits/                           # Dated audit reports and reproducible probes (in Spanish)
│   ├── diagrams/                         # Tree of Life diagrams, generated from the axioms by build_diagrams.py
│   ├── plans/                            # Point-by-point implementation plans and their probes (in Spanish)
│   └── paper/
│       ├── SFA_English_Whitepaper_v1.4.0.docx  # Complete formal technical specification
│       ├── SFA_English_Whitepaper_v1.4.0.pdf   # The same specification, exported from Word
│       └── build_whitepaper.py           # Builds the whitepaper: two columns, figures rendered from the diagrams
├── examples/
│   ├── ex01_sudoku_kabbalistico/         # Rule engine, Shin reconciliation, and ROTA Undo/Redo
│   ├── ex02_ai_swarm_demo/               # Unsafe SQL/AST blocking and Shin convergence
│   ├── ex03_zero_gc_game_loop/           # Fixed-step 60 Hz loop with 0 bytes on heap, and cross-process sharing with `ipc_lock()`
│   ├── ex04_wal_resilient_ledger/        # Double-entry ledger with fsync Write-Ahead Log
│   ├── ex05_gpt61_sol_reconciliation/    # Multi-scenario suite (mock & --live GPT-6.1 Sol)
│   ├── ex06_hybrid_ledger_ai_pipeline/   # Hybrid AI Agent + double-entry accounting + WAL
│   ├── ex07_research_graph_pipeline/     # Sealed contract + work graph + selective invalidation + idempotent publication
│   └── ex08_harness_tool_gate/           # Tool gate under a RunContract, run state checkpointed in a WAL
├── src/
│   ├── sfa/                              # Core architecture organized across the 4 Worlds
│   │   ├── atziluth/                     # Layer 1: Axioms, 0..9 nodes, 11 canonical pairs, structural check
│   │   ├── briah/                        # Layer 2: ROTA protocols, Shin, RunContract, graph and approval contracts, law verifiers
│   │   ├── yetzirah/                     # Layer 3: Write-ahead SephiroticEngine, Daát Bus, ZeroGCBuffer, work-graph runtime
│   │   └── assiah/                       # Layer 4: MaljutSink, HMAC-chained WriteAheadLogSink, IdempotentActionLog
│   └── sfa_ai/                           # Agentic extension (adapters, guardrails, harness, sandbox, reconciler)
├── tests/                                # Full test & red-team audit suite
├── CITATION.cff                          # Academic citation metadata
├── claude.md                             # Architectural guide & invariants for LLM assistants
├── LICENSE                               # MIT License
├── pyproject.toml                        # Package configuration and mypy --strict setup
└── README.md
```

---

## Executable Examples and Local Verification

The `fcntl` code paths are verified on Linux with Python 3.12 and 3.14. `SubprocessPythonSandbox` requires POSIX and refuses to be built elsewhere. The WAL and `ZeroGCBuffer` are verified on Linux (Python 3.12 and 3.14) and on Windows 11 (Python 3.12, 3.13 and 3.14); the WAL writes in binary mode and the suite emulates Windows newline translation (`tests/test_audit_2026_11_25.py::test_p05_wal_survives_windows_newline_translation`).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 1. Strict static type checking, lint and full test suite
mypy src tests examples benchmarks && ruff check . && pytest -v

# 2. Deterministic execution of the reference examples
python examples/ex01_sudoku_kabbalistico/main.py
python examples/ex02_ai_swarm_demo/main.py
python examples/ex03_zero_gc_game_loop/main.py
python examples/ex04_wal_resilient_ledger/main.py
python examples/ex05_gpt61_sol_reconciliation/main.py
python examples/ex06_hybrid_ledger_ai_pipeline/main.py
python examples/ex07_research_graph_pipeline/main.py
python examples/ex08_harness_tool_gate/main.py

# 3. Zero-GC memory and throughput benchmark
python benchmarks/bench_zero_gc.py

# 4. Deterministic workflow scenarios (contract + loop + graph) and their metrics
python -m benchmarks.eval_workflows
```

`eval_workflows` runs as a module because it imports the `examples` package, which lives in the repository and not in the installed distribution. `tests/test_readme_commands.py` executes these commands and the Python examples above as written; the agentic example reaches the model through a fake transport.

---

## Academic Citation

```bibtex
@techreport{SFA2026,
  author      = {Alcober, E.},
  title       = {Sephirotic Flow Architecture (SFA): Zero-Dependency Deterministic State & Symbolic AI Guardrail Pattern},
  institution = {Independent Systems Architecture Research},
  year        = {2026},
  version     = {1.4.0},
  url         = {https://github.com/ealcober/sephirotic_flow_architecture}
}
```
