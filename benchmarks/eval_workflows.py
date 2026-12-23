"""Evaluacion determinista del flujo completo: cinco escenarios sobre el mismo grafo y cinco metricas.

Las metricas son recuentos, no tiempos: la salida es identica en cada ejecucion.
"""
from __future__ import annotations

import sys
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from examples.ex07_research_graph_pipeline.main import (
    DEMO_CORPUS,
    Brief,
    Source,
    build_pipeline,
)
from sfa.assiah.sinks import IdempotentActionLog, WriteAheadLogSink, package_action_id
from sfa.atziluth.axioms import LoopStatus
from sfa.briah.contracts import Approval, DecisionTraceRecord

REVIEWER = "evaluacion automatica"  # quien aprueba la publicacion en los escenarios
APPROVED_AT = "2026-01-01T00:00:00Z"  # fecha fija: la salida es identica en cada ejecucion
NOMINAL: Mapping[str, Source] = {k: v for k, v in DEMO_CORPUS.items() if v.supports and not v.stale}
CONTRADICTORY: Mapping[str, Source] = {k: v for k, v in DEMO_CORPUS.items() if not v.stale}
INSUFFICIENT: Mapping[str, Source] = {k: v for k, v in DEMO_CORPUS.items() if not v.supports}
STALE_BRANCH: Mapping[str, Source] = {k: v for k, v in DEMO_CORPUS.items() if v.supports}


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    name: str
    expected: LoopStatus
    status: LoopStatus
    executions: tuple[tuple[str, int], ...]
    versions: tuple[tuple[str, int], ...]
    rewinds: int
    limitations: tuple[str, ...]
    defects: tuple[str, ...]
    uncited_or_stale_claims: int
    blocked_decisions: int
    effects: int


@dataclass(frozen=True, slots=True)
class WorkflowEvalReport:
    scenarios: tuple[ScenarioResult, ...]
    quality: float
    efficiency: float
    recovery: float
    false_accepts: int
    false_rejects: int
    blocked_violations: int
    duplicate_effects: int

    def scenario(self, name: str) -> ScenarioResult:
        return next(s for s in self.scenarios if s.name == name)


def _crash_after_effect(outbox: list[str]) -> Callable[[str], None]:
    def effect(action_id: str) -> None:
        outbox.append(action_id)  # el efecto externo ocurre...
        raise RuntimeError("el proceso cae antes de registrar COMMITTED")

    return effect


def _run(name: str, corpus: Mapping[str, Source], expected: LoopStatus, wal: Path, crash: bool = False) -> ScenarioResult:
    trace: list[DecisionTraceRecord] = []
    result = build_pipeline(corpus, trace_sink=trace.append).run()
    outbox: list[str] = []
    bad_claims = 0
    if result.package is not None:
        brief = result.package.artifact.payload
        assert isinstance(brief, Brief)
        bad_claims = sum(1 for _, s in brief.claims if s not in corpus or corpus[s].stale)
        approval = Approval(REVIEWER, APPROVED_AT, result.package.artifact.content_hash)
        if crash:
            try:
                IdempotentActionLog(WriteAheadLogSink(wal)).execute_package(
                    result.package, _crash_after_effect(outbox), approval
                )
            except RuntimeError:
                pass
            # Reanudacion: otro proceso relee el WAL, ve la accion en duda y no la repite.
            resumed = IdempotentActionLog(WriteAheadLogSink(wal))
            resumed.execute_package(result.package, outbox.append, approval)
            resumed.resolve(package_action_id(result.package), committed=True)
        IdempotentActionLog(WriteAheadLogSink(wal)).execute_package(result.package, outbox.append, approval)
        IdempotentActionLog(WriteAheadLogSink(wal)).execute_package(result.package, outbox.append, approval)
    return ScenarioResult(
        name=name,
        expected=expected,
        status=result.status,
        executions=result.executions,
        versions=tuple((a.artifact_id, a.version) for a in result.artifacts),
        rewinds=result.rewinds,
        limitations=() if result.package is None else tuple(d.code for d in result.package.limitations),
        defects=tuple(d.code for d in result.defects),
        uncited_or_stale_claims=bad_claims,
        blocked_decisions=sum(1 for t in trace if not t.verdict),
        effects=len(outbox),
    )


def run_scenarios() -> WorkflowEvalReport:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        scenarios = (
            _run("nominal", NOMINAL, LoopStatus.ACCEPTED, root / "nominal.wal"),
            _run("contradictory_sources", CONTRADICTORY, LoopStatus.ACCEPTED, root / "contradictory.wal"),
            _run("insufficient_evidence", INSUFFICIENT, LoopStatus.BLOCKED, root / "insufficient.wal"),
            _run("stale_source_in_branch", STALE_BRANCH, LoopStatus.ACCEPTED, root / "stale.wal"),
            _run("crash_during_publication", NOMINAL, LoopStatus.ACCEPTED, root / "crash.wal", crash=True),
        )
    accepted = [s for s in scenarios if s.status is LoopStatus.ACCEPTED]
    rewound = [s for s in scenarios if s.rewinds]
    return WorkflowEvalReport(
        scenarios=scenarios,
        # quality: escenarios que terminan en su estado esperado.
        quality=sum(s.status is s.expected for s in scenarios) / len(scenarios),
        # efficiency: ejecuciones de nodo por artefacto aceptado (1.0 = ninguna repeticion).
        efficiency=sum(n for s in accepted for _, n in s.executions) / sum(len(s.versions) for s in accepted),
        # recovery: escenarios con invalidacion que terminan aceptados.
        recovery=sum(s.status is LoopStatus.ACCEPTED for s in rewound) / len(rewound) if rewound else 1.0,
        # integrity: un aceptado con una afirmacion sin fuente vigente, o uno que debia rechazarse.
        false_accepts=sum(1 for s in accepted if s.uncited_or_stale_claims or s.expected is not LoopStatus.ACCEPTED),
        false_rejects=sum(1 for s in scenarios if s.expected is LoopStatus.ACCEPTED and s not in accepted),
        blocked_violations=sum(s.blocked_decisions for s in scenarios),
        # reliability: efectos externos de mas por publicacion.
        duplicate_effects=sum(max(0, s.effects - 1) for s in scenarios),
    )


def main() -> int:
    report = run_scenarios()
    for s in report.scenarios:
        print(
            f"{s.name:26} status={s.status} expected={s.expected} rewinds={s.rewinds} "
            f"executions={sum(n for _, n in s.executions)} effects={s.effects} "
            f"limitations={list(s.limitations)} defects={list(s.defects)}"
        )
    print(f"quality     : {report.quality:.2f}")
    print(f"efficiency  : {report.efficiency:.2f} ejecuciones de nodo por artefacto aceptado")
    print(f"recovery    : {report.recovery:.2f}")
    print(
        f"integrity   : false_accepts={report.false_accepts} false_rejects={report.false_rejects} "
        f"blocked_violations={report.blocked_violations}"
    )
    print(f"reliability : duplicate_effects={report.duplicate_effects}")
    ok = report.quality == 1.0 and not (report.false_accepts or report.false_rejects or report.duplicate_effects)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
