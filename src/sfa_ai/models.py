from __future__ import annotations
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Protocol
from sfa.atziluth.axioms import LoopStatus, SephirotNode, StructuredDefect


@dataclass(frozen=True, slots=True)
class ToolCall:
    """Invocacion atomica propuesta por Jesed antes de cruzar Guevura."""
    tool_name: str
    arguments: Mapping[str, object]
    reasoning: str = ""

    def __post_init__(self) -> None:
        # Lo que Guevura valida es lo que se ejecuta: los argumentos quedan de solo lectura sobre
        # una copia. La congelacion es superficial: un valor anidado mutable sigue siendolo.
        object.__setattr__(self, "arguments", MappingProxyType(dict(self.arguments)))


@dataclass(frozen=True, slots=True)
class AgentPlan:
    """Plan estructurado generado por el modulo estocastico (LLM)."""
    goal: str
    steps: tuple[ToolCall, ...]
    revision: int = 0
    plan_id: str = field(default_factory=lambda: uuid.uuid4().hex)


@dataclass(frozen=True, slots=True)
class AgentState:
    """Conciencia Sintetica Consolidada en Tiferet."""
    pending_plan: AgentPlan | None = None
    approved_plans: tuple[AgentPlan, ...] = ()
    entropy_traces: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ArtifactRef:
    """Referencia a un artefacto: el estado guarda identidad, version y hash, no el contenido."""
    artifact_id: str
    version: int
    content_hash: str


@dataclass(frozen=True, slots=True)
class HarnessRunState:
    """Estado de una corrida fuera de la transcripcion: lo que el siguiente paso necesita."""
    run_id: str
    contract_hash: str
    phase: str
    status: LoopStatus
    artifacts: tuple[ArtifactRef, ...] = ()
    unresolved_defects: tuple[StructuredDefect, ...] = ()
    tool_calls_used: int = 0
    attempts_remaining: int = 0


class HarnessRunStateRota:
    """RotaPath Tiferet -> Hod: checkpoint JSON determinista de una corrida, para reanudarla."""

    @property
    def path_id(self) -> int:
        return 8

    @property
    def origin(self) -> SephirotNode:
        return SephirotNode.TIFERET

    @property
    def target(self) -> SephirotNode:
        return SephirotNode.HOD

    def forward(self, data: HarnessRunState) -> str:
        return json.dumps(
            {
                "run_id": data.run_id,
                "contract_hash": data.contract_hash,
                "phase": data.phase,
                "status": str(data.status),
                "artifacts": [[a.artifact_id, a.version, a.content_hash] for a in data.artifacts],
                "unresolved_defects": [
                    [d.code, d.locator, d.remediation, d.is_blocking] for d in data.unresolved_defects
                ],
                "tool_calls_used": data.tool_calls_used,
                "attempts_remaining": data.attempts_remaining,
            },
            sort_keys=True,
            ensure_ascii=False,
        )

    def backward(self, data: str) -> HarnessRunState:
        raw = json.loads(data)
        return HarnessRunState(
            run_id=str(raw["run_id"]),
            contract_hash=str(raw["contract_hash"]),
            phase=str(raw["phase"]),
            status=LoopStatus(raw["status"]),
            artifacts=tuple(ArtifactRef(str(a), int(v), str(h)) for a, v, h in raw["artifacts"]),
            unresolved_defects=tuple(
                StructuredDefect(str(c), str(loc), str(r), bool(b)) for c, loc, r, b in raw["unresolved_defects"]
            ),
            tool_calls_used=int(raw["tool_calls_used"]),
            attempts_remaining=int(raw["attempts_remaining"]),
        )


class LLMPlanner(Protocol):
    """Contrato estructural para cualquier agente generativo en Jesed."""
    def propose(
        self,
        goal: str,
        state: AgentState,
        feedback: tuple[str, ...] = (),
    ) -> AgentPlan: ...
