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
    """Simula un agente incorregible para probar el limite acotado de Banach."""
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
