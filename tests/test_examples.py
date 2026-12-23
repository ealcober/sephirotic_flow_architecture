from __future__ import annotations

import asyncio
from collections.abc import Mapping
from pathlib import Path

import pytest

from examples.ex01_sudoku_kabbalistico import main as sudoku
from examples.ex02_ai_swarm_demo import main as swarm_demo
from examples.ex03_zero_gc_game_loop import main as game_loop
from examples.ex04_wal_resilient_ledger import main as ledger_demo
from sfa.assiah.sinks import package_action_id
from sfa.briah.contracts import Approval, ApprovalPackage, ValidationResult
from sfa.yetzirah.engine import SephiroticEngine, ZeroGCBuffer, get_daat_context


def test_sudoku_assignment_is_valid_and_immutable() -> None:
    board = sudoku.SudokuBoard.solved_for_demo()
    candidate = sudoku.jesed_assignment(
        board,
        sudoku.SudokuAssignment(0, 2, 4),
    )
    verdict = sudoku.validate_sudoku(candidate, board)
    assert verdict.valid
    assert board.cells[0][2] == 0
    assert candidate.cells[0][2] == 4


def test_sudoku_shin_resolves_collision_in_target_cell() -> None:
    engine = SephiroticEngine[sudoku.SudokuBoard, sudoku.SudokuAssignment](
        initial_state=sudoku.SudokuBoard.solved_for_demo(),
        jesed_mutate=sudoku.jesed_assignment,
        guevura_validate=sudoku.validate_sudoku,
        shin_reconciler=sudoku.SudokuShin(),
        max_reconciliation_steps=3,
    )
    assert engine.dispatch(sudoku.SudokuAssignment(0, 2, 5)) is True
    assert engine.state.cells[0][2] in {1, 2, 4}


def test_ai_swarm_reconciles_and_materializes_only_safe_plan() -> None:
    swarm = swarm_demo.build_swarm()
    assert swarm.execute_goal("Auditar usuarios activos")
    assert len(swarm.state.entropy_traces) == 1
    assert swarm.state.pending_plan is not None
    assert all(
        step.tool_name in {"sql_query", "python_exec"}
        for step in swarm.state.pending_plan.steps
    )


def test_zero_gc_hot_loop_has_zero_traced_heap() -> None:
    assert game_loop.measure_hot_loop(frames=60) == 0


def test_zero_gc_measurement_detects_a_step_that_retains_memory() -> None:
    class LeakyLoop(game_loop.FractalGameLoop):
        def step(self, delta: float) -> None:
            super().step(delta)
            self.retained = bytearray(4096)

    # La medicion sabe fallar: un step() que retiene memoria no da 0.
    assert game_loop.measure_hot_loop(frames=60, loop_factory=LeakyLoop) >= 4096


def test_ex03_shares_buffer_across_processes() -> None:
    # Los lectores arrancan a la vez con una senal comun: sin ipc_lock() se pierden actualizaciones.
    assert game_loop.run_shared_reader(readers=2, increments=100_000) == 200_000.0


def test_wal_ledger_rehydrates_and_balance_is_zero(tmp_path: Path) -> None:
    log_path = tmp_path / "ledger.wal"
    state, view = ledger_demo.run_demo(log_path)
    assert view.total == 0
    assert ledger_demo.project_yesod(state).total == 0
    assert len(ledger_demo.replay(log_path).entries) == 2


def test_ledger_rota_apply_and_revert() -> None:
    debit = ledger_demo.LedgerEntry("cash", -100, "tx-1")
    credit = ledger_demo.LedgerEntry("sales", 100, "tx-1")
    state = ledger_demo.LedgerState()
    applied = ledger_demo.ledger_mutate(state, ledger_demo.LedgerIntent((debit, credit), "apply"))
    assert ledger_demo.ledger_validate(applied, state).valid

    rota = ledger_demo.LedgerRota()
    assert rota.backward(rota.forward(applied)) == applied

    reverted = ledger_demo.ledger_mutate(applied, ledger_demo.LedgerIntent((debit,), "revert"))
    assert reverted.entries == ()


def test_daat_context_is_isolated_across_async_tasks() -> None:
    async def dispatch_two_contexts() -> tuple[int, int]:
        def jesed_read_daat(state: int, delta: int) -> int:
            ctx_val = int(str(get_daat_context().get("value", -1)))
            return ctx_val + delta

        engine = SephiroticEngine[int, int](
            initial_state=0,
            jesed_mutate=jesed_read_daat,
            guevura_validate=lambda candidate, current: ValidationResult(valid=True),
        )

        async def run_task(secret: int) -> int:
            await asyncio.sleep(0)
            engine.dispatch(0, daat_context={"value": secret})
            return engine.state

        one_result, other_result = await asyncio.gather(run_task(10), run_task(20))
        return one_result, other_result

    assert asyncio.run(dispatch_two_contexts()) == (10, 20)


def test_zero_gc_close_is_idempotent() -> None:
    buffer = ZeroGCBuffer(byte_size=128)
    buffer.close()
    buffer.close()


def test_ex05_unified_reconciliation_suite() -> None:
    from examples.ex05_gpt61_sol_reconciliation import main as suite_demo

    outcomes = suite_demo.run_suite(mode="mock")
    assert len(outcomes) == 3
    assert outcomes[0].accepted is True and outcomes[0].shin_cycles == 0
    assert outcomes[1].accepted is True and outcomes[1].shin_cycles == 1
    assert outcomes[2].accepted is False and outcomes[2].final_steps == ()


def test_ex06_hybrid_ai_to_wal_pipeline(tmp_path: Path) -> None:
    from examples.ex06_hybrid_ledger_ai_pipeline import main as hybrid_demo

    res = hybrid_demo.run_hybrid_pipeline(tmp_path / "hybrid.wal", mode="mock")
    assert res.accepted is True
    assert res.shin_cycles == 1
    assert res.persisted_entries == 2
    assert sum(res.balances.values()) == 0


def test_ex07_selective_invalidation_and_approval_package(tmp_path: Path) -> None:
    from examples.ex07_research_graph_pipeline import main as research_demo

    result, published = research_demo.run_demo(tmp_path / "publications.wal")
    assert str(result.status) == "accepted" and result.rewinds == 1
    versions = {a.artifact_id: a.version for a in result.artifacts}
    assert (versions["challenge"], versions["discover"]) == (1, 2)
    package = result.package
    assert package is not None
    assert [(n, v) for n, v, _ in package.lineage] == [("discover", 2), ("challenge", 1), ("synthesize", 2)]
    brief = package.artifact.payload
    assert isinstance(brief, research_demo.Brief)
    # Cada afirmacion cita una fuente vigente del corpus; la obsoleta y la conclusion sin fuente no entran.
    assert [source for _, source in brief.claims] == ["hash-chain", "wal-fsync"]
    assert brief.contradictions == ("fsync-cost",)
    assert [d.code for d in package.limitations] == ["CONTRADICTORY_SOURCES"]
    assert published == [package_action_id(package)]


def test_ex07_publication_id_depends_on_content() -> None:
    import dataclasses

    from examples.ex07_research_graph_pipeline import main as research_demo

    def package_for(corpus: Mapping[str, research_demo.Source]) -> ApprovalPackage[object]:
        package = research_demo.build_pipeline(corpus).run().package
        assert package is not None
        return package

    first, again = package_for(research_demo.DEMO_CORPUS), package_for(research_demo.DEMO_CORPUS)
    changed = package_for(
        {key: dataclasses.replace(src, claim=src.claim + " Medido en 2026.") for key, src in research_demo.DEMO_CORPUS.items()}
    )
    # Mismo contrato y misma version en las tres corridas: lo que distingue la publicacion es el contenido.
    assert (first.contract_hash, first.artifact.version) == (changed.contract_hash, changed.artifact.version)
    assert first.artifact.content_hash != changed.artifact.content_hash
    assert package_action_id(first) == package_action_id(again)
    assert package_action_id(first) != package_action_id(changed)


def test_ex07_publication_requires_approval(tmp_path: Path) -> None:
    from examples.ex07_research_graph_pipeline import main as research_demo
    from sfa.assiah.sinks import IdempotentActionLog, WriteAheadLogSink

    package = research_demo.build_pipeline(research_demo.DEMO_CORPUS).run().package
    assert package is not None and package.requires_human_approval is True
    log = IdempotentActionLog(WriteAheadLogSink(tmp_path / "approval.wal"))
    published: list[str] = []
    with pytest.raises(PermissionError, match="APPROVAL_REQUIRED"):
        log.execute_package(package, published.append)
    assert published == [] and log.state(package_action_id(package)) == "absent"
    approval = Approval("revisora", "2026-12-23T10:00:00Z", package.artifact.content_hash)
    assert log.execute_package(package, published.append, approval) is True
    assert len(published) == 1


def test_ex08_gate_blocks_unapproved_source_and_run_state_resumes(tmp_path: Path) -> None:
    from examples.ex08_harness_tool_gate import main as harness_demo

    saved, resumed, handled = harness_demo.run_demo(tmp_path / "runs.wal")
    denied, allowed = saved
    assert str(denied.status) == "blocked" and denied.tool_calls_used == 0
    assert [d.code for d in denied.unresolved_defects] == ["SOURCE_NOT_ALLOWED"]
    assert str(allowed.status) == "accepted" and allowed.unresolved_defects == ()
    assert handled == ["corpus"]  # una sola llamada llego al handler en total
    assert resumed == saved  # los dos estados se leen del WAL tal como se guardaron
