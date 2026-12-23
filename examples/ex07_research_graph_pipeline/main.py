from __future__ import annotations

import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from sfa.assiah.sinks import IdempotentActionLog, WriteAheadLogSink, derive_action_id
from sfa.atziluth.axioms import StructuredDefect
from sfa.briah.contracts import (
    ApprovalPackage,
    ArtifactEnvelope,
    DecisionTraceRecord,
    RunContract,
    ValidationResult,
)
from sfa.yetzirah.engine import SephiroticEngine, get_daat_context
from sfa.yetzirah.graph import GraphNode, GraphRunResult, NodeResult, SephiroticGraphRuntime


@dataclass(frozen=True, slots=True)
class Source:
    """Una fuente del corpus: lo que afirma, si apoya la tesis y si esta obsoleta."""

    claim: str
    supports: bool = True
    stale: bool = False


@dataclass(frozen=True, slots=True)
class Brief:
    """Informe: cada afirmacion cita la fuente que la sostiene; las fuentes en contra se declaran."""

    claims: tuple[tuple[str, str], ...]
    contradictions: tuple[str, ...] = ()


DEMO_CORPUS: Mapping[str, Source] = {
    "wal-fsync": Source("Un WAL con fsync conserva los registros confirmados tras una caida."),
    "hash-chain": Source("Un hash encadenado detecta una trama alterada."),
    "old-benchmark": Source("La compactacion nunca hace falta.", stale=True),
    "fsync-cost": Source("fsync en cada escritura reduce el rendimiento.", supports=False),
}

_Inputs = Mapping[str, ArtifactEnvelope[object]]
_Feedback = tuple[StructuredDefect, ...]


def _source_ids(envelope: ArtifactEnvelope[object]) -> tuple[str, ...]:
    payload = envelope.payload
    assert isinstance(payload, tuple)
    return payload


class DropFlaggedClaims:
    """Shin: retira las afirmaciones que Guevura marco, leyendo las ordenes de trabajo del bus Daat."""

    def assimilate_entropy(self, candidate: Brief, errors: list[str], attempt: int) -> Brief:
        defects = get_daat_context()["shin_defects"]
        assert isinstance(defects, tuple)
        flagged = {defect.locator for defect in defects}
        kept = tuple(c for i, c in enumerate(candidate.claims) if f"claim:{i}" not in flagged)
        return Brief(kept, candidate.contradictions)


def build_pipeline(
    corpus: Mapping[str, Source],
    trace_sink: Callable[[DecisionTraceRecord], None] | None = None,
    max_graph_rewinds: int = 2,
) -> SephiroticGraphRuntime:
    """discover y challenge en paralelo -> synthesize -> verify, que puede invalidar solo discover."""
    # Triada superior: objetivo, artefactos y fronteras se sellan una vez y bajan intactos.
    contract = RunContract(
        task_id="research-brief",
        allowed_tools=frozenset({"read_corpus"}),
        allowed_sources=frozenset(corpus),
        max_attempts=3,
        max_tool_calls=len(corpus),
        require_human_approval=True,
        goal="Informe sobre durabilidad del WAL en el que cada afirmacion cita su fuente.",
        artifacts=frozenset({"discover", "challenge", "synthesize", "verify"}),
    )

    def discover(contract: RunContract, inputs: _Inputs, feedback: _Feedback) -> NodeResult:
        excluded = {defect.locator.removeprefix("discover:") for defect in feedback}
        found = tuple(
            sorted(s for s in contract.allowed_sources if corpus[s].supports and s not in excluded)
        )
        if not found:
            missing = StructuredDefect("NO_EVIDENCE", "discover", "aportar una fuente vigente a favor", True)
            return NodeResult(defects=(missing,))
        return NodeResult(payload=found)

    def challenge(contract: RunContract, inputs: _Inputs, feedback: _Feedback) -> NodeResult:
        return NodeResult(payload=tuple(sorted(s for s in contract.allowed_sources if not corpus[s].supports)))

    def synthesize(contract: RunContract, inputs: _Inputs, feedback: _Feedback) -> NodeResult:
        supporting, against = _source_ids(inputs["discover"]), _source_ids(inputs["challenge"])
        citable = frozenset(supporting) | frozenset(against)

        def every_claim_is_cited(candidate: Brief, current: Brief) -> ValidationResult:
            defects = tuple(
                StructuredDefect("UNCITED_CLAIM", f"claim:{i}", "citar una fuente aprobada o retirar la afirmacion")
                for i, (_, source) in enumerate(candidate.claims)
                if source not in citable
            )
            return ValidationResult(valid=not defects, defects=defects)

        engine = SephiroticEngine[Brief, Brief](
            initial_state=Brief(()),
            jesed_mutate=lambda state, draft: draft,
            guevura_validate=every_claim_is_cited,
            shin_reconciler=DropFlaggedClaims(),
            max_reconciliation_steps=contract.max_attempts,
            stall_patience=1,
        )
        # El primer borrador incluye una conclusion sin fuente: Guevura la marca y Shin la retira.
        draft = Brief(
            claims=(*((corpus[s].claim, s) for s in supporting), ("La evidencia es concluyente.", "")),
            contradictions=against,
        )
        outcome = engine.dispatch_outcome(draft)
        if not outcome.accepted:
            return NodeResult(defects=outcome.defects, loop_status=outcome.loop_status)
        declared = (
            (StructuredDefect("CONTRADICTORY_SOURCES", "brief", f"fuentes en contra: {', '.join(against)}"),)
            if against
            else ()
        )
        return NodeResult(payload=outcome.state, defects=declared, checks=("every-claim-cited",))

    def verify(contract: RunContract, inputs: _Inputs, feedback: _Feedback) -> NodeResult:
        brief = inputs["synthesize"].payload
        assert isinstance(brief, Brief)
        stale = tuple(
            StructuredDefect("STALE_SOURCE", f"discover:{source}", f"excluir {source}: fuente obsoleta")
            for _, source in brief.claims
            if corpus[source].stale
        )
        if stale:
            return NodeResult(defects=stale, invalidate=("discover",))
        return NodeResult(payload=brief, checks=("fresh-sources",))

    return SephiroticGraphRuntime(
        contract,
        [
            GraphNode("discover", discover, produces=tuple),
            GraphNode("challenge", challenge, produces=tuple),
            GraphNode("synthesize", synthesize, depends_on=("discover", "challenge"), produces=Brief),
            GraphNode("verify", verify, depends_on=("synthesize",), produces=Brief, may_invalidate=("discover",)),
        ],
        max_graph_rewinds=max_graph_rewinds,
        trace_sink=trace_sink,
    )


def publication_id(package: ApprovalPackage[object]) -> str:
    """Identificador del efecto externo: el mismo paquete da el mismo id tras una caida."""
    return derive_action_id(package.contract_hash, package.artifact.artifact_id, package.artifact.version, 0)


def publish(
    package: ApprovalPackage[object],
    log: IdempotentActionLog,
    effect: Callable[[str], None],
    approved_by: str | None = None,
) -> bool:
    """Maljut: publica el paquete como mucho una vez. Devuelve True solo si el efecto corrio ahora.

    `requires_human_approval` viaja en el paquete; quien ejecuta el efecto lo hace cumplir.
    """
    if package.requires_human_approval and not approved_by:
        raise PermissionError("El paquete requiere aprobacion humana antes de publicarse.")
    return log.execute(publication_id(package), effect)


def run_demo(wal_path: Path, corpus: Mapping[str, Source] = DEMO_CORPUS) -> tuple[GraphRunResult, list[str]]:
    trace: list[DecisionTraceRecord] = []
    result = build_pipeline(corpus, trace_sink=trace.append).run()
    published: list[str] = []
    print(f"Estado del grafo          : {result.status}")
    print(f"Ejecuciones por nodo      : {dict(result.executions)}")
    print(f"Rondas de invalidacion    : {result.rewinds}")
    print(f"Decisiones trazadas       : {[f'{t.node_id}:{t.decision}' for t in trace]}")
    package = result.package
    if package is None:
        print(f"Defectos                  : {[d.code for d in result.defects]}")
        return result, published
    print(f"Yesod (8) Linaje          : {[(n, v) for n, v, _ in package.lineage]}")
    print(f"Yesod (8) Limitaciones    : {[d.code for d in package.limitations]}")
    print(f"Yesod (8) Comprobaciones  : {list(package.checks_passed)}")
    print(f"Requiere aprobacion humana: {package.requires_human_approval}")
    reviewer = "revisor de guardia"
    first = publish(package, IdempotentActionLog(WriteAheadLogSink(wal_path)), published.append, reviewer)
    # Un proceso que arranca de nuevo relee el WAL: la publicacion ya consta y no se repite.
    again = publish(package, IdempotentActionLog(WriteAheadLogSink(wal_path)), published.append, reviewer)
    print(f"Maljut (9) Publicado      : primera={first} reintento={again} efectos={len(published)}")
    return result, published


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run_demo(Path(tmp) / "publications.wal")
