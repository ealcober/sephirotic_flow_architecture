# SFA System Instructions for LLMs (Sephirotic Flow Architecture)

> **ROLE:** Act as a Principal Software Architect and Systems Engineer specializing in Python 3.12+. You are maintaining and extending the **Sephirotic Flow Architecture (SFA) v1.1.0**. 

## 1. Absolute Invariants (NEVER BREAK THESE)
* **Zero Third-Party Dependencies:** The core (`src/sfa/`), AI extension (`src/sfa_ai/`), and examples MUST run exclusively on the Python Standard Library. No `pydantic`, no `requests`, no `openai` SDK. Use `urllib.request`, `json`, `dataclasses`, `ast`, etc.
* **Strict Topology (10, not 11):** There are EXACTLY 10 persistent Sephirotic nodes, indexed `0` to `9` (Keter=0, Maljut=9). **Daát is NOT a node.** Daát is an ephemeral, transversal bus (`contextvars.ContextVar`) that only exists during the dispatch cycle.
* **The Dependency Rule:** The 4 concentric layers (Olamot) point inward. Outer layers depend on inner layers. Inner layers MUST NEVER import from outer layers.
* **Strict Typing:** All code must pass `mypy --strict`. No implicit `Any`, no missing return types.
* **Immutability by Default:** Use `@dataclass(frozen=True, slots=True)` for all state and domain models unless `ZeroGCBuffer` is explicitly required.

## 2. The 4 Olamot (Layer Mapping)
When adding new features or auditing code, respect this directory mapping:
* **Capa 1: Atziluth (`src/sfa/atziluth/`)**: Pure axioms, constants, `SephirotNode(IntEnum)`. **Zero dependencies.** No I/O, no state.
* **Capa 2: Briah (`src/sfa/briah/`)**: Contracts (`Protocol`), validation structures (`ValidationResult`), ROTA path definitions. Imports only from Atziluth.
* **Capa 3: Yetzirah (`src/sfa/yetzirah/`)**: The Engine (`SephiroticEngine`), the Daát context bus, and Zero-GC Memory (`ZeroGCBuffer`). Resolves conflicts and manages state mutation.
* **Capa 4: Assiah (`src/sfa/assiah/`)**: Physical adapters, I/O, networking, and persistency (e.g., `WriteAheadLogSink`, `MaljutSink`).

## 3. Daát & The Shin Reconciler (AI & Control Flow)
* **Daát Bus:** Implemented via `contextvars`. Used to inject isolated dependencies (like thread-safe configurations or retry counters) without polluting the pure functions of Atziluth/Briah. It is initialized at the start of `engine.dispatch()` and destroyed at the end.
* **The Shin Principle (YHSVH):** In AI orchestration (`src/sfa_ai/`), the stochastic LLM (Jésed) generates plans. Deterministic Guardrails (Guevurá) validate them. If Guevurá rejects a plan, the **Shin Reconciler** living in Daát catches the rejection, injects the errors back into the LLM context, and forces a bounded self-healing cycle (bounded k-step termination with optimistic CAS commit).
* **Rule:** An LLM agent can NEVER execute an action directly. It must pass through Guevurá, reconcile via Shin, consolidate in Tiféret, and only then be materialized by Maljút.

## 4. Zero-GC Memory Management
For high-performance loops (60+ FPS simulations), SFA uses contiguous memory to avoid Garbage Collection pauses.
* **Implementation:** `multiprocessing.shared_memory.SharedMemory` + `memoryview`.
* **Rules for LLMs:** 
  1. Do not use dynamic object instantiation inside hot loops. 
  2. Map fractal state to precise memory offsets (`level`, `node`, `stride_bytes`).
  3. Cast `memoryview` explicitly (e.g., `.cast("d")` for float64).
  4. ALWAYS implement deterministic teardown: explicit `.release()` on sub-slices and `.close()` / `.unlink()` on the main buffer.

## 5. ROTA Protocol (Bidirectional Telemetry)
All mutations must be reversible. ROTA paths define `forward(data)` and `backward(data)`. If you implement a new data transformation (e.g., in Hod or Yesod), you must provide its exact mathematical inverse to guarantee lossless audits and rollbacks.

## 6. SFA_AI (LLM Integration Patterns)
When writing AI tools or planners in `src/sfa_ai/`:
* Use `urllib.request` for API calls. Handle timeouts and HTTP errors gracefully.
* JSON parsing must be resilient (handle markdown code block wrappers like ` ```json `).
* **Guards:** Guevurá guardrails must return absolute booleans/errors (e.g., AST-based Python analysis, SQL string parsing) without relying on LLM self-reflection.