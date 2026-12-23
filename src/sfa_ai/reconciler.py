from __future__ import annotations

import asyncio
import threading
from dataclasses import replace
from typing import Callable
from sfa.assiah.sinks import MaljutSink
from sfa.briah.contracts import RunContract
from sfa.yetzirah.engine import SephiroticEngine, get_daat_context
from sfa_ai.guardrails import CompositeGuevuraGuard, PlanRule
from sfa_ai.harness import ToolFailure, render_untrusted_observations
from sfa_ai.models import AgentPlan, AgentState, LLMPlanner, ToolCall

MAX_APPROVED_HISTORY = 256
MAX_ENTROPY_TRACES = 64

# Un ejecutor devuelve la salida de la herramienta o un fallo estructurado (`gate.invoke`).
ToolExecutor = Callable[[ToolCall], str | ToolFailure]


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
        stall_patience: int | None = None,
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
            stall_patience=stall_patience,
        )

    @classmethod
    def from_contract(
        cls,
        contract: RunContract,
        planner: LLMPlanner,
        extra_rules: tuple[PlanRule, ...] = (),
        maljut_sink: MaljutSink[AgentPlan] | None = None,
        compensate_sink: MaljutSink[AgentPlan] | None = None,
    ) -> SwarmOrchestrator:
        """El contrato gobierna el enjambre: sus herramientas en Guevura y su presupuesto en el bucle."""
        return cls(
            planner=planner,
            guard=CompositeGuevuraGuard.from_contract(contract, extra_rules),
            maljut_sink=maljut_sink,
            compensate_sink=compensate_sink,
            max_reflection_steps=contract.max_attempts,
            stall_patience=1,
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

    def _materialize_candidate(self, committed_state: AgentState) -> None:
        if self._maljut is not None and committed_state.pending_plan is not None:
            try:
                self._maljut.materialize(committed_state.pending_plan)
            except BaseException as exc:
                if self._compensate is not None:
                    try:
                        self._compensate.materialize(committed_state.pending_plan)
                    except Exception as comp:
                        # El error que se propaga es el de Maljut; el de la compensacion va en una nota.
                        exc.add_note(f"compensation failed: {comp!r}")
                raise

    def execute_goal(self, goal: str, daat_context: dict[str, object] | None = None) -> bool:
        outcome = self._engine.dispatch_outcome(
            goal,
            daat_context=daat_context,
            external_materialize=self._materialize_candidate if self._maljut is not None else None,
        )
        return outcome.accepted and outcome.state.pending_plan is not None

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
        """Bucle ReAct acotado: cada paso aprobado en Guevura se ejecuta y su salida retroalimenta Jesed.

        Devuelve True solo cuando un paso unico marca `FINAL` y su herramienta no fallo; al agotar los
        turnos devuelve False. Un `ToolFailure` no recuperable termina el bucle en ese momento.
        """
        observations: list[str] = []
        for turn in range(1, max_observation_turns + 1):
            # Maljut -> Keter: las observaciones vuelven como datos en un sobre JSON de una linea.
            turn_goal = (
                goal
                if not observations
                else f"{goal}\n{render_untrusted_observations(observations)}"
            )
            outcome = self._engine.dispatch_outcome(
                turn_goal,
                daat_context=daat_context,
                external_materialize=(self._materialize_candidate if self._maljut is not None else None),
            )
            if not outcome.accepted or outcome.state.pending_plan is None:
                return False, tuple(observations)

            plan = outcome.state.pending_plan

            failed = False
            for step in plan.steps:
                obs = tool_executor(step)
                if isinstance(obs, ToolFailure):
                    failed = True
                    observations.append(f"[Turn {turn} | {step.tool_name}] {obs.as_observation()}")
                    if not obs.recoverable:
                        # Reintentar no lo arregla: el bucle termina sin converger.
                        return False, tuple(observations)
                    continue
                observations.append(f"[Turn {turn} | {step.tool_name}] {obs}")

            # Un turno con algun fallo de herramienta no converge, aunque su plan sea FINAL.
            if not failed and len(plan.steps) == 1 and plan.steps[0].reasoning.startswith("FINAL"):
                return True, tuple(observations)

        return False, tuple(observations)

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
