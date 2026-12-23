from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

from sfa.assiah.sinks import WriteAheadLogSink
from sfa.atziluth.axioms import SephirotNode
from sfa.briah.contracts import ValidationResult
from sfa.yetzirah.engine import SephiroticEngine


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    account: str
    amount: int
    transaction_id: str


@dataclass(frozen=True, slots=True)
class LedgerState:
    entries: tuple[LedgerEntry, ...] = ()


@dataclass(frozen=True, slots=True)
class LedgerIntent:
    entries: tuple[LedgerEntry, ...]
    operation: str


@dataclass(frozen=True, slots=True)
class YesodView:
    balances: tuple[tuple[str, int], ...]
    total: int


class LedgerRota:
    """Par inverso ROTA (Tiferet <-> Yesod) para serializacion del libro mayor."""
    @property
    def path_id(self) -> int:
        return 9

    @property
    def origin(self) -> SephirotNode:
        return SephirotNode.TIFERET

    @property
    def target(self) -> SephirotNode:
        return SephirotNode.YESOD

    def forward(self, data: LedgerState) -> str:
        return json.dumps(
            [[e.transaction_id, e.account, e.amount] for e in data.entries],
            separators=(",", ":"),
        )

    def backward(self, data: str) -> LedgerState:
        if not data:
            return LedgerState()
        raw_items = json.loads(data)
        entries = tuple(
            LedgerEntry(str(account), int(amount), str(tx_id))
            for tx_id, account, amount in raw_items
        )
        return LedgerState(entries)


def ledger_mutate(state: LedgerState, intent: LedgerIntent) -> LedgerState:
    if intent.operation == "apply":
        return LedgerState(state.entries + intent.entries)
    if intent.operation == "revert":
        target_ids = {entry.transaction_id for entry in intent.entries}
        entries = tuple(
            entry for entry in state.entries if entry.transaction_id not in target_ids
        )
        return LedgerState(entries)
    return state


def ledger_validate(candidate: LedgerState, current: LedgerState) -> ValidationResult:
    balances: dict[str, int] = {}
    for entry in candidate.entries:
        balances[entry.account] = balances.get(entry.account, 0) + entry.amount
    if balances and sum(balances.values()) != 0:
        return ValidationResult(False, ("NON_ZERO_LEDGER_BALANCE",))
    return ValidationResult(True)


def project_yesod(state: LedgerState) -> YesodView:
    balances: dict[str, int] = {}
    for entry in state.entries:
        balances[entry.account] = balances.get(entry.account, 0) + entry.amount
    ordered = tuple(sorted(balances.items()))
    return YesodView(ordered, sum(balances.values()))


def serialize(entry: LedgerEntry) -> str:
    return json.dumps(
        {"transaction_id": entry.transaction_id, "account": entry.account, "amount": entry.amount},
        sort_keys=True,
    )


def replay(path: Path) -> LedgerState:
    entries: list[LedgerEntry] = []
    if not path.exists():
        return LedgerState()
    for line in WriteAheadLogSink(path).recover_records():
        raw = json.loads(line)
        entries.append(
            LedgerEntry(
                account=str(raw["account"]),
                amount=int(raw["amount"]),
                transaction_id=str(raw["transaction_id"]),
            )
        )
    return LedgerState(tuple(entries))


def run_demo(log_path: Path) -> tuple[LedgerState, YesodView]:
    wal = WriteAheadLogSink(log_path)
    initial = replay(log_path)

    def append_delta_wal(target_state: LedgerState) -> None:
        committed_count = len(engine.state.entries)
        delta_entries = target_state.entries[committed_count:]
        if delta_entries:
            wal.materialize_batch([serialize(e) for e in delta_entries])

    def compact_on_undo(target_state: LedgerState) -> None:
        wal.compact([serialize(e) for e in target_state.entries])

    engine = SephiroticEngine[LedgerState, LedgerIntent](
        initial_state=initial,
        jesed_mutate=ledger_mutate,
        guevura_validate=ledger_validate,
        max_reconciliation_steps=3,
        before_commit=append_delta_wal,
        on_undo=compact_on_undo,
        rota_codec=LedgerRota(),
    )
    debit = LedgerEntry("cash", -100, "tx-1")
    credit = LedgerEntry("sales", 100, "tx-1")

    assert engine.dispatch(LedgerIntent((debit,), "apply")) is False
    assert engine.dispatch(LedgerIntent((debit, credit), "apply")) is True

    rehydrated = replay(log_path)
    view = project_yesod(rehydrated)
    if view.total != 0:
        raise RuntimeError("Invariante de balance violada.")
    print("Tiferet (5) rehidratado desde WAL:", len(rehydrated.entries), "asientos")
    print("Yesod (8):", view)
    print("Maljut (9): transacciones persistidas con fsync")
    return rehydrated, view


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run_demo(Path(tmp) / "ledger.wal")
