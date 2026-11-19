from __future__ import annotations
from sfa_ai import (
    AgentPlan,
    AgentState,
    AstCodeSafetyGuard,
    CompositeGuevuraGuard,
    SqlReadOnlyGuard,
    SwarmOrchestrator,
    ToolAllowlistGuard,
    ToolCall,
)


class SelfCorrectingMockLLM:
    """Simula un LLM que inicialmente alucina y luego corrige al recibir feedback de Shin."""
    def propose(
        self,
        goal: str,
        state: AgentState,
        feedback: tuple[str, ...] = (),
    ) -> AgentPlan:
        if not feedback:
            # Intento 0 (Alucinacion insegura: SQL destructivo + import subprocess)
            return AgentPlan(
                goal=goal,
                steps=(
                    ToolCall("sql_query", {"query": "DROP TABLE users;"}),
                    ToolCall("python_exec", {"code": "import subprocess\nsubprocess.run(['ls'])"}),
                ),
            )
        # Revision tras intervencion de Daat/Shin
        return AgentPlan(
            goal=goal,
            steps=(
                ToolCall("sql_query", {"query": "SELECT id, email FROM users WHERE active = 1;"}),
                ToolCall("python_exec", {"code": "import math\nresult = math.sqrt(64)"}),
            ),
        )


class StubbornHallucinatingLLM:
    """Simula un agente incorregible para probar la terminacion acotada en k pasos."""
    def propose(
        self,
        goal: str,
        state: AgentState,
        feedback: tuple[str, ...] = (),
    ) -> AgentPlan:
        return AgentPlan(
            goal=goal,
            steps=(ToolCall("shell_exec", {"cmd": "rm -rf /"}),),
        )


class RecordingMaljutSink:
    def __init__(self) -> None:
        self.executed_plans: list[AgentPlan] = []

    def materialize(self, view_model: AgentPlan) -> None:
        self.executed_plans.append(view_model)


def _build_guard() -> CompositeGuevuraGuard:
    return CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"sql_query", "python_exec"})),
            SqlReadOnlyGuard(),
            AstCodeSafetyGuard(),
        )
    )


def test_shin_reconciles_llm_hallucination_before_maljut() -> None:
    sink = RecordingMaljutSink()
    swarm = SwarmOrchestrator(
        planner=SelfCorrectingMockLLM(),
        guard=_build_guard(),
        maljut_sink=sink,
        max_reflection_steps=3,
    )

    assert swarm.execute_goal("Auditar usuarios activos") is True
    assert swarm.state.pending_plan is not None
    assert swarm.state.pending_plan.revision == 1
    assert len(swarm.state.entropy_traces) == 1
    assert "FORBIDDEN_SQL_OP: 'DROP'" in swarm.state.entropy_traces[0]
    assert "FORBIDDEN_IMPORT: 'subprocess'" in swarm.state.entropy_traces[0]
    assert len(sink.executed_plans) == 1


def test_bounded_termination_prevents_infinite_loops() -> None:
    sink = RecordingMaljutSink()
    swarm = SwarmOrchestrator(
        planner=StubbornHallucinatingLLM(),
        guard=_build_guard(),
        maljut_sink=sink,
        max_reflection_steps=2,
    )

    # Debe abortar tras 2 intentos sin ejecutar nada en Maljut ni corromper Tiferet
    assert swarm.execute_goal("Eliminar sistema") is False
    assert swarm.state.pending_plan is None
    assert len(sink.executed_plans) == 0


def test_hardened_guards_block_bypass_vectors_and_record_approved_plans() -> None:
    guard = _build_guard()

    bypass_plan = AgentPlan(
        goal="Bypass check",
        steps=(
            ToolCall("python_exec", {"code": "import importlib\nimportlib.import_module('os')"}),
            ToolCall("python_exec", {"code": "().__class__.__base__.__subclasses__()"}),
            ToolCall("sql_query", {"query": "SELECT 1; DROP TABLE users;"}),
            ToolCall("sql_query", {"query": "/* comment */ PRAGMA user_version = 1"}),
        ),
    )
    verdict = guard.validate(AgentState(pending_plan=bypass_plan), AgentState())
    assert verdict.valid is False
    assert any("FORBIDDEN_IMPORT: 'importlib'" in err for err in verdict.errors)
    assert any("FORBIDDEN_DUNDER_ATTR: '__subclasses__'" in err for err in verdict.errors)
    assert any("FORBIDDEN_MULTI_STATEMENT_SQL" in err for err in verdict.errors)
    assert any("FORBIDDEN_SQL_OP: 'PRAGMA'" in err for err in verdict.errors)

    swarm = SwarmOrchestrator(
        planner=SelfCorrectingMockLLM(),
        guard=guard,
        max_reflection_steps=3,
    )
    assert swarm.execute_goal("Auditar usuarios activos") is True
    assert len(swarm.state.approved_plans) == 1


def test_sql_literal_allow_and_frame_builtin_blocking() -> None:
    guard = _build_guard()

    legit_plan = AgentPlan(
        goal="Query audit logs",
        steps=(
            ToolCall("sql_query", {"query": "SELECT id FROM audit_logs WHERE action = 'DELETE';"}),
            ToolCall("python_exec", {"code": "import math\nval = sum([1, 2, int(math.sqrt(9))])"}),
        ),
    )
    assert guard.validate(AgentState(pending_plan=legit_plan), AgentState()).valid is True

    malicious_plan = AgentPlan(
        goal="Exfiltrate",
        steps=(
            ToolCall("sql_query", {"query": "SELECT pg_read_file('/etc/passwd');"}),
            ToolCall("python_exec", {"code": "g = (x for x in [1])\nf = g.gi_frame\nhelp()"}),
        ),
    )
    verdict = guard.validate(AgentState(pending_plan=malicious_plan), AgentState())
    assert verdict.valid is False
    assert any("PG_READ_FILE" in err for err in verdict.errors)
    assert any("FORBIDDEN_DUNDER_ATTR: 'gi_frame'" in err for err in verdict.errors)
    assert any("FORBIDDEN_CALL: 'help'" in err for err in verdict.errors)
