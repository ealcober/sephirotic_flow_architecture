from __future__ import annotations

import tempfile
from collections.abc import Mapping
from pathlib import Path

from sfa.assiah.sinks import WriteAheadLogSink
from sfa.atziluth.axioms import LoopStatus
from sfa.briah.contracts import RunContract
from sfa_ai import (
    AgentPlan,
    AgentState,
    HarnessPolicyGate,
    HarnessRunState,
    HarnessRunStateRota,
    SwarmOrchestrator,
    ToolCall,
    ToolFailure,
    ToolSpec,
)

CORPUS: Mapping[str, str] = {"wal": "Un WAL con fsync conserva los registros confirmados tras una caida."}

# Triada superior: el objetivo, la unica herramienta, la unica fuente y los presupuestos.
CONTRACT = RunContract(
    task_id="harness-demo",
    allowed_tools=frozenset({"search"}),
    allowed_sources=frozenset({"corpus"}),
    max_attempts=2,
    max_tool_calls=2,
    goal="Responder citando solo el corpus aprobado.",
)


class ScriptedPlanner:
    """Planificador determinista: propone siempre el mismo plan de un paso."""

    def __init__(self, source: str) -> None:
        self._source = source

    def propose(self, goal: str, state: AgentState, feedback: tuple[str, ...] = ()) -> AgentPlan:
        step = ToolCall("search", {"query": "wal", "source": self._source}, "FINAL: respuesta con su cita")
        return AgentPlan(goal, (step,))


def run_once(run_id: str, source: str, wal_path: Path, handled: list[str]) -> HarnessRunState:
    """Una corrida: Guevura aprueba el plan, la puerta decide en Maljut y el estado va al WAL."""

    def search(args: Mapping[str, object]) -> str:
        handled.append(str(args["source"]))
        return CORPUS[str(args["query"])]

    gate = HarnessPolicyGate(CONTRACT, [ToolSpec("search", search, frozenset({"query"}), "source")])
    failures: list[ToolFailure] = []

    def executor(call: ToolCall) -> str | ToolFailure:
        result = gate.invoke(call)
        if isinstance(result, ToolFailure):
            failures.append(result)
        return result

    swarm = SwarmOrchestrator.from_contract(CONTRACT, ScriptedPlanner(source))
    converged, observations = swarm.execute_with_observation(
        CONTRACT.goal, executor, max_observation_turns=CONTRACT.max_attempts
    )
    state = HarnessRunState(
        run_id=run_id,
        contract_hash=CONTRACT.contract_hash(),
        phase="search",
        status=LoopStatus.ACCEPTED if converged else LoopStatus.BLOCKED,
        unresolved_defects=tuple(f.to_defect(f"search:{source}") for f in failures),
        tool_calls_used=gate.tool_calls_used,
        attempts_remaining=CONTRACT.max_attempts - len(observations),  # un turno por observacion
    )
    # El estado de la corrida vive fuera de la transcripcion: se guarda por Hod en el WAL.
    WriteAheadLogSink(wal_path).materialize(HarnessRunStateRota().forward(state))
    print(f"{run_id}: fuente={source!r} converge={converged} llamadas={gate.tool_calls_used} observacion={observations[-1][:80]}")
    return state


def run_demo(wal_path: Path) -> tuple[list[HarnessRunState], list[HarnessRunState], list[str]]:
    handled: list[str] = []
    saved = [
        run_once("run-1", "web", wal_path, handled),  # fuente fuera del contrato: la puerta la deniega
        run_once("run-2", "corpus", wal_path, handled),  # fuente aprobada: converge
    ]
    rota = HarnessRunStateRota()
    resumed = [rota.backward(record) for record in WriteAheadLogSink(wal_path).recover_records()]
    for state in resumed:
        print(f"WAL {state.run_id}: estado={state.status} defectos={[d.code for d in state.unresolved_defects]}")
    return saved, resumed, handled


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run_demo(Path(tmp) / "runs.wal")
