from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ToolCall:
    """Invocacion atomica propuesta por Jesed antes de cruzar Guevura."""
    tool_name: str
    arguments: dict[str, object]
    reasoning: str = ""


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


class LLMPlanner(Protocol):
    """Contrato estructural para cualquier agente generativo en Jesed."""
    def propose(
        self,
        goal: str,
        state: AgentState,
        feedback: tuple[str, ...] = (),
    ) -> AgentPlan: ...
