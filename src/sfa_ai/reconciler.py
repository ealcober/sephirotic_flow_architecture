from __future__ import annotations

import threading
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


def _merge_concurrent_agent_state(
    candidate: AgentState,
    current_state: AgentState,
    goal: str,
) -> AgentState | None:
    """Combina planes aprobados en paralelo sin descartar llamadas LLM ya validadas."""
    if candidate.pending_plan is None:
        return None
    merged_traces = (
        current_state.entropy_traces + candidate.entropy_traces
    )[-MAX_ENTROPY_TRACES:]
    return AgentState(
        pending_plan=candidate.pending_plan,
        approved_plans=current_state.approved_plans,
        entropy_traces=merged_traces,
    )


class SwarmOrchestrator:
    """Orquestador Sefirotico thread-safe para Enjambres Multi-Agente con Tool Calling seguro."""
    def __init__(
        self,
        planner: LLMPlanner,
        guard: CompositeGuevuraGuard,
        maljut_sink: MaljutSink[AgentPlan] | None = None,
        compensate_sink: MaljutSink[AgentPlan] | None = None,
        max_reflection_steps: int = 3,
    ) -> None:
        self._planner = planner
        self._maljut = maljut_sink
        self._compensate = compensate_sink
        self._maljut_lock = threading.RLock()
        self._engine = SephiroticEngine[AgentState, str](
            initial_state=AgentState(),
            jesed_mutate=self._jesed_propose,
            guevura_validate=guard.validate,
            shin_reconciler=AgentShinReconciler(planner),
            max_reconciliation_steps=max_reflection_steps,
            on_commit=_record_approved_plan,
            on_undo=self._compensate_on_undo,
            merge_on_conflict=_merge_concurrent_agent_state,
        )

    def _compensate_on_undo(self, _previous_state: AgentState) -> None:
        reverted_plan = self._engine.state.pending_plan
        if self._compensate is not None and reverted_plan is not None:
            with self._maljut_lock:
                self._compensate.materialize(reverted_plan)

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
        outcome = self._engine.dispatch_outcome(goal, daat_context=daat_context)
        if not outcome.accepted or outcome.state.pending_plan is None:
            return False

        if self._maljut is not None:
            with self._maljut_lock:
                try:
                    self._maljut.materialize(outcome.state.pending_plan)
                except BaseException:
                    self._engine.abort_unmaterialized_commit(outcome.state)
                    if self._compensate is not None:
                        self._compensate.materialize(outcome.state.pending_plan)
                    raise
        return True

    def rollback(self) -> bool:
        with self._maljut_lock:
            return self._engine.undo()
