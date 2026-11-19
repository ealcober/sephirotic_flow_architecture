from __future__ import annotations
from sfa.assiah.sinks import MaljutSink
from sfa.yetzirah.engine import SephiroticEngine, get_daat_context
from sfa_ai.guardrails import CompositeGuevuraGuard
from sfa_ai.models import AgentPlan, AgentState, LLMPlanner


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
        updated_traces = candidate.entropy_traces + (trace_entry,)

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


class SwarmOrchestrator:
    """Orquestador Sefirotico para Enjambres Multi-Agente con Tool Calling seguro."""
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
        )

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
        accepted = self._engine.dispatch(goal, daat_context=daat_context)
        if not accepted or self._engine.state.pending_plan is None:
            return False
            
        # Registrar plan aprobado en el estado
        approved_plan = self._engine.state.pending_plan
        new_approved_list = self._engine.state.approved_plans + (approved_plan,)
        
        # Inyectar sin mutar (simulando setter o pasando el estado reconstruido si es inmutable)
        # Ojo: si AgentState es @dataclass(frozen=True), debes usar replace.
        # Si usas frozen=True en models.py:
        from dataclasses import replace
        self._engine._tiferet_state = replace(
            self._engine.state,
            approved_plans=new_approved_list,
            pending_plan=None  # Limpiar despues de ejecutar
        )
        
        if self._maljut is not None:
            self._maljut.materialize(approved_plan)
        return True

    def rollback(self) -> bool:
        return self._engine.undo()
