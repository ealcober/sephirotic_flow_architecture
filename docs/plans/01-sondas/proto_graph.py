"""Prototipo del contrato de corrida y del grafo de trabajo (P1, P13 a P16 y P18), con sus escenarios.

Uso: PYTHONPATH=src:.:docs/plans/01-sondas python docs/plans/01-sondas/proto_graph.py
Las clases y funciones de este fichero son el parche propuesto para axioms.py, contracts.py y graph.py.
"""
from __future__ import annotations

import hashlib
import json
import sys
import threading
from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, dataclass
from enum import StrEnum
from graphlib import CycleError, TopologicalSorter
from typing import Generic, TypeVar

from proto_plan01 import LoopStatus, StructuredDefect

T = TypeVar("T")


# ------------------------------------------------------------------ Atziluth: axioms.py
class NodeStatus(StrEnum):
    PENDING = "pending"
    VALID = "valid"
    NEEDS_REVALIDATION = "needs_revalidation"
    BLOCKED = "blocked"
    FAILED = "failed"


class ControllerDecision(StrEnum):
    CONTINUE_REPAIR = "continue_repair"
    ACCEPT = "accept"
    BLOCK = "block"
    STALL_ABORT = "stall_abort"
    EXHAUST = "exhaust"
    REJECT = "reject"
    INVALIDATE_UPSTREAM = "invalidate_upstream"


class FailureLayer(StrEnum):
    HARNESS_SCOPE = "harness_scope"
    HARNESS_PERMISSION = "harness_permission"
    LOOP_VALIDATION = "loop_validation"
    LOOP_STALL = "loop_stall"
    GRAPH_DEPENDENCY = "graph_dependency"
    GRAPH_STALE_VERSION = "graph_stale_version"


def _ancestors(forward: Mapping[str, Collection[str]], node: str) -> frozenset[str]:
    seen: set[str] = set()
    stack = list(forward[node])
    while stack:
        cur = stack.pop()
        if cur not in seen:
            seen.add(cur)
            stack.extend(forward[cur])
    return frozenset(seen)


def validate_flow_graph(
    forward: Mapping[str, Collection[str]],
    returns: Mapping[str, Collection[str]] | None = None,
) -> tuple[str, ...]:
    """Errores de un grafo de trabajo; tupla vacia si es valido."""
    errors = [f"UNKNOWN_DEPENDENCY: {n} -> {d}" for n in sorted(forward) for d in sorted(forward[n]) if d not in forward]
    if errors:
        return tuple(errors)
    try:
        tuple(TopologicalSorter(forward).static_order())
    except CycleError as exc:
        return (f"CYCLE: {' -> '.join(str(x) for x in exc.args[1])}",)
    for src in sorted(returns or {}):
        for dst in sorted((returns or {})[src]):
            if src not in forward or dst not in _ancestors(forward, src):
                errors.append(f"RETURN_NOT_ANCESTOR: {src} -> {dst}")
    return tuple(errors)


# ------------------------------------------------------------------ Briah: contracts.py
@dataclass(frozen=True, slots=True)
class RunContract:
    """Triada superior como una sola unidad: Keter (objetivo y presupuestos), Jojma (artefactos
    declarados) y Bina (fronteras de herramientas y fuentes). Se sella una vez."""
    task_id: str
    allowed_tools: frozenset[str]
    allowed_sources: frozenset[str]
    max_attempts: int
    max_tool_calls: int
    require_human_approval: bool = False
    goal: str = ""
    artifacts: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not self.task_id:
            raise ValueError("task_id no puede estar vacio.")
        if self.max_attempts < 1:
            raise ValueError("max_attempts debe ser mayor que cero.")
        if self.max_tool_calls < 0:
            raise ValueError("max_tool_calls no puede ser negativo.")

    def contract_hash(self) -> str:
        canonical = {
            "task_id": self.task_id, "goal": self.goal,
            "allowed_tools": sorted(self.allowed_tools), "allowed_sources": sorted(self.allowed_sources),
            "artifacts": sorted(self.artifacts), "max_attempts": self.max_attempts,
            "max_tool_calls": self.max_tool_calls, "require_human_approval": self.require_human_approval,
        }
        return hashlib.sha256(json.dumps(canonical, sort_keys=True).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ArtifactEnvelope(Generic[T]):
    artifact_id: str
    version: int
    payload: T
    content_hash: str
    depends_on: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True, slots=True)
class ApprovalPackage(Generic[T]):
    contract_hash: str
    artifact: ArtifactEnvelope[T]
    lineage: tuple[tuple[str, int, str], ...]
    limitations: tuple[StructuredDefect, ...]
    checks_passed: tuple[str, ...]
    requires_human_approval: bool


_HARNESS_PERMISSION = frozenset({"TOOL_NOT_ALLOWED", "SOURCE_NOT_ALLOWED"})
_HARNESS_SCOPE = frozenset({"TOOL_NOT_REGISTERED", "INVALID_ARGUMENTS", "TOOL_BUDGET_EXHAUSTED", "TOOL_ERROR"})


def classify_failure_layer(decision: ControllerDecision, defects: Sequence[StructuredDefect]) -> FailureLayer | None:
    if decision is ControllerDecision.ACCEPT:
        return None
    codes = {d.code for d in defects}
    if codes & _HARNESS_PERMISSION:
        return FailureLayer.HARNESS_PERMISSION
    if codes & _HARNESS_SCOPE:
        return FailureLayer.HARNESS_SCOPE
    if any(c.startswith("GRAPH_STALE") for c in codes):
        return FailureLayer.GRAPH_STALE_VERSION
    if decision is ControllerDecision.INVALIDATE_UPSTREAM:
        return FailureLayer.GRAPH_DEPENDENCY
    if decision is ControllerDecision.STALL_ABORT:
        return FailureLayer.LOOP_STALL
    return FailureLayer.LOOP_VALIDATION


@dataclass(frozen=True, slots=True)
class DecisionTraceRecord:
    contract_hash: str
    node_id: str
    input_artifacts: tuple[tuple[str, int], ...]
    proposed_action: str
    executed_operation: str
    verdict: bool
    defects: tuple[StructuredDefect, ...]
    decision: ControllerDecision
    failure_layer: FailureLayer | None

    def to_json(self) -> str:
        return json.dumps({
            "contract_hash": self.contract_hash, "node_id": self.node_id,
            "input_artifacts": [list(a) for a in self.input_artifacts],
            "proposed_action": self.proposed_action, "executed_operation": self.executed_operation,
            "verdict": self.verdict,
            "defects": [[d.code, d.locator, d.remediation, d.is_blocking] for d in self.defects],
            "decision": str(self.decision),
            "failure_layer": None if self.failure_layer is None else str(self.failure_layer),
        }, sort_keys=True, ensure_ascii=False)


# ------------------------------------------------------------------ Yetzirah: graph.py
@dataclass(frozen=True, slots=True)
class NodeResult:
    payload: object = None
    defects: tuple[StructuredDefect, ...] = ()
    invalidate: tuple[str, ...] = ()
    checks: tuple[str, ...] = ()


NodeRun = Callable[[RunContract, Mapping[str, ArtifactEnvelope[object]], tuple[StructuredDefect, ...]], NodeResult]


@dataclass(frozen=True, slots=True)
class GraphNode:
    node_id: str
    run: NodeRun
    depends_on: tuple[str, ...] = ()
    produces: type = object
    may_invalidate: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class GraphRunResult:
    status: LoopStatus
    node_status: tuple[tuple[str, NodeStatus], ...]
    artifacts: tuple[ArtifactEnvelope[object], ...]
    executions: tuple[tuple[str, int], ...]
    rewinds: int
    defects: tuple[StructuredDefect, ...]
    package: ApprovalPackage[object] | None


class SephiroticGraphRuntime:
    """Ejecuta un grafo de trabajo validado por oleadas, con invalidacion incremental acotada."""

    def __init__(
        self,
        contract: RunContract,
        nodes: Sequence[GraphNode],
        max_graph_rewinds: int = 2,
        max_workers: int = 4,
        trace_sink: Callable[[DecisionTraceRecord], None] | None = None,
    ) -> None:
        if max_graph_rewinds < 0 or max_workers < 1:
            raise ValueError("max_graph_rewinds >= 0 y max_workers >= 1.")
        self._nodes = {n.node_id: n for n in nodes}
        if len(self._nodes) != len(nodes):
            raise ValueError("node_id duplicado.")
        forward = {n.node_id: n.depends_on for n in nodes}
        errors = list(validate_flow_graph(forward, {n.node_id: n.may_invalidate for n in nodes}))
        if contract.artifacts:
            errors += [f"UNDECLARED_ARTIFACT: {n}" for n in sorted(self._nodes) if n not in contract.artifacts]
        if errors:
            raise ValueError("; ".join(errors))
        # La triada entra una vez: el contrato y su hash quedan sellados para todo el descenso.
        self._contract = contract
        self._contract_hash = contract.contract_hash()
        self._order = tuple(TopologicalSorter(forward).static_order())
        self._dependents = {n: frozenset(m for m in forward if n in _ancestors(forward, m)) for n in forward}
        self._ancestors = {n: _ancestors(forward, n) for n in forward}
        self._max_rewinds = max_graph_rewinds
        self._max_workers = max_workers
        self._trace = trace_sink
        self._status = {n: NodeStatus.PENDING for n in forward}
        self._artifacts: dict[str, ArtifactEnvelope[object]] = {}
        self._feedback: dict[str, tuple[StructuredDefect, ...]] = {}
        self._limitations: dict[str, tuple[StructuredDefect, ...]] = {}
        self._checks: dict[str, tuple[str, ...]] = {}
        self._executions = {n: 0 for n in forward}
        self._rewinds = 0
        self._failures: list[StructuredDefect] = []

    def _call(self, node_id: str) -> tuple[tuple[tuple[str, int], ...], NodeResult]:
        node = self._nodes[node_id]
        inputs = {d: self._artifacts[d] for d in node.depends_on}
        used = tuple((d, inputs[d].version) for d in node.depends_on)
        try:
            return used, node.run(self._contract, inputs, self._feedback.get(node_id, ()))
        except Exception as exc:  # un nodo que lanza es un fallo del nodo, no del grafo
            return used, NodeResult(defects=(StructuredDefect("NODE_ERROR", node_id, repr(exc)),))

    def invalidate(self, node_id: str) -> frozenset[str]:
        """Marca el nodo y sus dependientes transitivos; las ramas hermanas conservan su artefacto."""
        affected = frozenset({node_id}) | self._dependents[node_id]
        for n in affected:
            if self._status[n] is not NodeStatus.PENDING:
                self._status[n] = NodeStatus.NEEDS_REVALIDATION
        return affected

    def _emit(self, node_id: str, used: tuple[tuple[str, int], ...], operation: str,
              result: NodeResult, decision: ControllerDecision) -> None:
        if self._trace is not None:
            self._trace(DecisionTraceRecord(
                self._contract_hash, node_id, used, f"run:{node_id}", operation,
                decision is ControllerDecision.ACCEPT, result.defects, decision,
                classify_failure_layer(decision, result.defects),
            ))

    def _apply(self, node_id: str, used: tuple[tuple[str, int], ...], result: NodeResult) -> bool:
        """Aplica un resultado. Devuelve False si el grafo debe detenerse."""
        node = self._nodes[node_id]
        if any(self._status[d] is not NodeStatus.VALID or self._artifacts[d].version != v for d, v in used):
            return True  # una invalidacion de esta misma oleada dejo obsoletas sus entradas: se reejecuta
        self._executions[node_id] += 1
        if any(d.is_blocking for d in result.defects):
            self._status[node_id] = NodeStatus.BLOCKED
            self._failures += result.defects
            self._emit(node_id, used, "none", result, ControllerDecision.BLOCK)
            return False
        if result.invalidate:
            undeclared = [t for t in result.invalidate if t not in node.may_invalidate]
            if undeclared:
                self._status[node_id] = NodeStatus.FAILED
                self._failures.append(StructuredDefect("UNDECLARED_RETURN_EDGE", node_id, f"declara may_invalidate={undeclared}"))
                self._emit(node_id, used, "none", result, ControllerDecision.REJECT)
                return False
            self._rewinds += 1
            if self._rewinds > self._max_rewinds:
                self._status[node_id] = NodeStatus.FAILED
                self._failures += result.defects
                self._emit(node_id, used, "none", result, ControllerDecision.EXHAUST)
                return False
            for target in result.invalidate:
                self.invalidate(target)
                self._feedback[target] = result.defects
            self._emit(node_id, used, "none", result, ControllerDecision.INVALIDATE_UPSTREAM)
            return True
        if result.payload is None or not isinstance(result.payload, node.produces):
            defects = result.defects or (StructuredDefect("PAYLOAD_TYPE", node_id, f"se esperaba {node.produces.__name__}"),)
            self._status[node_id] = NodeStatus.FAILED
            self._failures += defects
            self._emit(node_id, used, "none", NodeResult(defects=defects), ControllerDecision.REJECT)
            return False
        version = self._artifacts[node_id].version + 1 if node_id in self._artifacts else 1
        # ponytail: repr() como forma canonica; vale para dataclasses, tuplas y str. Si los
        # payloads llevan dict o set, pasar a json.dumps(sort_keys=True).
        digest = hashlib.sha256(repr(result.payload).encode("utf-8")).hexdigest()
        self._artifacts[node_id] = ArtifactEnvelope(node_id, version, result.payload, digest, used)
        self._status[node_id] = NodeStatus.VALID
        self._limitations[node_id] = result.defects
        self._checks[node_id] = result.checks
        self._feedback.pop(node_id, None)
        self._emit(node_id, used, f"{node_id}:v{version}", result, ControllerDecision.ACCEPT)
        return True

    def run(self) -> GraphRunResult:
        go = True
        while go:
            ready = [
                n for n in self._order
                if self._status[n] in (NodeStatus.PENDING, NodeStatus.NEEDS_REVALIDATION)
                and all(self._status[d] is NodeStatus.VALID for d in self._nodes[n].depends_on)
            ]
            if not ready:
                break
            # Cada nodo escribe solo su propio artefacto: las salidas de una oleada son disjuntas.
            with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
                results = list(pool.map(self._call, ready))
            for node_id, (used, result) in zip(ready, results):
                if not self._apply(node_id, used, result):
                    go = False
                    break
        statuses = set(self._status.values())
        if statuses == {NodeStatus.VALID}:
            status = LoopStatus.ACCEPTED
        elif NodeStatus.BLOCKED in statuses:
            status = LoopStatus.BLOCKED
        elif self._rewinds > self._max_rewinds:
            status = LoopStatus.EXHAUSTED
        else:
            status = LoopStatus.REJECTED
        package = self.approval_package(self._order[-1]) if status is LoopStatus.ACCEPTED else None
        return GraphRunResult(
            status, tuple((n, self._status[n]) for n in self._order),
            tuple(self._artifacts[n] for n in self._order if n in self._artifacts),
            tuple((n, self._executions[n]) for n in self._order), self._rewinds,
            tuple(self._failures), package,
        )

    def approval_package(self, node_id: str) -> ApprovalPackage[object]:
        """Proyeccion de Yesod: solo existe si todo el linaje es valido y vigente."""
        lineage_ids = [n for n in self._order if n in self._ancestors[node_id]]
        for n in (*lineage_ids, node_id):
            # La invalidacion es transitiva: un artefacto VALID nunca depende de una version
            # superada, asi que basta comprobar el estado de cada miembro del linaje.
            if self._status[n] is not NodeStatus.VALID:
                raise ValueError(f"GRAPH_STALE_VERSION: {n} esta en {self._status[n]}")
        members = (*lineage_ids, node_id)
        return ApprovalPackage(
            self._contract_hash, self._artifacts[node_id],
            tuple((n, self._artifacts[n].version, self._artifacts[n].content_hash) for n in lineage_ids),
            tuple(d for n in members for d in self._limitations.get(n, ())),
            tuple(c for n in members for c in self._checks.get(n, ())),
            self._contract.require_human_approval,
        )


# ------------------------------------------------------------------ escenarios
FAILED: list[str] = []


def rep(name: str, pred: object, obs: object) -> None:
    ok = pred == obs
    if not ok:
        FAILED.append(name)
    print(f"[{name}] {'OK  ' if ok else 'FALLA'} PRED={pred!r} OBS={obs!r}")


def contract(**kw: object) -> RunContract:
    base: dict[str, object] = dict(task_id="t1", allowed_tools=frozenset({"search", "read"}),
                                   allowed_sources=frozenset({"corpus"}), max_attempts=3, max_tool_calls=5)
    base.update(kw)
    return RunContract(**base)  # type: ignore[arg-type]


def leaf(value: str) -> NodeRun:
    return lambda c, inputs, fb: NodeResult(payload=value)


if __name__ == "__main__":
    # P1: la triada es una unidad sellada
    c1 = contract()
    c2 = RunContract("t1", frozenset({"read", "search"}), frozenset({"corpus"}), 3, 5)
    try:
        c1.max_attempts = 9  # type: ignore[misc]
        frozen = "muta"
    except FrozenInstanceError:
        frozen = "FrozenInstanceError"
    rep("P1-sellado", ("FrozenInstanceError", True, False), (frozen, c1.contract_hash() == c2.contract_hash(), c1.contract_hash() == contract(max_attempts=4).contract_hash()))
    try:
        contract(max_attempts=0)
        bad = "acepta"
    except ValueError:
        bad = "ValueError"
    rep("P1-presupuestos", "ValueError", bad)

    # P13
    rep("P13-ciclo", True, validate_flow_graph({"a": ("b",), "b": ("a",)})[0].startswith("CYCLE"))
    rep("P13-desconocida", ("UNKNOWN_DEPENDENCY: a -> x",), validate_flow_graph({"a": ("x",)}))
    rep("P13-retorno-no-ancestro", ("RETURN_NOT_ANCESTOR: a -> b",), validate_flow_graph({"a": (), "b": ("a",)}, {"a": ("b",)}))
    rep("P13-valido", (), validate_flow_graph({"a": (), "b": ("a",), "c": ("a", "b")}, {"c": ("a",)}))

    # P14: dos ramas en la misma oleada (si no corren a la vez, la barrera vence y el nodo falla)
    barrier = threading.Barrier(2, timeout=5)
    seen_hashes: list[str] = []

    def branch(value: str) -> NodeRun:
        def run(c: RunContract, inputs: Mapping[str, ArtifactEnvelope[object]], fb: tuple[StructuredDefect, ...]) -> NodeResult:
            barrier.wait()
            seen_hashes.append(c.contract_hash())
            return NodeResult(payload=value)
        return run

    def join(c: RunContract, inputs: Mapping[str, ArtifactEnvelope[object]], fb: tuple[StructuredDefect, ...]) -> NodeResult:
        return NodeResult(payload=f"{inputs['left'].payload}+{inputs['right'].payload}", checks=("joined",))

    rt = SephiroticGraphRuntime(c1, [GraphNode("left", branch("L")), GraphNode("right", branch("R")),
                                     GraphNode("join", join, depends_on=("left", "right"), produces=str)])
    res = rt.run()
    rep("P14-misma-oleada", ("accepted", "L+R", (("left", 1), ("right", 1))),
        (str(res.status), res.artifacts[-1].payload, res.artifacts[-1].depends_on))
    rep("P14-contrato-sellado-unico", {c1.contract_hash()}, set(seen_hashes))
    res = SephiroticGraphRuntime(c1, [
        GraphNode("a", lambda c, i, f: NodeResult(defects=(StructuredDefect("NO_EVIDENCE", "a", "falta corpus", True),))),
        GraphNode("b", leaf("B"), depends_on=("a",))]).run()
    rep("P14-bloqueante", ("blocked", (("a", 1), ("b", 0))), (str(res.status), res.executions))
    res = SephiroticGraphRuntime(c1, [GraphNode("a", leaf("texto"), produces=int)]).run()
    rep("P14-tipo-de-payload", ("rejected", "PAYLOAD_TYPE"), (str(res.status), res.defects[0].code))
    try:
        SephiroticGraphRuntime(contract(artifacts=frozenset({"a"})), [GraphNode("a", leaf("A")), GraphNode("zz", leaf("Z"))])
        undeclared = "construye"
    except ValueError as exc:
        undeclared = str(exc)
    rep("P1-artefacto-no-declarado", "UNDECLARED_ARTIFACT: zz", undeclared)

    # P15 + P16 + P18: invalidacion selectiva, paquete y traza
    trace: list[DecisionTraceRecord] = []
    feedback_seen: list[tuple[StructuredDefect, ...]] = []

    def discover(c: RunContract, inputs: Mapping[str, ArtifactEnvelope[object]], fb: tuple[StructuredDefect, ...]) -> NodeResult:
        feedback_seen.append(fb)
        return NodeResult(payload=("src-1",) if fb else ("src-1", "src-stale"))

    def synthesize(c: RunContract, inputs: Mapping[str, ArtifactEnvelope[object]], fb: tuple[StructuredDefect, ...]) -> NodeResult:
        return NodeResult(payload=(inputs["discover"].payload, inputs["challenge"].payload),
                          defects=(StructuredDefect("LOW_COVERAGE", "brief", "una sola fuente a favor"),))

    def verify(c: RunContract, inputs: Mapping[str, ArtifactEnvelope[object]], fb: tuple[StructuredDefect, ...]) -> NodeResult:
        sources = inputs["synthesize"].payload[0]  # type: ignore[index]
        if "src-stale" in sources:
            return NodeResult(defects=(StructuredDefect("STALE_SOURCE", "discover:src-stale", "excluir src-stale"),), invalidate=("discover",))
        return NodeResult(payload="verified", checks=("fresh-sources",))

    def pipeline(verify_fn: NodeRun, rewinds: int = 2) -> SephiroticGraphRuntime:
        return SephiroticGraphRuntime(contract(require_human_approval=True), [
            GraphNode("discover", discover, produces=tuple),
            GraphNode("challenge", leaf("counter-1"), produces=str),
            GraphNode("synthesize", synthesize, depends_on=("discover", "challenge"), produces=tuple),
            GraphNode("verify", verify_fn, depends_on=("synthesize",), produces=str, may_invalidate=("discover",)),
        ], max_graph_rewinds=rewinds, trace_sink=trace.append)

    rt = pipeline(verify)
    res = rt.run()
    versions = {a.artifact_id: a.version for a in res.artifacts}
    rep("P15-invalidacion-selectiva", ("accepted", {"discover": 2, "challenge": 1, "synthesize": 2, "verify": 1}, {"discover": 2, "challenge": 1, "synthesize": 2, "verify": 2}, 1),
        (str(res.status), versions, dict(res.executions), res.rewinds))
    rep("P15-feedback", ("STALE_SOURCE", "discover:src-stale"), feedback_seen[1][0].fingerprint)
    pkg = res.package
    assert pkg is not None
    rep("P16-linaje-exacto", ([("discover", 2), ("challenge", 1), ("synthesize", 2)], ("fresh-sources",), ["LOW_COVERAGE"], True),
        ([(n, v) for n, v, _ in pkg.lineage], pkg.checks_passed, [d.code for d in pkg.limitations], pkg.requires_human_approval))
    rt.invalidate("discover")
    try:
        rt.approval_package("verify")
        refused = "aprueba"
    except ValueError as exc:
        refused = str(exc).split(":")[0]
    rep("P16-rechazado-tras-invalidar", "GRAPH_STALE_VERSION", refused)
    rep("P18-traza", (6, ["accept", "accept", "accept", "invalidate_upstream", "accept", "accept", "accept"][: len(trace)], "graph_dependency"),
        (len(trace) - 1, [str(t.decision) for t in trace], str(next(t.failure_layer for t in trace if t.decision is ControllerDecision.INVALIDATE_UPSTREAM))))
    rep("P18-jsonl", True, all(json.loads(t.to_json())["contract_hash"] == rt._contract_hash for t in trace))

    always = lambda c, i, f: NodeResult(defects=(StructuredDefect("STALE_SOURCE", "discover", "otra vez"),), invalidate=("discover",))  # noqa: E731
    res = pipeline(always, rewinds=2).run()
    rep("P15-rondas-acotadas", ("exhausted", 3, 3), (str(res.status), res.rewinds, dict(res.executions)["discover"]))
    rogue = lambda c, i, f: NodeResult(invalidate=("challenge",))  # noqa: E731
    res = pipeline(rogue).run()
    rep("P15-retorno-no-declarado", ("rejected", "UNDECLARED_RETURN_EDGE"), (str(res.status), res.defects[0].code))
    rep("P18-capas", ["harness_permission", "harness_scope", "graph_stale_version", "loop_stall", "loop_validation", None],
        [None if x is None else str(x) for x in (
            classify_failure_layer(ControllerDecision.BLOCK, [StructuredDefect("TOOL_NOT_ALLOWED", "x", "y")]),
            classify_failure_layer(ControllerDecision.REJECT, [StructuredDefect("TOOL_BUDGET_EXHAUSTED", "x", "y")]),
            classify_failure_layer(ControllerDecision.REJECT, [StructuredDefect("GRAPH_STALE_VERSION", "x", "y")]),
            classify_failure_layer(ControllerDecision.STALL_ABORT, [StructuredDefect("ODD", "x", "y")]),
            classify_failure_layer(ControllerDecision.REJECT, [StructuredDefect("ODD", "x", "y")]),
            classify_failure_layer(ControllerDecision.ACCEPT, []),
        )])
    print("python", sys.version.split()[0])
    print("RESULTADO:", "todos los escenarios coinciden con su prediccion" if not FAILED else f"FALLAN: {FAILED}")
