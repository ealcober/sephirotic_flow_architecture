from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from sfa.assiah.sinks import MaljutSink, WriteAheadLogSink
from sfa_ai.guardrails import CompositeGuevuraGuard, ToolAllowlistGuard
from sfa_ai.models import AgentPlan, AgentState, LLMPlanner, ToolCall
from sfa_ai.reconciler import SwarmOrchestrator


class DoubleEntryPlanRule:
    """Regla simbolica de dominio en Guevura: exige partida doble cuadrada (debe + haber == 0)."""

    def check_plan(self, plan: AgentPlan) -> list[str]:
        errors: list[str] = []
        total_balance = 0
        tx_ids: set[str] = set()

        for idx, step in enumerate(plan.steps):
            if step.tool_name != "post_ledger_entry":
                continue
            tx_id = str(step.arguments.get("transaction_id", "")).strip()
            account = str(step.arguments.get("account", "")).strip()
            raw_amount = step.arguments.get("amount", "")

            if not tx_id or not account:
                errors.append(f"STEP[{idx}] MISSING_LEDGER_FIELDS")
                continue
            tx_ids.add(tx_id)
            if isinstance(raw_amount, bool):
                errors.append(f"STEP[{idx}] INVALID_AMOUNT: {raw_amount!r}")
                continue
            try:
                amount = int(str(raw_amount))
            except ValueError:
                errors.append(f"STEP[{idx}] INVALID_AMOUNT: {raw_amount!r}")
                continue
            if amount == 0:
                errors.append(f"STEP[{idx}] ZERO_AMOUNT_ENTRY")
            total_balance += amount

        if len(tx_ids) > 1:
            errors.append("MULTIPLE_TRANSACTION_IDS_IN_ATOMIC_BATCH")
        if total_balance != 0:
            errors.append(f"UNBALANCED_DOUBLE_ENTRY: suma={total_balance} (debe ser 0)")
        return errors


class MockAccountingPlanner:
    """Simula un agente contable que inicialmente olvida la contrapartida y luego la cuadra."""

    def propose(
        self,
        goal: str,
        state: AgentState,
        feedback: tuple[str, ...] = (),
    ) -> AgentPlan:
        if not feedback:
            return AgentPlan(
                goal=goal,
                steps=(
                    ToolCall(
                        "post_ledger_entry",
                        {
                            "transaction_id": "tx-2026-01",
                            "account": "accounts_receivable",
                            "amount": "500",
                        },
                        "Registrar cobro pendiente de factura",
                    ),
                ),
            )
        return AgentPlan(
            goal=goal,
            steps=(
                ToolCall(
                    "post_ledger_entry",
                    {
                        "transaction_id": "tx-2026-01",
                        "account": "accounts_receivable",
                        "amount": "500",
                    },
                    "Cargo en cuentas por cobrar",
                ),
                ToolCall(
                    "post_ledger_entry",
                    {
                        "transaction_id": "tx-2026-01",
                        "account": "consulting_revenue",
                        "amount": "-500",
                    },
                    "Abono en ingresos por consultoria",
                ),
            ),
        )


class WalLedgerPlanSink(MaljutSink[AgentPlan]):
    """Adaptador fisico en Maljut (9): persiste cada asiento aprobado en el WAL con fsync."""

    def __init__(self, wal_path: Path) -> None:
        self._wal = WriteAheadLogSink(wal_path)
        self.persisted_count = 0

    def materialize(self, view_model: AgentPlan) -> None:
        batch = [
            json.dumps(
                {
                    "transaction_id": str(step.arguments["transaction_id"]),
                    "account": str(step.arguments["account"]),
                    "amount": int(str(step.arguments["amount"])),
                    "reasoning": step.reasoning,
                },
                sort_keys=True,
            )
            for step in view_model.steps
        ]
        self._wal.materialize_batch(batch)
        self.persisted_count += len(batch)


@dataclass(frozen=True, slots=True)
class HybridPipelineResult:
    accepted: bool
    shin_cycles: int
    persisted_entries: int
    balances: dict[str, int]


def run_hybrid_pipeline(
    wal_path: Path,
    mode: Literal["mock", "openai", "ollama"] = "mock",
) -> HybridPipelineResult:
    planner: LLMPlanner
    if mode == "openai":
        from sfa_ai.adapters import LLMConfig, OpenAICompatiblePlanner

        planner = OpenAICompatiblePlanner(
            config=LLMConfig(
                model="gpt-6.1-sol",
                reasoning_effort="low",
                system_prompt=(
                    "Eres un agente contable en Jesed (SFA). Usa la herramienta "
                    "'post_ledger_entry' con argumentos {'transaction_id': 'tx-2026-01', "
                    "'account': '<cuenta>', 'amount': '<entero>'}. La suma de 'amount' "
                    "debe ser exactamente 0. Responde UNICAMENTE con JSON valido "
                    'con este esquema exacto: {"steps": [{"tool_name": "post_ledger_entry", '
                    '"arguments": {"transaction_id": "tx-2026-01", "account": "<cuenta>", '
                    '"amount": "<entero>"}, "reasoning": "<motivo>"}]}.'
                ),
            )
        )
    elif mode == "ollama":
        from sfa_ai.adapters import build_local_ollama_planner

        planner = build_local_ollama_planner()
    else:
        planner = MockAccountingPlanner()

    guard = CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"post_ledger_entry"})),
            DoubleEntryPlanRule(),
        )
    )
    sink = WalLedgerPlanSink(wal_path)
    swarm = SwarmOrchestrator(
        planner=planner,
        guard=guard,
        maljut_sink=sink,
        max_reflection_steps=3,
    )

    accepted = swarm.execute_goal("Contabilizar factura de consultoria por 500 EUR")

    balances: dict[str, int] = {}
    if wal_path.exists():
        for line in WriteAheadLogSink(wal_path).recover_records():
            item = json.loads(line)
            acct = str(item["account"])
            balances[acct] = balances.get(acct, 0) + int(item["amount"])

    print(f"Tiferet (5) Aprobado      : {accepted}")
    print(f"Daat/Shin Reconciliaciones: {len(swarm.state.entropy_traces)}")
    print(f"Maljut (9) Asientos WAL   : {sink.persisted_count}")
    print(f"Yesod (8) Balances        : {balances}")
    return HybridPipelineResult(
        accepted=accepted,
        shin_cycles=len(swarm.state.entropy_traces),
        persisted_entries=sink.persisted_count,
        balances=balances,
    )


if __name__ == "__main__":
    selected_mode: Literal["mock", "openai", "ollama"] = "mock"
    if "--live" in sys.argv or os.environ.get("SFA_LLM_MODE") == "openai":
        selected_mode = "openai"
    elif "--ollama" in sys.argv or os.environ.get("SFA_LLM_MODE") == "ollama":
        selected_mode = "ollama"
    with tempfile.TemporaryDirectory() as tmp:
        run_hybrid_pipeline(Path(tmp) / "ai_ledger.wal", mode=selected_mode)
