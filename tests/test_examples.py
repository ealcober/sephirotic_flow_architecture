from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
from types import ModuleType
from sfa.yetzirah.engine import DAAT_ABYSS_BUS, SephiroticEngine, ZeroGCBuffer
from sfa.briah.contracts import ValidationResult


def load_example(name: str, path: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"No se pudo cargar {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sudoku = load_example("sudoku_example", "examples/01_sudoku_kabbalistico/main.py")
swarm_demo = load_example("swarm_example", "examples/02_ai_swarm_demo/main.py")
game_loop = load_example("game_loop_example", "examples/03_zero_gc_game_loop/main.py")
ledger_demo = load_example("ledger_example", "examples/04_wal_resilient_ledger/main.py")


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


def test_ai_swarm_reconciles_and_materializes_only_safe_plan() -> None:
    swarm = swarm_demo.build_swarm()
    assert swarm.execute_goal("Auditar usuarios activos")
    assert len(swarm.state.entropy_traces) == 1
    assert swarm.state.pending_plan is not None
    assert all(step.tool_name in {"sql_query", "python_exec"} for step in swarm.state.pending_plan.steps)


def test_zero_gc_hot_loop_has_zero_traced_heap() -> None:
    loop = game_loop.FractalGameLoop(ship_count=10)
    try:
        loop.step(1.0 / 60.0)
    finally:
        loop.close()
    assert game_loop.measure_hot_loop(frames=60) == 0


def test_wal_ledger_rehydrates_and_balance_is_zero(tmp_path: Path) -> None:
    log_path = tmp_path / "ledger.wal"
    state, view = ledger_demo.run_demo(log_path)
    assert view.total == 0
    assert project_yesod(state).total == 0
    assert len(ledger_demo.replay(log_path).entries) == 2


def test_ledger_rota_apply_and_revert() -> None:
    debit = ledger_demo.LedgerEntry("cash", -100, "tx-1")
    credit = ledger_demo.LedgerEntry("sales", 100, "tx-1")
    state = ledger_demo.LedgerState()
    state = ledger_demo.ledger_mutate(state, ledger_demo.LedgerIntent(debit, "apply"))
    applied = ledger_demo.ledger_mutate(state, ledger_demo.LedgerIntent(credit, "apply"))
    reverted = ledger_demo.ledger_mutate(applied, ledger_demo.LedgerIntent(debit, "revert"))
    assert reverted.entries == ()
    assert ledger_demo.ledger_validate(applied, ledger_demo.LedgerState()).valid


def test_daat_context_is_isolated_across_async_tasks() -> None:
    async def dispatch_two_contexts() -> tuple[int, int]:
        engine = SephiroticEngine[int, int](
            initial_state=0,
            jesed_mutate=lambda state, delta: state + delta,
            guevura_validate=lambda candidate, current: ValidationResult(
                valid=candidate <= 100,
                errors=() if candidate <= 100 else ("OVERFLOW",),
            ),
        )
        async def one(value: int) -> int:
            DAAT_ABYSS_BUS.set({"value": value})
            engine.dispatch(value)
            await asyncio.sleep(0)
            return int(DAAT_ABYSS_BUS.get().get("value", -1))

        one_result, other_result = await asyncio.gather(one(10), one(20))
        return one_result, other_result

    assert asyncio.run(dispatch_two_contexts()) == (10, 20)


def test_zero_gc_close_is_idempotent() -> None:
    buffer = ZeroGCBuffer(byte_size=128)
    buffer.close()
    buffer.close()
