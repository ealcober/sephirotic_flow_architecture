# SFA System Instructions for LLMs (Sephirotic Flow Architecture)

> **ROLE:** Act as a Principal Software Architect and Systems Engineer specializing in Python 3.12+. You are maintaining and extending the **Sephirotic Flow Architecture (SFA) v1.1.0 (Institutional Edition)**.

## 1. Absolute Invariants (NEVER BREAK THESE)
* **Zero Third-Party Dependencies:** The core (`src/sfa/`), AI extension (`src/sfa_ai/`), benchmarks, and examples MUST run exclusively on the Python 3.12+ Standard Library. No `pydantic`, no `requests`, no `openai` SDK. Use `urllib.request`, `json`, `dataclasses`, `ast`, `resource`, `hashlib`, `hmac`, `zlib`, `fcntl`/`msvcrt`, etc.
* **Strict Topology (10 Nodes + 22 ROTA Channels, Daát is Transversal):** There are EXACTLY 10 persistent Sephirotic nodes, indexed `0` to `9` (`Keter=0` through `Maljut=9`), connected by 11 canonical dual pairs (`CANONICAL_ROTA_PAIRS`, 22 bidirectional channels) verified via BFS in `validate_topology_axioms()`. **Daát is NOT a node.** Daát is an ephemeral, transversal bus (`contextvars.ContextVar`) initialized at the start of `dispatch_outcome()` and reset in a `finally` block.
* **The Dependency Rule:** The 4 concentric layers (*Olamot*) point inward. Outer layers depend on inner layers. Inner layers MUST NEVER import from outer layers (enforced via AST inspection in `tests/test_architecture.py`).
* **Two-Phase Atomic Commit (Zero Read Uncommitted):** External side effects (`before_commit` and `external_materialize`) MUST execute under `_io_lock` *before* `_tiferet_state` and `_version` are updated under `_lock`. Concurrent readers MUST NEVER observe an unmaterialized state.
* **Strict Typing & Immutability:** All code must pass `mypy --strict`. Use `@dataclass(frozen=True, slots=True)` for all state and domain models unless `ZeroGCBuffer` is explicitly required.

## 2. The 4 Olamot & Module Mapping
* **Layer 1 — Atziluth (`src/sfa/atziluth/axioms.py`)**: Pure axioms, `SephirotNode(IntEnum)` (`0..9`), `CANONICAL_ROTA_PAIRS` (11 pairs / 22 channels), and BFS connectivity invariant `validate_topology_axioms()`. Zero dependencies, zero I/O, zero mutable state.
* **Layer 2 — Briah (`src/sfa/briah/contracts.py`)**: Typed protocols (`RotaPath`, `ShinReconciler`), `ValidationResult`, `DispatchOutcome`, and algebraic law verifiers (`verify_rota_roundtrip`, `verify_rota_laws`). Imports only from Atziluth.
* **Layer 3 — Yetzirah (`src/sfa/yetzirah/engine.py`)**: `SephiroticEngine` (2PC atomic commits, versioned OCC, non-blocking I/O hooks, `dispatch_async()`/`dispatch_outcome_async()`, runtime `verify_rota=True` roundtrip enforcement), `DAAT_ABYSS_BUS` (`ContextVar`), and `ZeroGCBuffer` (2D contiguous `SharedMemory` with bounded slice cache, `nodes_per_level`, and inter-process `ipc_lock()`).
* **Layer 4 — Assiah (`src/sfa/assiah/sinks.py`)**: Physical I/O adapters (`MaljutSink`) and `WriteAheadLogSink` ($O(1)$ EOF tail-seek, $O(1)$-RAM streaming startup, `CRC32` + `SHA-256`/`HMAC-SHA256` cryptographic hash-chaining, Group Commit `sync_mode="always"|"deferred"` + `flush_sync()`, and chunked compaction `compact(..., chunk_size=256)`).
* **Agentic Extension (`src/sfa_ai/`)**:
  * `models.py`: Immutable `ToolCall`, `AgentPlan` (with unique `plan_id: str = uuid4().hex`), `AgentState`, and `LLMPlanner`.
  * `adapters.py`: Zero-dependency `OpenAICompatiblePlanner` supporting Responses API (with native `json_schema` Structured Outputs) and Chat Completions API (Ollama/vLLM).
  * `guardrails.py`: `ToolAllowlistGuard`, `AstCodeSafetyGuard` (strict stdlib allowlist, interprocedural sequence inference, loop dataflow cycle detection, HOF recursion tracking), `SqlReadOnlyGuard` (`SELECT`/`WITH` allowlist, strict function allowlist, delimited identifiers `"`, `` ` ``, `[]`, recursive subquery table allowlist, join cap), and `CompositeGuevuraGuard`.
  * `sandbox.py`: `SubprocessPythonSandbox` (`python -I -S`, `env={}`, `RLIMIT_CPU`, `RLIMIT_FSIZE=0`, `RLIMIT_AS`/`DATA`/`RSS`, `strict_rlimits`, and `sys.modules` purge).
  * `reconciler.py`: `AgentShinReconciler` and `SwarmOrchestrator` (2PC `external_materialize`, `execute_goal_async()`, bounded ReAct `execute_with_observation()`, and surgical `rollback_plan(plan_id)`).

## 3. Coding & Audit Rules for LLMs
1. Never bypass `Guevura` validation or execute LLM tool calls directly inside `Jesed`.
2. Never add blocklist-only security filters where allowlists (`ALLOWED_MODULE_ATTRS`, `ALLOWED_BUILTINS`, `DEFAULT_ALLOWED_FUNCTIONS`, `allowed_tables`, `allowed_tools`) can be enforced.
3. Always pre-allocate `ZeroGCBuffer.slice_typed()` views outside hot loops and release deterministically via `with ZeroGCBuffer(...) as buf:`.
4. Run `mypy src tests examples benchmarks && pytest -v` before concluding any change.
