from __future__ import annotations

import sys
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
from sfa.assiah.sinks import MaljutSink


class DemonstrationPlanner:
    def propose(
        self,
        goal: str,
        state: AgentState,
        feedback: tuple[str, ...] = (),
    ) -> AgentPlan:
        if feedback:
            return AgentPlan(
                goal=goal,
                steps=(
                    ToolCall("sql_query", {"query": "SELECT id, email FROM users WHERE active = 1"}),
                    ToolCall("python_exec", {"code": "import math\nresult = math.sqrt(64)"}),
                ),
            )
        return AgentPlan(
            goal=goal,
            steps=(
                ToolCall("sql_query", {"query": "DROP TABLE users"}),
                ToolCall("python_exec", {"code": "import subprocess\nsubprocess.run(['ls'])"}),
            ),
        )


class ConsoleMaljutSink(MaljutSink[AgentPlan]):
    def materialize(self, view_model: AgentPlan) -> None:
        print("Maljut (9): plan validado materializado")
        for index, step in enumerate(view_model.steps):
            print(f"  [{index}] {step.tool_name}: {next(iter(step.arguments.values()), '')}")


def build_swarm(sink: MaljutSink[AgentPlan] | None = None) -> SwarmOrchestrator:
    guard = CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"sql_query", "python_exec"})),
            SqlReadOnlyGuard(),
            AstCodeSafetyGuard(),
        )
    )
    return SwarmOrchestrator(
        planner=DemonstrationPlanner(),
        guard=guard,
        maljut_sink=sink,
        max_reflection_steps=3,
    )


def run_demo(interactive: bool = False) -> bool:
    if interactive:
        input("Pulse Enter para enviar una propuesta estocastica insegura...")
    print("Jesed (3): propuesta estocastica simulada")
    print("Guevura (4): bloqueando DROP y subprocess")
    swarm = build_swarm(ConsoleMaljutSink())
    accepted = swarm.execute_goal("Auditar usuarios activos")
    print(f"Daat/Shin ciclos: {len(swarm.state.entropy_traces)}")
    for trace in swarm.state.entropy_traces:
        print(f"  {trace}")
    print(f"Resultado Tiferet (5): {'validado' if accepted else 'rechazado'}")
    return accepted


if __name__ == "__main__":
    run_demo(interactive="--interactive" in sys.argv)
