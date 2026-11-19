from __future__ import annotations

import asyncio
import threading
from dataclasses import replace
from typing import Callable
from sfa.assiah.sinks import MaljutSink
from sfa.yetzirah.engine import SephiroticEngine, get_daat_context
from sfa_ai.guardrails import CompositeGuevuraGuard
from sfa_ai.models import AgentPlan, AgentState, LLMPlanner, ToolCall

MAX_APPROVED_HISTORY = 256
MAX_ENTROPY_TRACES = 64

ToolExecutor = Callable[[ToolCall], str]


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
    """Orquestador Sefirotico thread-safe y async-ready para Enjambres Multi-Agente."""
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

    @staticmethod
    def _retract_plan_by_id(target_plan_id: str) -> Callable[[AgentState], AgentState]:
        def _strip(st: AgentState) -> AgentState:
            filtered = tuple(p for p in st.approved_plans if p.plan_id != target_plan_id)
            new_pending = (
                None
                if (st.pending_plan is not None and st.pending_plan.plan_id == target_plan_id)
                else st.pending_plan
            )
            return replace(st, pending_plan=new_pending, approved_plans=filtered)

        return _strip

    def execute_goal(self, goal: str, daat_context: dict[str, object] | None = None) -> bool:
        outcome = self._engine.dispatch_outcome(goal, daat_context=daat_context)
        if not outcome.accepted or outcome.state.pending_plan is None:
            return False

        approved_plan = outcome.state.pending_plan
        if self._maljut is not None:
            try:
                self._maljut.materialize(approved_plan)
            except BaseException:
                with self._maljut_lock:
                    self._engine.abort_unmaterialized_commit(
                        outcome.state,
                        reconcile_concurrent=self._retract_plan_by_id(approved_plan.plan_id),
                    )
                    if self._compensate is not None:
                        self._compensate.materialize(approved_plan)
                raise
        return True

    async def execute_goal_async(
        self,
        goal: str,
        daat_context: dict[str, object] | None = None,
    ) -> bool:
        """Version asincrona no bloqueante para event loops asyncio."""
        return await asyncio.to_thread(self.execute_goal, goal, daat_context=daat_context)

    def execute_with_observation(
        self,
        goal: str,
        tool_executor: ToolExecutor,
        max_observation_turns: int = 3,
        daat_context: dict[str, object] | None = None,
    ) -> tuple[bool, tuple[str, ...]]:
        """Bucle ReAct acotado: cada paso aprobado en Guevura se ejecuta y su salida retroalimenta Jesed."""
        observations: list[str] = []
        for turn in range(1, max_observation_turns + 1):
            turn_goal = (
                goal
                if not observations
                else f"{goal}\nOBSERVACIONES_PREVIAS:\n" + "\n".join(observations)
            )
            outcome = self._engine.dispatch_outcome(turn_goal, daat_context=daat_context)
            if not outcome.accepted or outcome.state.pending_plan is None:
                return False, tuple(observations)

            plan = outcome.state.pending_plan
            if self._maljut is not None:
                try:
                    self._maljut.materialize(plan)
                except BaseException:
                    with self._maljut_lock:
                        self._engine.abort_unmaterialized_commit(
                            outcome.state,
                            reconcile_concurrent=self._retract_plan_by_id(plan.plan_id),
                        )
                    raise

            for step in plan.steps:
                obs = tool_executor(step)
                observations.append(f"[Turn {turn} | {step.tool_name}] {obs}")

            if len(plan.steps) == 1 and plan.steps[0].reasoning.startswith("FINAL"):
                return True, tuple(observations)

        return True, tuple(observations)

    def rollback_plan(self, plan_id: str) -> bool:
        """Revierte un plan especifico por su plan_id unico sin afectar commits concurrentes."""
        with self._maljut_lock:
            current = self._engine.state
            target = next((p for p in current.approved_plans if p.plan_id == plan_id), None)
            if target is None:
                return False
            retracted = self._engine.abort_unmaterialized_commit(
                expected_state=AgentState(),
                reconcile_concurrent=self._retract_plan_by_id(plan_id),
            )
            if retracted and self._compensate is not None:
                self._compensate.materialize(target)
            return retracted

    def rollback(self) -> bool:
        with self._maljut_lock:
            return self._engine.undo()
