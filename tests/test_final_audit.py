from __future__ import annotations

import asyncio
from pathlib import Path
from sfa.assiah.sinks import WriteAheadLogSink
from sfa.briah.contracts import ValidationResult
from sfa.yetzirah.engine import SephiroticEngine
from sfa_ai import (
    AgentPlan,
    AgentState,
    AstCodeSafetyGuard,
    CompositeGuevuraGuard,
    SqlReadOnlyGuard,
    SubprocessPythonSandbox,
    SwarmOrchestrator,
    ToolAllowlistGuard,
    ToolCall,
)


def test_blocks_cross_variable_extend_and_join_oom_in_loops() -> None:
    guard = CompositeGuevuraGuard(
        rules=(ToolAllowlistGuard(frozenset({"python_exec"})), AstCodeSafetyGuard())
    )
    # 1. Cross-variable Fibonacci list explosion: a.extend(b); b.extend(a)
    fib_oom = AgentPlan(
        goal="Cross extend OOM",
        steps=(
            ToolCall(
                "python_exec",
                {"code": "a = [1]\nb = [1]\nfor _ in range(1000):\n    a.extend(b)\n    b.extend(a)"},
            ),
        ),
    )
    v1 = guard.validate(AgentState(pending_plan=fib_oom), AgentState())
    assert v1.valid is False
    assert any("FORBIDDEN_IN_LOOP_COLLECTION_GROWTH" in e for e in v1.errors)

    # 2. String join self-growth in loop: s = ''.join([s, s])
    join_oom = AgentPlan(
        goal="Join OOM",
        steps=(
            ToolCall(
                "python_exec",
                {"code": "s = 'x'\nfor _ in range(100):\n    s = ''.join([s, s])"},
            ),
        ),
    )
    v2 = guard.validate(AgentState(pending_plan=join_oom), AgentState())
    assert v2.valid is False
    assert any("FORBIDDEN_IN_LOOP_EXPONENTIAL_GROWTH" in e for e in v2.errors)

    # 3. Legitimate scalar append in loop must still pass
    legit_loop = AgentPlan(
        goal="Legit loop append",
        steps=(
            ToolCall(
                "python_exec",
                {"code": "res = []\nfor x in [1, 2, 3]:\n    res.append(x * 2)"},
            ),
        ),
    )
    assert guard.validate(AgentState(pending_plan=legit_loop), AgentState()).valid is True


def test_sql_allows_set_analyze_columns_and_optional_backslash_while_blocking_cartesian_explosion() -> None:
    strict_guard = SqlReadOnlyGuard(allowed_tables=frozenset({"users"}), max_tables=3)
    # Unquoted column names 'set' and 'analyze' in SELECT list must pass!
    ok_cols = AgentPlan(
        goal="Read columns named set and analyze",
        steps=(ToolCall("sql_query", {"query": "SELECT set, analyze FROM users WHERE id = 1;"}),),
    )
    assert strict_guard.check_plan(ok_cols) == []

    # Statement-level SET / ANALYZE / set_config() must still fail
    bad_stmt = AgentPlan(
        goal="Statement set",
        steps=(
            ToolCall("sql_query", {"query": "SET role admin;"}),
            ToolCall("sql_query", {"query": "SELECT set_config('a', 'b', false) FROM users;"}),
        ),
    )
    assert len(strict_guard.check_plan(bad_stmt)) == 2

    # Cartesian explosion > max_tables (3) must fail
    cartesian = AgentPlan(
        goal="Cartesian join",
        steps=(ToolCall("sql_query", {"query": "SELECT * FROM users, users, users, users;"}),),
    )
    assert any("FORBIDDEN_EXCESSIVE_TABLE_JOINS" in e for e in strict_guard.check_plan(cartesian))

    # Optional MySQL/Windows backslash escape mode
    mysql_guard = SqlReadOnlyGuard(allow_backslash_escapes=True)
    win_path = AgentPlan(
        goal="Windows path literal",
        steps=(ToolCall("sql_query", {"query": r"SELECT * FROM files WHERE path = 'C:\temp\log.txt';"}),),
    )
    assert mysql_guard.check_plan(win_path) == []


def test_subprocess_python_sandbox_isolates_execution_and_enforces_limits() -> None:
    sandbox = SubprocessPythonSandbox(timeout_seconds=2.0, max_memory_mb=128)
    ok_res = sandbox.execute_code("import math\nprint(int(math.sqrt(169)))")
    assert ok_res.success is True
    assert ok_res.stdout == "13"

    blocked_res = sandbox.execute_code("import os\nprint(os.getcwd())")
    assert blocked_res.success is False
    assert "FORBIDDEN_IMPORT" in blocked_res.stderr


def test_async_dispatch_and_multi_writer_o1_wal_and_plan_id_rollback(tmp_path: Path) -> None:
    # 1. Multi-writer WAL O(1) tail LSN tracking
    wal_path = tmp_path / "multi_writer.wal"
    w1 = WriteAheadLogSink(wal_path)
    w2 = WriteAheadLogSink(wal_path)
    assert w1.materialize_batch(["a"]) == 1
    assert w2.materialize_batch(["b"]) == 2
    assert w1.materialize_batch(["c"]) == 3
    assert len(w2.recover_batches()) == 3

    # 2. Async dispatch preserves ContextVar isolation without blocking event loop
    async def run_async() -> None:
        eng = SephiroticEngine[int, int](
            initial_state=0,
            jesed_mutate=lambda s, d: s + d,
            guevura_validate=lambda c, s: ValidationResult(True),
        )
        assert await eng.dispatch_async(7) is True
        assert eng.state == 7

    asyncio.run(run_async())

    # 3. Identical concurrent plans have distinct plan_ids so retracting one preserves the other
    class IdenticalPlanner:
        def propose(self, goal: str, state: AgentState, feedback: tuple[str, ...] = ()) -> AgentPlan:
            return AgentPlan(
                goal=goal,
                steps=(ToolCall("sql_query", {"query": "SELECT 1;"}),),
            )

    swarm = SwarmOrchestrator(
        planner=IdenticalPlanner(),
        guard=CompositeGuevuraGuard(rules=(ToolAllowlistGuard(frozenset({"sql_query"})), SqlReadOnlyGuard())),
    )
    assert swarm.execute_goal("same-goal") is True
    assert swarm.execute_goal("same-goal") is True
    assert len(swarm.state.approved_plans) == 2
    first_id = swarm.state.approved_plans[0].plan_id
    second_id = swarm.state.approved_plans[1].plan_id
    assert first_id != second_id
    assert swarm.rollback_plan(first_id) is True
    assert [p.plan_id for p in swarm.state.approved_plans] == [second_id]
