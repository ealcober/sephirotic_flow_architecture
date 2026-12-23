"""Regresion del flujo completo: los cinco escenarios de benchmarks/eval_workflows.py (plan 01, P19)."""
from __future__ import annotations

import pytest

from benchmarks.eval_workflows import WorkflowEvalReport, run_scenarios
from sfa.atziluth.axioms import LoopStatus


@pytest.fixture(scope="module")
def report() -> WorkflowEvalReport:
    return run_scenarios()


def test_workflow_nominal_is_accepted_without_rework(report: WorkflowEvalReport) -> None:
    nominal = report.scenario("nominal")
    assert nominal.status is LoopStatus.ACCEPTED
    assert (nominal.rewinds, nominal.limitations) == (0, ())
    assert all(runs == 1 for _, runs in nominal.executions)


def test_workflow_contradictory_sources_are_declared(report: WorkflowEvalReport) -> None:
    contradictory = report.scenario("contradictory_sources")
    assert contradictory.status is LoopStatus.ACCEPTED
    assert contradictory.limitations == ("CONTRADICTORY_SOURCES",)


def test_workflow_insufficient_evidence_blocks(report: WorkflowEvalReport) -> None:
    insufficient = report.scenario("insufficient_evidence")
    assert insufficient.status is LoopStatus.BLOCKED
    assert insufficient.defects == ("NO_EVIDENCE",)
    # `challenge` corrio en la misma oleada que el bloqueo de `discover`: su artefacto se conserva.
    assert (insufficient.versions, insufficient.effects) == ((("challenge", 1),), 0)


def test_workflow_stale_source_invalidates_only_its_branch(report: WorkflowEvalReport) -> None:
    stale = report.scenario("stale_source_in_branch")
    assert stale.status is LoopStatus.ACCEPTED and stale.rewinds == 1
    assert dict(stale.versions) == {"discover": 2, "challenge": 1, "synthesize": 2, "verify": 1}
    assert dict(stale.executions)["challenge"] == 1
    assert stale.uncited_or_stale_claims == 0


def test_workflow_crash_during_publication_resumes_without_duplicating(report: WorkflowEvalReport) -> None:
    crash = report.scenario("crash_during_publication")
    assert crash.status is LoopStatus.ACCEPTED
    assert crash.effects == 1  # el efecto ocurrio antes de la caida y ninguna reanudacion lo repite


def test_workflow_metrics_have_no_false_accepts_or_duplicates(report: WorkflowEvalReport) -> None:
    assert report.quality == 1.0 and report.recovery == 1.0
    assert (report.false_accepts, report.false_rejects, report.duplicate_effects) == (0, 0, 0)
    assert report.blocked_violations == 2  # el bloqueo por falta de evidencia y la fuente obsoleta
    assert report.efficiency == pytest.approx(19 / 16)
