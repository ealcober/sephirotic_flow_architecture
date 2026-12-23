from __future__ import annotations

import dataclasses
import hashlib
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import Enum
from graphlib import TopologicalSorter

from sfa.atziluth.axioms import (
    ControllerDecision,
    LoopStatus,
    NodeStatus,
    StructuredDefect,
    flow_ancestors,
    validate_flow_graph,
)
from sfa.briah.contracts import (
    ApprovalPackage,
    ArtifactEnvelope,
    DecisionTraceRecord,
    RunContract,
    classify_failure_layer,
)


@dataclass(frozen=True, slots=True)
class NodeResult:
    """Resultado de un nodo: su artefacto, sus defectos y, si es un verificador, a quien invalida."""

    payload: object = None
    defects: tuple[StructuredDefect, ...] = ()
    invalidate: tuple[str, ...] = ()
    checks: tuple[str, ...] = ()
    # Si el nodo corrio un bucle de reparacion, como termino: la traza distingue un estancamiento.
    loop_status: LoopStatus | None = None


NodeRun = Callable[
    [RunContract, Mapping[str, ArtifactEnvelope[object]], tuple[StructuredDefect, ...]], NodeResult
]


@dataclass(frozen=True, slots=True)
class GraphNode:
    """Nodo de trabajo: `run(contrato, artefactos de sus dependencias, ordenes de trabajo)`."""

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
    # Un paquete por sumidero (nodo del que nadie depende), en orden topologico.
    packages: tuple[ApprovalPackage[object], ...]

    @property
    def package(self) -> ApprovalPackage[object] | None:
        """El paquete del unico sumidero. Con varios hay que elegir uno de `packages`."""
        if len(self.packages) > 1:
            sinks = ", ".join(p.artifact.artifact_id for p in self.packages)
            raise ValueError(f"GRAPH_MULTIPLE_SINKS: {sinks}")
        return self.packages[0] if self.packages else None


# De mas grave a menos: si varios resultados de una oleada detienen el grafo, gana el primero.
_STOP_ORDER = (LoopStatus.BLOCKED, LoopStatus.EXHAUSTED, LoopStatus.REJECTED)


def _canonical(value: object) -> str:
    """Forma canonica de un payload para su hash: la misma en cualquier proceso."""
    if isinstance(value, Enum):
        return f"{type(value).__qualname__}.{value.name}"
    if value is None or isinstance(value, (bool, int, float, str, bytes)):
        return f"{type(value).__name__}:{value!r}"
    if isinstance(value, (tuple, list)):
        return f"{type(value).__name__}[" + ",".join(_canonical(v) for v in value) + "]"
    if isinstance(value, (set, frozenset)):
        return f"{type(value).__name__}{{" + ",".join(sorted(_canonical(v) for v in value)) + "}"
    if isinstance(value, Mapping):
        items = sorted((_canonical(k), _canonical(v)) for k, v in value.items())
        return "map{" + ",".join(f"{k}={v}" for k, v in items) + "}"
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        fields = ",".join(f"{f.name}={_canonical(getattr(value, f.name))}" for f in dataclasses.fields(value))
        return f"{type(value).__qualname__}({fields})"
    raise TypeError(f"{type(value).__name__} no tiene forma canonica")


class SephiroticGraphRuntime:
    """Ejecuta un grafo de trabajo validado, por oleadas, con invalidacion incremental acotada.

    El `RunContract` (la triada superior) entra una vez, al construir: queda sellado con su hash y
    todos los nodos reciben el mismo objeto. El descenso sigue el orden topologico; el unico
    camino hacia arriba es la invalidacion de un ancestro declarado, que vuelve a ejecutarlo con
    los defectos como ordenes de trabajo y nunca modifica el contrato.
    """

    def __init__(
        self,
        contract: RunContract,
        nodes: Sequence[GraphNode],
        max_graph_rewinds: int = 2,
        max_workers: int = 4,
        trace_sink: Callable[[DecisionTraceRecord], None] | None = None,
    ) -> None:
        if max_graph_rewinds < 0 or max_workers < 1:
            raise ValueError("max_graph_rewinds no puede ser negativo y max_workers debe ser mayor que cero.")
        self._nodes = {n.node_id: n for n in nodes}
        if len(self._nodes) != len(nodes):
            raise ValueError("node_id duplicado.")
        forward = {n.node_id: n.depends_on for n in nodes}
        errors = list(validate_flow_graph(forward, {n.node_id: n.may_invalidate for n in nodes}))
        if contract.artifacts:
            errors += [f"UNDECLARED_ARTIFACT: {n}" for n in sorted(self._nodes) if n not in contract.artifacts]
        # isinstance() no admite genericos parametrizados (tuple[str, ...]): se rechazan al construir.
        errors += [f"INVALID_PRODUCES: {n.node_id}" for n in nodes if not isinstance(n.produces, type)]
        if errors:
            raise ValueError("; ".join(errors))
        self._contract = contract
        self._contract_hash = contract.contract_hash()
        self._order = tuple(TopologicalSorter(forward).static_order())
        self._ancestors = {n: flow_ancestors(forward, n) for n in forward}
        self._dependents = {n: frozenset(m for m in forward if n in self._ancestors[m]) for n in forward}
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
        self._stop: LoopStatus | None = None

    def _call(self, node_id: str) -> tuple[tuple[tuple[str, int], ...], NodeResult]:
        node = self._nodes[node_id]
        inputs = {d: self._artifacts[d] for d in node.depends_on}
        used = tuple((d, inputs[d].version) for d in node.depends_on)
        try:
            result = node.run(self._contract, inputs, self._feedback.get(node_id, ()))
            if not isinstance(result, NodeResult):
                raise TypeError(f"el nodo devolvio {type(result).__name__}, no NodeResult")
            return used, result
        except Exception as exc:  # un nodo que lanza es un fallo de ese nodo, no del grafo
            return used, NodeResult(defects=(StructuredDefect("NODE_ERROR", node_id, repr(exc)),))

    def invalidate(self, node_id: str) -> frozenset[str]:
        """Marca el nodo y sus dependientes transitivos; las ramas hermanas conservan su artefacto."""
        affected = frozenset({node_id}) | self._dependents[node_id]
        for n in affected:
            if self._status[n] is not NodeStatus.PENDING:
                self._status[n] = NodeStatus.NEEDS_REVALIDATION
        return affected

    def _emit(
        self,
        node_id: str,
        used: tuple[tuple[str, int], ...],
        operation: str,
        defects: tuple[StructuredDefect, ...],
        decision: ControllerDecision,
    ) -> None:
        if self._trace is not None:
            self._trace(
                DecisionTraceRecord(
                    contract_hash=self._contract_hash,
                    node_id=node_id,
                    input_artifacts=used,
                    proposed_action=f"run:{node_id}",
                    executed_operation=operation,
                    verdict=decision is ControllerDecision.ACCEPT,
                    defects=defects,
                    decision=decision,
                    failure_layer=classify_failure_layer(decision, defects),
                )
            )

    def _fail(
        self, node_id: str, used: tuple[tuple[str, int], ...],
        defects: tuple[StructuredDefect, ...], status: NodeStatus, decision: ControllerDecision,
    ) -> bool:
        self._status[node_id] = status
        self._failures += defects
        stop = {ControllerDecision.BLOCK: LoopStatus.BLOCKED, ControllerDecision.EXHAUST: LoopStatus.EXHAUSTED}.get(
            decision, LoopStatus.REJECTED
        )
        if self._stop is None or _STOP_ORDER.index(stop) < _STOP_ORDER.index(self._stop):
            self._stop = stop
        self._emit(node_id, used, "none", defects, decision)
        return False

    def _add_work_orders(self, target: str, defects: tuple[StructuredDefect, ...]) -> None:
        """Las ordenes de trabajo de un nodo se acumulan sin repetir durante toda la corrida."""
        current = self._feedback.get(target, ())
        known = {d.fingerprint for d in current}
        self._feedback[target] = current + tuple(d for d in defects if d.fingerprint not in known)

    def _apply(self, node_id: str, used: tuple[tuple[str, int], ...], result: NodeResult) -> bool:
        """Aplica un resultado. Devuelve False si el grafo debe detenerse."""
        node = self._nodes[node_id]
        stale_inputs = any(
            self._status[d] is not NodeStatus.VALID or self._artifacts[d].version != v for d, v in used
        )
        if (
            stale_inputs
            and result.invalidate
            and all(
                t in node.may_invalidate and self._status[t] is NodeStatus.NEEDS_REVALIDATION
                for t in result.invalidate
            )
        ):
            # Otro verificador de esta oleada ya invalido a ese ancestro: sus defectos se suman a
            # la misma ronda en vez de perderse. Sin esto, dos verificadores oscilan sin converger.
            for target in result.invalidate:
                self._add_work_orders(target, result.defects)
            self._emit(node_id, used, "none", result.defects, ControllerDecision.INVALIDATE_UPSTREAM)
            return True
        if stale_inputs:
            # Una invalidacion de esta misma oleada dejo obsoletas sus entradas: el resultado se
            # descarta y el nodo se reejecuta. Sin esto, un artefacto VALID citaria una version superada.
            stale = StructuredDefect("GRAPH_STALE_VERSION", node_id, "se reejecuta con las versiones vigentes")
            self._emit(node_id, used, "none", (stale,), ControllerDecision.REJECT)
            return True
        if any(d.is_blocking for d in result.defects):
            return self._fail(node_id, used, result.defects, NodeStatus.BLOCKED, ControllerDecision.BLOCK)
        if result.invalidate:
            undeclared = [t for t in result.invalidate if t not in node.may_invalidate]
            if undeclared:
                defect = StructuredDefect("UNDECLARED_RETURN_EDGE", node_id, f"declara may_invalidate={undeclared}")
                return self._fail(node_id, used, (defect,), NodeStatus.FAILED, ControllerDecision.REJECT)
            if self._rewinds >= self._max_rewinds:
                return self._fail(node_id, used, result.defects, NodeStatus.FAILED, ControllerDecision.EXHAUST)
            self._rewinds += 1  # cuenta las invalidaciones hechas: nunca supera la cota
            for target in result.invalidate:
                self.invalidate(target)
                self._add_work_orders(target, result.defects)
            self._emit(node_id, used, "none", result.defects, ControllerDecision.INVALIDATE_UPSTREAM)
            return True
        if result.payload is None or not isinstance(result.payload, node.produces):
            defects = result.defects or (
                StructuredDefect("PAYLOAD_TYPE", node_id, f"se esperaba {node.produces.__name__}"),
            )
            stalled = result.loop_status is LoopStatus.STALLED
            decision = ControllerDecision.STALL_ABORT if stalled else ControllerDecision.REJECT
            return self._fail(node_id, used, defects, NodeStatus.FAILED, decision)
        try:
            digest = hashlib.sha256(_canonical(result.payload).encode("utf-8")).hexdigest()
        except (TypeError, RecursionError) as exc:  # tipo sin forma canonica, o contenido ciclico
            defect = StructuredDefect("PAYLOAD_NOT_CANONICAL", node_id, str(exc))
            return self._fail(node_id, used, (defect,), NodeStatus.FAILED, ControllerDecision.REJECT)
        version = self._artifacts[node_id].version + 1 if node_id in self._artifacts else 1
        self._artifacts[node_id] = ArtifactEnvelope(node_id, version, result.payload, digest, used)
        self._status[node_id] = NodeStatus.VALID
        self._limitations[node_id] = result.defects
        self._checks[node_id] = result.checks
        self._emit(node_id, used, f"{node_id}:v{version}", result.defects, ControllerDecision.ACCEPT)
        return True

    def run(self) -> GraphRunResult:
        go = True
        self._stop = None
        while go:
            ready = [
                n
                for n in self._order
                if self._status[n] in (NodeStatus.PENDING, NodeStatus.NEEDS_REVALIDATION)
                and all(self._status[d] is NodeStatus.VALID for d in self._nodes[n].depends_on)
            ]
            if not ready:
                break
            # Cada nodo escribe solo su propio artefacto: las salidas de una oleada son disjuntas.
            with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
                results = list(pool.map(self._call, ready))
            for node_id in ready:  # cuenta ejecuciones reales, se aplique o no su resultado
                self._executions[node_id] += 1
            # La oleada se aplica entera: cada ejecucion queda decidida y trazada, y el grafo se
            # detiene despues si alguno de sus resultados bloquea o falla.
            for node_id, (used, result) in zip(ready, results):
                if not self._apply(node_id, used, result):
                    go = False
        statuses = set(self._status.values())
        if statuses == {NodeStatus.VALID}:
            status = LoopStatus.ACCEPTED
        elif self._stop is not None:
            status = self._stop
        elif NodeStatus.BLOCKED in statuses:
            status = LoopStatus.BLOCKED
        else:
            status = LoopStatus.REJECTED
        return GraphRunResult(
            status=status,
            node_status=tuple((n, self._status[n]) for n in self._order),
            artifacts=tuple(self._artifacts[n] for n in self._order if n in self._artifacts),
            executions=tuple((n, self._executions[n]) for n in self._order),
            rewinds=self._rewinds,
            defects=tuple(self._failures),
            packages=tuple(self.approval_package(n) for n in self._order if not self._dependents[n])
            if status is LoopStatus.ACCEPTED
            else (),
        )

    def approval_package(self, node_id: str) -> ApprovalPackage[object]:
        """Proyeccion de Yesod: solo existe si todo el linaje del nodo es valido y vigente."""
        lineage_ids = [n for n in self._order if n in self._ancestors[node_id]]
        members = (*lineage_ids, node_id)
        for n in members:
            # La invalidacion es transitiva: un artefacto VALID nunca depende de una version
            # superada, asi que basta comprobar el estado de cada miembro del linaje.
            if self._status[n] is not NodeStatus.VALID:
                raise ValueError(f"GRAPH_STALE_VERSION: {n} esta en {self._status[n]}")
        return ApprovalPackage(
            contract_hash=self._contract_hash,
            artifact=self._artifacts[node_id],
            lineage=tuple((n, self._artifacts[n].version, self._artifacts[n].content_hash) for n in lineage_ids),
            limitations=tuple(d for n in members for d in self._limitations.get(n, ())),
            checks_passed=tuple(c for n in members for c in self._checks.get(n, ())),
            requires_human_approval=self._contract.require_human_approval,
        )


__all__ = ["GraphNode", "GraphRunResult", "NodeResult", "NodeRun", "SephiroticGraphRuntime"]
