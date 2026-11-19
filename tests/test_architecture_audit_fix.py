from __future__ import annotations

from pathlib import Path
from sfa_ai.models import AgentPlan, AgentState, ToolCall
from sfa_ai.guardrails import AstCodeSafetyGuard, SqlReadOnlyGuard, ToolAllowlistGuard, CompositeGuevuraGuard

def test_blocks_indirect_calls_unbounded_level1_loops_and_sql_subqueries() -> None:
    guard = CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"python_exec", "sql_query"})),
            AstCodeSafetyGuard(),
            SqlReadOnlyGuard(allowed_tables=frozenset({"users"})),
        )
    )
    bad = AgentPlan(
        goal="Latest audit vectors: indirect calls, loop growth, and subqueries",
        steps=(
            ToolCall("python_exec", {"code": "def f(): return f()\nfuncs = [f]\nfuncs[0]()"}),
            ToolCall("python_exec", {"code": "x = 1000\nfor _ in range(10000):\n    x = x * 1000"}),
            ToolCall("sql_query", {"query": "SELECT * FROM (SELECT * FROM secret_keys) AS sub;"}),
        ),
    )
    verdict = guard.validate(AgentState(pending_plan=bad), AgentState())
    assert verdict.valid is False
    assert any("FORBIDDEN_DYNAMIC_CALL" in e or "FORBIDDEN_INDIRECT_CALL" in e for e in verdict.errors)
    assert any("FORBIDDEN_IN_LOOP_EXPONENTIAL_GROWTH" in e for e in verdict.errors)
    assert any("FORBIDDEN_SQL_TABLE" in e or "UNCLOSED" in e or "COMPLEX" in e or "EMPTY" in e for e in verdict.errors)
