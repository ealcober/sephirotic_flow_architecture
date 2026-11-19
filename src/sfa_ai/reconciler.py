from __future__ import annotations

from dataclasses import replace
from sfa.assiah.sinks import MaljutSink
from sfa.yetzirah.engine import SephiroticEngine, get_daat_context
from sfa_ai.guardrails import CompositeGuevuraGuard
from sfa_ai.models import AgentPlan, AgentState, LLMPlanner

MAX_APPROVED_HISTORY = 256
MAX_ENTROPY_TRACES = 64


class AgentShinReconciler:
    """Operador Shin en Daat: asimila alucinaciones y guia la auto-correccion."""
    def __init__(self, planner: LLMPlanner) -> None:
        self._planner = planner

    def assimilate_entropy(
        self,
        candidate: AgentState,
        errors: list[str],
        attempt: int,
    ) -> AgentState:
        if candidate.pending_plan is None:
            return candidate

        goal = candidate.pending_plan.goal
        trace_entry = f"[Shin-Cycle {attempt}] {'; '.join(errors)}"
        updated_traces = (candidate.entropy_traces + (trace_entry,))[-MAX_ENTROPY_TRACES:]

        try:
            daat_ctx = get_daat_context()
            daat_ctx["shin_attempt"] = attempt
            daat_ctx["shin_last_errors"] = tuple(errors)
        except RuntimeError:
            pass

        revised_raw = self._planner.propose(
            goal=goal,
            state=candidate,
            feedback=tuple(errors),
        )
        revised_plan = AgentPlan(
            goal=revised_raw.goal,
            steps=revised_raw.steps,
            revision=attempt,
        )
        return AgentState(
            pending_plan=revised_plan,
            approved_plans=candidate.approved_plans,
            entropy_traces=updated_traces,
        )


def _record_approved_plan(state: AgentState) -> AgentState:
    if state.pending_plan is None:
        return state
    bounded_plans = (state.approved_plans + (state.pending_plan,))[-MAX_APPROVED_HISTORY:]
    return replace(
        state,
        approved_plans=bounded_plans,
    )


class SwarmOrchestrator:
    """Orquestador Sefirotico thread-safe para Enjambres Multi-Agente con Tool Calling seguro."""
    def __init__(
        self,
        planner: LLMPlanner,
        guard: CompositeGuevuraGuard,
        maljut_sink: MaljutSink[AgentPlan] | None = None,
        max_reflection_steps: int = 3,
    ) -> None:
        self._planner = planner
        self._maljut = maljut_sink
        self._engine = SephiroticEngine[AgentState, str](
            initial_state=AgentState(),
            jesed_mutate=self._jesed_propose,
            guevura_validate=guard.validate,
            shin_reconciler=AgentShinReconciler(planner),
            max_reconciliation_steps=max_reflection_steps,
            on_commit=_record_approved_plan,
            before_commit=self._materialize_before_commit,
        )

    def _materialize_before_commit(self, committed_state: AgentState) -> None:
        if self._maljut is not None and committed_state.pending_plan is not None:
            self._maljut.materialize(committed_state.pending_plan)

    @property
    def state(self) -> AgentState:
        return self._engine.state

    def _jesed_propose(self, state: AgentState, goal: str) -> AgentState:
        plan = self._planner.propose(goal=goal, state=state, feedback=())
        return AgentState(
            pending_plan=plan,
            approved_plans=state.approved_plans,
            entropy_traces=state.entropy_traces,
        )

    def execute_goal(self, goal: str, daat_context: dict[str, object] | None = None) -> bool:
        accepted, committed_state = self._engine.dispatch_result(
            goal, daat_context=daat_context
        )
        return accepted and committed_state.pending_plan is not None

    def rollback(self) -> bool:
        return self._engine.undo()
