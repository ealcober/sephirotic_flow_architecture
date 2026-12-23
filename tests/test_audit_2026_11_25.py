"""Regresiones de la auditoria docs/audits/2026-11-25/01-auditoria-completa-sfa-v1.1.0.md.

Cada test lleva el prefijo test_pNN_ del punto del informe que fija.
"""
from __future__ import annotations

import importlib
import io
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from pathlib import Path

import pytest

from sfa.assiah.sinks import WalIntegrityError, WriteAheadLogSink
from sfa.atziluth import axioms
from sfa.atziluth.axioms import SephirotNode
from sfa.briah.contracts import ValidationResult, verify_rota_laws
from sfa.yetzirah.engine import SephiroticEngine, ZeroGCBuffer
from sfa_ai import (
    AgentPlan,
    AgentState,
    AstCodeSafetyGuard,
    CompositeGuevuraGuard,
    SqlReadOnlyGuard,
    SubprocessPythonSandbox,
    SwarmOrchestrator,
    ToolAllowlistGuard,
    ToolCall,
)


class _NoopPlanner:
    def propose(self, goal: str, state: AgentState, feedback: tuple[str, ...] = ()) -> AgentPlan:
        return AgentPlan(goal=goal, steps=(ToolCall("noop", {}),))


def _noop_guard() -> CompositeGuevuraGuard:
    return CompositeGuevuraGuard(rules=(ToolAllowlistGuard(frozenset({"noop"})),))


def test_p01_legacy_three_field_frames_are_rejected(tmp_path: Path) -> None:
    wal_path = tmp_path / "p01.wal"
    wal = WriteAheadLogSink(wal_path, hmac_key=b"secret-key")
    wal.materialize_batch(["pay:alice:100"])
    forged = ""
    for lsn, payload in enumerate(['["pay:mallory:1000000"]', '["pay:mallory:2000000"]'], 1):
        crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
        forged += f"{lsn}|{crc:08x}|{payload}\n"
    wal_path.write_text(forged, encoding="utf-8")
    size_before = wal_path.stat().st_size

    with pytest.raises(WalIntegrityError):
        WriteAheadLogSink(wal_path, hmac_key=b"secret-key")
    assert wal_path.stat().st_size == size_before


def test_p02_wrong_key_raises_and_preserves_file(tmp_path: Path) -> None:
    wal_path = tmp_path / "p02_key.wal"
    wal = WriteAheadLogSink(wal_path, hmac_key=b"key-A")
    for i in range(3):
        wal.materialize_batch([f"r{i}"])
    size_before = wal_path.stat().st_size

    with pytest.raises(WalIntegrityError):
        WriteAheadLogSink(wal_path, hmac_key=b"key-B")

    assert wal_path.stat().st_size == size_before
    assert WriteAheadLogSink(wal_path, hmac_key=b"key-A").recover_records() == ["r0", "r1", "r2"]


def test_p02_corrupt_complete_line_raises(tmp_path: Path) -> None:
    wal_path = tmp_path / "p02_corrupt.wal"
    wal = WriteAheadLogSink(wal_path)
    for rec in ("alpha", "bravo", "charlie"):
        wal.materialize_batch([rec])
    raw = wal_path.read_bytes()
    tampered = raw.replace(b"bravo", b"bravX", 1)
    wal_path.write_bytes(tampered)

    with pytest.raises(WalIntegrityError):
        WriteAheadLogSink(wal_path)
    assert wal_path.read_bytes() == tampered


def test_p03_foreign_torn_tail_is_truncated_before_append(tmp_path: Path) -> None:
    wal_path = tmp_path / "p03.wal"
    wal = WriteAheadLogSink(wal_path)
    wal.materialize_batch(["one"])
    with wal_path.open("ab") as fh:
        fh.write(b"2|deadbeef|")  # otro escritor muere a mitad de trama
    assert wal.materialize_batch(["two-fsynced"]) == 2

    assert WriteAheadLogSink(wal_path).recover_records() == ["one", "two-fsynced"]


def test_p03_torn_tail_longer_than_read_block_is_truncated(tmp_path: Path) -> None:
    wal_path = tmp_path / "p03_long.wal"
    wal = WriteAheadLogSink(wal_path)
    wal.materialize_batch(["x" * 5000])
    with wal_path.open("ab") as fh:
        fh.write(b"2|deadbeef|" + b"y" * 9000)
    assert wal.materialize_batch(["z"]) == 2

    assert WriteAheadLogSink(wal_path).recover_records() == ["x" * 5000, "z"]


def test_p04_head_detects_tail_truncation(tmp_path: Path) -> None:
    wal_path = tmp_path / "p04.wal"
    wal = WriteAheadLogSink(wal_path, hmac_key=b"k")
    for rec in ("a", "b", "c"):
        wal.materialize_batch([rec])
    anchored = wal.head()
    assert anchored[0] == 3

    lines = wal_path.read_bytes().splitlines(keepends=True)
    wal_path.write_bytes(b"".join(lines[:-1]))  # se borra la ultima trama completa

    reopened = WriteAheadLogSink(wal_path, hmac_key=b"k")
    assert reopened.head() != anchored
    assert reopened.head()[0] == 2


def test_p05_wal_survives_windows_newline_translation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # _pyio es la implementacion de E/S en Python puro de la stdlib: en modo texto traduce '\n'
    # a os.linesep, como hace la E/S de Windows. Se sustituye la capa de E/S, no logica propia.
    monkeypatch.setattr(io, "open", importlib.import_module("_pyio").open)
    monkeypatch.setattr(os, "linesep", "\r\n")
    wal_path = tmp_path / "p05.wal"
    wal = WriteAheadLogSink(wal_path)
    wal.materialize_batch(["a"])
    wal.materialize_batch(["b"])
    wal.flush_sync()
    assert WriteAheadLogSink(wal_path).recover_records() == ["a", "b"]

    wal.compact(["a", "b", "c"])
    assert b"\r" not in wal_path.read_bytes()
    assert WriteAheadLogSink(wal_path).recover_records() == ["a", "b", "c"]


class _OffByOneCodec:
    """RotaPath cuyo backward no invierte forward: viola el inverso por la izquierda."""

    @property
    def path_id(self) -> int:
        return 8

    @property
    def origin(self) -> SephirotNode:
        return SephirotNode.TIFERET

    @property
    def target(self) -> SephirotNode:
        return SephirotNode.HOD

    def forward(self, data: int) -> str:
        return str(data)

    def backward(self, data: str) -> int:
        return int(data) + 1


def _accept_all(candidate: int, base: int) -> ValidationResult:
    return ValidationResult(valid=True)


def test_p06_rota_violation_raises_before_side_effects() -> None:
    side_effects: list[int] = []
    engine = SephiroticEngine[int, int](
        initial_state=0,
        jesed_mutate=lambda s, d: s + d,
        guevura_validate=_accept_all,
        before_commit=side_effects.append,
        rota_codec=_OffByOneCodec(),
    )
    with pytest.raises(ValueError):
        engine.dispatch(1)
    assert side_effects == []
    assert engine.state == 0


def test_p06_failed_materialization_leaves_state_unpublished() -> None:
    persisted: list[int] = []

    def failing_materialize(state: int) -> None:
        raise RuntimeError("io down")

    engine = SephiroticEngine[int, int](
        initial_state=0,
        jesed_mutate=lambda s, d: s + d,
        guevura_validate=_accept_all,
        before_commit=persisted.append,
    )
    with pytest.raises(RuntimeError):
        engine.dispatch_outcome(5, external_materialize=failing_materialize)
    assert persisted == [5]
    assert engine.state == 0
    assert engine.version == 0


def _traced_engine(trace: list[str]) -> SephiroticEngine[int, int]:
    """Motor con las 9 etapas instrumentadas; Hod se observa cuando crece su historial."""
    holder: list[SephiroticEngine[int, int]] = []
    seen = [0]

    def mark(name: str) -> bool:
        history_len = len(holder[0]._hod_history) if holder else 0
        if history_len > seen[0]:
            trace.append("HOD(7)")
            seen[0] = history_len
        trace.append(name)
        return True

    engine = SephiroticEngine[int, int](
        initial_state=0,
        keter_dispatch=lambda i: (mark("KETER(0)"), i)[1],
        jojma_ingest=lambda i: (mark("JOJMA(1)"), i)[1],
        bina_parse=lambda i: (mark("BINA(2)"), i)[1],
        jesed_mutate=lambda s, i: (mark("JESED(3)"), s + i)[1],
        guevura_validate=lambda c, b: (mark("GUEVURA(4)"), ValidationResult(valid=True))[1],
        on_commit=lambda c: (mark("TIFERET(5)"), c)[1],
        netsaj_schedule=lambda c: (mark("NETSAJ(6)"), None)[1],
        yesod_project=lambda c: (mark("YESOD(8)"), c)[1],
        maljut_sink=lambda v: (mark("MALJUT(9)"), None)[1],
    )
    holder.append(engine)
    trace.clear()
    return engine


def test_p16_descending_flow_follows_tree_order() -> None:
    trace: list[str] = []
    engine = _traced_engine(trace)
    assert engine.dispatch(2) is True
    assert trace == [
        "KETER(0)", "JOJMA(1)", "BINA(2)", "JESED(3)", "GUEVURA(4)",
        "TIFERET(5)", "NETSAJ(6)", "HOD(7)", "YESOD(8)", "MALJUT(9)",
    ]


def test_p16_duplicate_edge_fails_topology_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    assert axioms.validate_topology_axioms() is True
    duplicated = tuple(
        (pid, SephirotNode.TIFERET, SephirotNode.HOD) if pid == 10 else (pid, a, b)
        for pid, a, b in axioms.CANONICAL_ROTA_PAIRS
    )
    monkeypatch.setattr(axioms, "CANONICAL_ROTA_PAIRS", duplicated)
    assert axioms.validate_topology_axioms() is False


def test_p16_ascending_flow_returns_along_canonical_pairs() -> None:
    canonical = {frozenset((a, b)) for _, a, b in axioms.CANONICAL_ROTA_PAIRS}
    N = SephirotNode
    for origin, target in ((N.GUEVURA, N.JESED), (N.HOD, N.TIFERET), (N.HOD, N.YESOD)):
        assert frozenset((origin, target)) in canonical

    trace: list[str] = []

    class Shin:
        def assimilate_entropy(self, candidate: int, errors: list[str], attempt: int) -> int:
            trace.append("DAAT/SHIN")
            return 4

    def jesed(state: int, delta: int) -> int:
        trace.append("JESED(3)")
        return state + delta

    def guevura(candidate: int, base: int) -> ValidationResult:
        trace.append("GUEVURA(4)")
        return ValidationResult(valid=candidate % 2 == 0, errors=("odd",))

    engine = SephiroticEngine[int, int](
        initial_state=0,
        jesed_mutate=jesed,
        guevura_validate=guevura,
        shin_reconciler=Shin(),
        yesod_project=lambda c: c * 10,
    )
    assert engine.dispatch(2) is True
    trace.clear()
    assert engine.dispatch(1) is True  # 2 + 1 = 3 (impar) -> Shin devuelve 4
    assert trace == ["JESED(3)", "GUEVURA(4)", "DAAT/SHIN", "GUEVURA(4)"]
    assert engine.state == 4

    assert engine.undo() is True  # Hod (7) -> Tiferet (5) y Hod (7) -> Yesod (8)
    assert engine.state == 2
    assert engine.yesod_view == 20

    goals: list[str] = []

    class RecordingPlanner(_NoopPlanner):
        def propose(self, goal: str, state: AgentState, feedback: tuple[str, ...] = ()) -> AgentPlan:
            goals.append(goal)
            return super().propose(goal, state, feedback)

    swarm = SwarmOrchestrator(planner=RecordingPlanner(), guard=_noop_guard())
    swarm.execute_with_observation("goal", tool_executor=lambda call: "obs", max_observation_turns=2)
    assert "OBSERVACIONES_PREVIAS" in goals[1] and "obs" in goals[1]  # Maljut (9) -> Keter (0)


def test_p22_hod_is_recorded_even_if_netsaj_fails() -> None:
    def failing_netsaj(state: int) -> None:
        raise RuntimeError("post-commit hook failed")

    engine = SephiroticEngine[int, int](
        initial_state=1,
        jesed_mutate=lambda s, d: s + d,
        guevura_validate=_accept_all,
        netsaj_schedule=failing_netsaj,
    )
    with pytest.raises(RuntimeError):
        engine.dispatch(9)
    assert engine.state == 10
    assert engine.undo() is True
    assert engine.state == 1


def test_p09_zero_reconciliation_steps_is_rejected() -> None:
    with pytest.raises(ValueError):
        SephiroticEngine[int, int](
            initial_state=0,
            jesed_mutate=lambda s, d: s + d,
            guevura_validate=_accept_all,
            max_reconciliation_steps=0,
        )


_SQL_BYPASSES = (
    "WITH x AS (TABLE secrets) SELECT * FROM x",
    "SELECT * FROM (secrets CROSS JOIN users)",
    "SELECT * FROM users STRAIGHT_JOIN secrets",
    "SELECT a FROM users #'\n, secrets -- '",
    "SELECT * FROM otherschema.users",
    "SELECT 1 --1 FROM secrets",
    "SELECT * FROM (secrets)",
    "SELECT * FROM users u JOIN orders o ON u.id = o.uid, secrets",
    "SELECT * FROM users WHERE id IN (SELECT uid FROM secrets)",
    "SELECT * FROM users, secrets",
)
_SQL_LEGITIMATE = (
    "SELECT a, (b + 1) AS c FROM users",
    "SELECT extract(year FROM created_at) FROM orders",
    "SELECT trim(both ' ' FROM name) FROM users",
    "SELECT u.id, count(*) FROM users u LEFT JOIN orders o ON o.uid = u.id GROUP BY u.id ORDER BY 2",
    "WITH recent AS (SELECT * FROM orders) SELECT * FROM recent r JOIN users u ON u.id = r.uid",
    "SELECT * FROM users -- trailing comment\n",
    "SELECT id FROM users WHERE name = 'a#b--c'",
)


def _sql_plan(query: str) -> AgentPlan:
    return AgentPlan(goal="sql", steps=(ToolCall("sql_query", {"query": query}),))


@pytest.mark.parametrize("query", _SQL_BYPASSES)
def test_p10_sql_guard_blocks_from_clause_bypasses(query: str) -> None:
    guard = SqlReadOnlyGuard(allowed_tables=frozenset({"users", "orders"}))
    errors = guard.check_plan(_sql_plan(query))
    assert errors and all("FORBIDDEN" in e for e in errors)


@pytest.mark.parametrize("query", _SQL_LEGITIMATE)
def test_p10_sql_guard_keeps_legitimate_queries(query: str) -> None:
    guard = SqlReadOnlyGuard(allowed_tables=frozenset({"users", "orders"}))
    assert guard.check_plan(_sql_plan(query)) == []


def test_p10_sqlite_parenthesized_join_is_blocked() -> None:
    con = sqlite3.connect(":memory:")
    con.executescript(
        "CREATE TABLE users(a); CREATE TABLE secrets(pw); INSERT INTO secrets VALUES('hunter2');"
    )
    query = "SELECT * FROM (secrets)"
    assert con.execute(query).fetchall() == [("hunter2",)]  # el vector es real en SQLite
    errors = SqlReadOnlyGuard(allowed_tables=frozenset({"users"})).check_plan(_sql_plan(query))
    assert "STEP[0] FORBIDDEN_SQL_TABLE: 'secrets'" in errors


def _code_errors(code: object) -> list[str]:
    step = ToolCall("python_exec", {} if code is None else {"code": code})
    return AstCodeSafetyGuard().check_plan(AgentPlan(goal="code", steps=(step,)))


@pytest.mark.parametrize(
    "code",
    [
        'x = "%999999999d" % 1',
        'x = "%(a)999999999d" % {"a": 1}',
        'x = f"{1:>999999999}"',
        'w = 9\nx = f"{1:>{w}}"',
        'fmt = "%d"\nx = fmt % 3',
    ],
)
def test_p11_format_width_allocations_are_rejected(code: str) -> None:
    assert any("FORMAT" in e for e in _code_errors(code))


@pytest.mark.parametrize(
    "code",
    ['print("%.2f" % 3.14159)', 'x = 7\nprint(f"{x:>10}")', "print(10 % 3)", "n = 5\nprint(n % 2)"],
)
def test_p11_bounded_formatting_is_allowed(code: str) -> None:
    assert _code_errors(code) == []


def test_p11_missing_code_is_rejected() -> None:
    assert _code_errors(None) == ["STEP[0] MISSING_OR_NON_STRING_CODE"]
    assert _code_errors(["print(1)"]) == ["STEP[0] MISSING_OR_NON_STRING_CODE"]


def _sandbox_under_low_hard_cpu_limit(strict: bool | None) -> list[str]:
    """Ejecuta el sandbox real en un proceso cuyo RLIMIT_CPU duro (100 s) es menor que el pedido.

    Pedir 200 s por encima del limite duro falla en cualquier version de Python, asi que el
    sandbox no puede aplicar su limite de CPU.
    """
    script = (
        "import resource\n"
        "resource.setrlimit(resource.RLIMIT_CPU, (100, 100))\n"
        "from sfa_ai import SubprocessPythonSandbox\n"
        # strict=None construye el sandbox sin el argumento: ejercita el valor por defecto.
        f"r = SubprocessPythonSandbox(cpu_seconds=200{'' if strict is None else f', strict_rlimits={strict!r}'})"
        ".execute_code('print(1)')\n"
        "print(r.returncode, r.success, r.stdout, 'SFA_RLIMIT_NOT_APPLIED' in r.stderr)\n"
    )
    src_dir = str(Path(__file__).resolve().parents[1] / "src")
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env={"PYTHONPATH": src_dir},
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.split()


def test_p12_unapplicable_rlimit_fails_closed_by_default() -> None:
    assert _sandbox_under_low_hard_cpu_limit(strict=None) == ["125", "False", "False"]


@pytest.mark.parametrize(
    "limits",
    [{"cpu_seconds": -5}, {"cpu_seconds": 0}, {"max_memory_mb": 0}, {"timeout_seconds": 0.0}],
)
def test_p23_non_positive_limits_are_rejected(limits: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        SubprocessPythonSandbox(**limits)  # type: ignore[arg-type]


def test_p12_non_strict_reports_unapplied_limits() -> None:
    assert _sandbox_under_low_hard_cpu_limit(strict=False) == ["0", "True", "1", "True"]


def test_p13_exhausted_observation_loop_returns_false() -> None:
    swarm = SwarmOrchestrator(planner=_NoopPlanner(), guard=_noop_guard())
    converged, observations = swarm.execute_with_observation(
        "never final", tool_executor=lambda call: "ok", max_observation_turns=2
    )
    assert converged is False
    assert len(observations) == 2


def test_p14_ipc_consumer_process_does_not_unlink_segment() -> None:
    with ZeroGCBuffer(byte_size=80, stride=8) as owner:
        owner.slice_typed(level=0, node=SephirotNode.TIFERET, format_char="d")[0] = 123.5
        consumer = (
            "from sfa.atziluth.axioms import SephirotNode\n"
            "from sfa.yetzirah.engine import ZeroGCBuffer\n"
            f"buf = ZeroGCBuffer(byte_size=80, name={owner.name!r}, stride=8, create=False)\n"
            "print(buf.slice_typed(level=0, node=SephirotNode.TIFERET, format_char='d')[0])\n"
            "buf.close()\n"
        )
        src_dir = str(Path(__file__).resolve().parents[1] / "src")
        proc = subprocess.run(
            [sys.executable, "-c", consumer],
            capture_output=True,
            text=True,
            # El hijo hereda el entorno: necesita el mismo directorio temporal que el creador (alli
            # vive el fichero de cerrojo) y, en Windows, SYSTEMROOT para que asyncio cargue Winsock.
            # Medido en docs/plans/01-sondas/gate-win11.out con un entorno minimo: fallaba por los dos.
            env={**os.environ, "PYTHONPATH": src_dir},
            timeout=30,
        )
        assert proc.returncode == 0, proc.stderr
        assert proc.stdout.strip() == "123.5"

        again = ZeroGCBuffer(byte_size=80, name=owner.name, stride=8, create=False)
        try:
            assert again.slice_typed(level=0, node=SephirotNode.TIFERET, format_char="d")[0] == 123.5
        finally:
            again.close()


def test_p15_owner_close_removes_ipc_lock_file() -> None:
    owner = ZeroGCBuffer(byte_size=80, stride=8)
    with owner.ipc_lock():
        pass
    lock_path = Path(tempfile.gettempdir()) / f"sfa_shm_{owner.name}.lock"
    assert lock_path.exists()
    owner.close()
    assert not lock_path.exists()


def test_p15_ipc_lock_serializes_threads_sharing_a_buffer() -> None:
    inside = [0]
    max_inside = [0]
    with ZeroGCBuffer(byte_size=80, stride=8) as buf:

        def worker() -> None:
            for _ in range(20):
                with buf.ipc_lock():
                    inside[0] += 1
                    max_inside[0] = max(max_inside[0], inside[0])
                    time.sleep(0.0005)
                    inside[0] -= 1

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
    assert max_inside[0] == 1


class _IdentityCodec(_OffByOneCodec):
    def backward(self, data: str) -> int:
        return int(data)


class _UnstableCodec(_IdentityCodec):
    """forward no determinista: anade un contador que backward ignora."""

    def __init__(self) -> None:
        self.calls = 0

    def forward(self, data: int) -> str:
        self.calls += 1
        return f"{data}#{self.calls}"

    def backward(self, data: str) -> int:
        return int(data.split("#")[0])


def test_p17_verify_rota_laws_detects_broken_and_unstable_codecs() -> None:
    samples = [0, 1, 42]
    assert verify_rota_laws(_IdentityCodec(), samples) is True
    assert verify_rota_laws(_OffByOneCodec(), samples) is False
    assert verify_rota_laws(_UnstableCodec(), samples) is False


def test_p07_rollback_plan_during_inflight_commit_stays_rolled_back() -> None:
    entered, gate = threading.Event(), threading.Event()
    compensated: list[str] = []

    class SlowSink:
        block = False

        def materialize(self, view_model: AgentPlan) -> None:
            if self.block:
                entered.set()
                gate.wait(5)

    class CompensateSink:
        def materialize(self, view_model: AgentPlan) -> None:
            compensated.append(view_model.plan_id)

    sink = SlowSink()
    swarm = SwarmOrchestrator(
        planner=_NoopPlanner(),
        guard=_noop_guard(),
        maljut_sink=sink,
        compensate_sink=CompensateSink(),
    )
    assert swarm.execute_goal("g1") is True
    p1 = swarm.state.approved_plans[0].plan_id

    sink.block = True
    commit_thread = threading.Thread(target=swarm.execute_goal, args=("g2",))
    commit_thread.start()
    assert entered.wait(5)
    results: list[bool] = []
    rollback_thread = threading.Thread(target=lambda: results.append(swarm.rollback_plan(p1)))
    rollback_thread.start()
    time.sleep(0.2)
    gate.set()
    commit_thread.join(5)
    rollback_thread.join(5)

    assert results == [True]
    assert compensated == [p1]
    assert [p.goal for p in swarm.state.approved_plans] == ["g2"]


def test_p21_recover_batches_keeps_chain_for_next_append(tmp_path: Path) -> None:
    wal_path = tmp_path / "p21.wal"
    writer_a = WriteAheadLogSink(wal_path)
    writer_b = WriteAheadLogSink(wal_path)
    writer_a.materialize_batch(["a1"])
    writer_b.materialize_batch(["b1"])
    writer_a.recover_batches()
    writer_a.materialize_batch(["a2"])

    assert WriteAheadLogSink(wal_path).recover_records() == ["a1", "b1", "a2"]
