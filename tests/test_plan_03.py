"""Tests del plan 03 (docs/plans/03-evolucion-tras-v1.2.0.md), agrupados por punto."""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from pathlib import Path

import pytest

from sfa.assiah.sinks import IdempotentActionLog, WalIntegrityError, WriteAheadLogSink, package_action_id
from sfa.briah.contracts import Approval, ApprovalPackage, ArtifactEnvelope, RunContract
from sfa.yetzirah.engine import SephiroticEngine, ValidationResult
from sfa_ai import AgentPlan, AgentState, SqlReadOnlyGuard, ToolCall
from sfa_ai.adapters import build_gpt61_sol_planner
from sfa_ai.harness import HarnessPolicyGate, ToolFailure, ToolSpec


# ---------------------------------------------------------------- P3: tablas que solo difieren en mayusculas
def _sql_errors(query: str, allowed: frozenset[str]) -> list[str]:
    guard = SqlReadOnlyGuard(allowed_tables=allowed)
    return guard.check_plan(AgentPlan("t", (ToolCall("sql_query", {"query": query}),)))


def _must_be_lowercase(table: str) -> list[str]:
    return [f"STEP[0] FORBIDDEN_SQL_TABLE: '{table}' (unquoted names must be lowercase)"]


def test_p3_unquoted_table_with_capitals_is_rejected() -> None:
    allowed = frozenset({"users", "app.users"})
    # MySQL en Linux leeria otra tabla (USERS) u otra base (APP); PostgreSQL las plegaria.
    assert _sql_errors("SELECT * FROM USERS", allowed) == _must_be_lowercase("USERS")
    assert _sql_errors("SELECT * FROM Users", allowed) == _must_be_lowercase("Users")
    assert _sql_errors("SELECT * FROM APP.users", allowed) == _must_be_lowercase("APP.users")
    assert _sql_errors("SELECT * FROM users", allowed) == []
    assert _sql_errors("SELECT * FROM app.users", allowed) == []


def test_p3_allowed_tables_are_compared_verbatim() -> None:
    allowed = frozenset({"Users", "app.Users"})
    # Un nombre con mayusculas en la lista solo se alcanza entrecomillado.
    assert _sql_errors('SELECT * FROM "Users"', allowed) == []
    assert _sql_errors("SELECT * FROM `Users`", allowed) == []
    assert _sql_errors('SELECT * FROM app."Users"', allowed) == []
    assert _sql_errors("SELECT * FROM users", allowed) == ["STEP[0] FORBIDDEN_SQL_TABLE: 'users'"]
    assert _sql_errors('SELECT * FROM App."Users"', allowed) == _must_be_lowercase("App.Users")


# ---------------------------------------------------------------- P11: un identificador entrecomillado pegado a otro nombre
@pytest.mark.parametrize(
    "query",
    [
        'SELECT * FROM users"_public"',  # PostgreSQL y SQLite: la tabla users con el alias "_public"
        "SELECT * FROM users`_public`",  # MySQL y SQLite
        'SELECT * FROM "users"_public',
        "SELECT * FROM `users`_public",
        "SELECT * FROM users[_public]",  # SQLite
        'SELECT * FROM orders, users"_public"',
        'SELECT * FROM orders o JOIN users"_public" ON 1 = 1',
    ],
)
def test_p11_quoted_identifier_does_not_merge_with_adjacent_name(query: str) -> None:
    # El motor lee la tabla `users`; `users_public` esta permitida y `users` no.
    assert _sql_errors(query, frozenset({"users_public", "orders"})) == ["STEP[0] FORBIDDEN_SQL_TABLE: 'users'"]


def test_p11_quoted_and_qualified_names_are_still_read_whole() -> None:
    allowed = frozenset({"users_public", "app.users", "app.Users"})
    for query in (
        'SELECT * FROM "users_public"',
        'SELECT * FROM "app"."users"',
        'SELECT * FROM "app" . users',
        'SELECT * FROM app . "Users"',
        'SELECT * FROM app."users"x',  # app.users con el alias x
        'SELECT * FROM "users_public";',
    ):
        assert _sql_errors(query, allowed) == [], query


def test_p11_sqlite_reads_the_forbidden_table_with_these_spellings() -> None:
    # El vector es real: el motor ejecuta la consulta y devuelve la tabla prohibida.
    db = sqlite3.connect(":memory:")
    db.executescript("CREATE TABLE users(pw); INSERT INTO users VALUES ('hunter2'); CREATE TABLE users_public(a);")
    for query in ('SELECT * FROM users"_public"', 'SELECT * FROM "users"_public', "SELECT * FROM users[_public]"):
        assert db.execute(query).fetchall() == [("hunter2",)]
        assert _sql_errors(query, frozenset({"users_public"})) != []


# ---------------------------------------------------------------- P8: redo() y el efecto externo
def _counter_engine(world: list[int], hooks: list[str] | None = None) -> SephiroticEngine[int, int]:
    """Motor de enteros cuya compensacion (on_undo) retira el efecto externo del mundo."""
    return SephiroticEngine(
        0,
        lambda state, intent: state + intent,
        lambda candidate, current: ValidationResult(valid=True),
        on_undo=lambda previous: world.clear(),
        before_commit=(lambda state: hooks.append(f"before_commit:{state}")) if hooks is not None else None,
        maljut_sink=(lambda projected: hooks.append(f"maljut:{projected}")) if hooks is not None else None,
    )


def test_p8_redo_runs_the_external_effect_before_publishing() -> None:
    world: list[int] = []
    engine = _counter_engine(world)
    seen: list[int] = []

    def effect(state: int) -> None:
        seen.append(engine.state)  # lo que ve un lector mientras corre el efecto
        world.append(state)

    engine.dispatch_outcome(5, external_materialize=effect)
    assert engine.undo() and (engine.state, world) == (0, [])
    assert engine.redo(external_materialize=effect) is True
    assert (engine.state, world) == (5, [5])
    assert seen == [0, 0]  # en el despacho y en el redo, el estado aun no estaba publicado


def test_p8_redo_with_failing_effect_publishes_nothing() -> None:
    world: list[int] = []
    engine = _counter_engine(world)
    engine.dispatch_outcome(5, external_materialize=world.append)
    assert engine.undo()

    def boom(state: int) -> None:
        raise RuntimeError("destino no disponible")

    with pytest.raises(RuntimeError, match="destino no disponible"):
        engine.redo(external_materialize=boom)
    assert (engine.state, world) == (0, [])
    assert engine.redo(external_materialize=world.append) is True  # la entrada sigue en el historial
    assert (engine.state, world) == (5, [5])


def test_p8_redo_without_effect_replays_only_engine_hooks() -> None:
    world: list[int] = []
    hooks: list[str] = []
    engine = _counter_engine(world, hooks)
    engine.dispatch_outcome(5, external_materialize=world.append)
    assert engine.undo() and world == []
    hooks.clear()
    assert engine.redo() is True
    assert hooks == ["before_commit:5", "maljut:5"]
    assert (engine.state, world) == (5, [])  # el efecto del despacho no se guarda: se pasa a redo()
    assert engine.redo(external_materialize=world.append) is False and world == []  # sin historial, el efecto no corre


# ---------------------------------------------------------------- P5: argumentos opcionales en ToolSpec
def test_p5_optional_argument_is_accepted_and_unknown_is_rejected() -> None:
    handled: list[dict[str, object]] = []

    def search(args: Mapping[str, object]) -> str:
        handled.append(dict(args))
        return "dato"

    contract = RunContract("t", frozenset({"search"}), frozenset(), 3, 5)
    gate = HarnessPolicyGate(contract, [ToolSpec("search", search, frozenset({"query"}), optional_args=frozenset({"limit"}))])

    assert gate.invoke(ToolCall("search", {"query": "wal"})) == "dato"
    assert gate.invoke(ToolCall("search", {"query": "wal", "limit": 5})) == "dato"
    assert handled == [{"query": "wal"}, {"query": "wal", "limit": 5}]

    unknown = gate.invoke(ToolCall("search", {"query": "wal", "offset": 2}))
    assert isinstance(unknown, ToolFailure) and unknown.code == "INVALID_ARGUMENTS"
    assert unknown.message == "faltan [], sobran ['offset']."
    missing = gate.invoke(ToolCall("search", {"limit": 5}))
    assert isinstance(missing, ToolFailure) and missing.message == "faltan ['query'], sobran []."
    assert len(handled) == 2 and gate.tool_calls_used == 2  # las rechazadas no llegan al handler ni gastan presupuesto


# ---------------------------------------------------------------- P6: compactar el log idempotente
def _failing_effect(action_id: str) -> None:
    raise RuntimeError("el destino no respondio")


def test_p6_compact_keeps_one_record_per_action(tmp_path: Path) -> None:
    path = tmp_path / "actions.wal"
    log = IdempotentActionLog(WriteAheadLogSink(path))
    ran: list[str] = []
    for action in ("a", "b", "c"):
        assert log.execute(action, ran.append) is True
    with pytest.raises(RuntimeError):
        log.execute("en-duda", _failing_effect)
    with pytest.raises(RuntimeError):
        log.execute("abortada", _failing_effect)
    log.resolve("abortada", committed=False)
    assert len(WriteAheadLogSink(path).recover_records()) == 9  # 3 x 2 + 1 + 2

    assert log.compact() == 4
    assert len(WriteAheadLogSink(path).recover_records()) == 4

    reopened = IdempotentActionLog(WriteAheadLogSink(path))
    assert [reopened.state(a) for a in ("a", "b", "c")] == ["committed"] * 3
    assert reopened.state("en-duda") == "prepared" and reopened.state("abortada") == "absent"
    assert reopened.execute("a", ran.append) is False and reopened.execute("en-duda", ran.append) is False
    assert reopened.execute("abortada", ran.append) is True  # una abortada se puede ejecutar
    assert ran == ["a", "b", "c", "abortada"]


def test_p6_log_keeps_working_after_compact(tmp_path: Path) -> None:
    path = tmp_path / "actions.wal"
    log = IdempotentActionLog(WriteAheadLogSink(path))
    assert log.compact() == 0  # un registro vacio compacta a cero
    assert IdempotentActionLog(WriteAheadLogSink(path)).state("a") == "absent"

    ran: list[str] = []
    assert log.execute("a", ran.append) is True
    assert log.compact() == 1
    assert log.execute("b", ran.append) is True  # se anade sobre el log compactado
    reopened = IdempotentActionLog(WriteAheadLogSink(path))
    assert (reopened.state("a"), reopened.state("b")) == ("committed", "committed")
    assert len(WriteAheadLogSink(path).recover_records()) == 3  # 1 compactado + PREPARED y COMMITTED de b


def test_p6_compact_from_a_stale_instance_keeps_actions_recorded_by_another(tmp_path: Path) -> None:
    path = tmp_path / "actions.wal"
    first = IdempotentActionLog(WriteAheadLogSink(path))
    ran: list[str] = []
    assert first.execute("a", ran.append) is True
    # Otra instancia sobre el mismo fichero ejecuta una accion que `first` no tiene en memoria.
    assert IdempotentActionLog(WriteAheadLogSink(path)).execute("x", ran.append) is True
    assert first.compact() == 2  # el fichero manda sobre la memoria
    assert first.state("x") == "committed"
    reopened = IdempotentActionLog(WriteAheadLogSink(path))
    assert reopened.execute("x", ran.append) is False and ran == ["a", "x"]


# ---------------------------------------------------------------- P7: aprobacion humana en la libreria
def _package(requires_human_approval: bool, content_hash: str = "h-1") -> ApprovalPackage[object]:
    artifact: ArtifactEnvelope[object] = ArtifactEnvelope("report", 1, "contenido", content_hash)
    return ApprovalPackage("contrato", artifact, (), (), (), requires_human_approval)


def test_p7_package_requiring_approval_is_refused_without_one(tmp_path: Path) -> None:
    log = IdempotentActionLog(WriteAheadLogSink(tmp_path / "actions.wal"))
    package = _package(requires_human_approval=True)
    ran: list[str] = []
    with pytest.raises(PermissionError, match="APPROVAL_REQUIRED"):
        log.execute_package(package, ran.append)
    assert ran == [] and log.state(package_action_id(package)) == "absent"
    assert log.execute_package(package, ran.append, Approval("ana", "2026-12-23T10:00:00Z", "h-1")) is True
    assert ran == [package_action_id(package)]
    with pytest.raises(ValueError, match="approver"):
        Approval("", "2026-12-23T10:00:00Z", "h-1")


def test_p7_approval_for_other_content_is_refused(tmp_path: Path) -> None:
    log = IdempotentActionLog(WriteAheadLogSink(tmp_path / "actions.wal"))
    stale = Approval("ana", "2026-12-23T10:00:00Z", "h-0")  # aprobo otra version del contenido
    ran: list[str] = []
    for requires in (True, False):
        with pytest.raises(PermissionError, match="APPROVAL_MISMATCH"):
            log.execute_package(_package(requires), ran.append, stale)
    assert ran == []


def test_p7_approval_is_recorded_and_survives_reopen_and_compact(tmp_path: Path) -> None:
    path = tmp_path / "actions.wal"
    package = _package(requires_human_approval=True)
    approval = Approval("ana", "2026-12-23T10:00:00Z", "h-1")
    seen: list[Approval | None] = []
    log = IdempotentActionLog(WriteAheadLogSink(path))
    # La aprobacion ya consta en el WAL cuando corre el efecto.
    log.execute_package(package, lambda action_id: seen.append(IdempotentActionLog(WriteAheadLogSink(path)).approval_of(action_id)), approval)
    action_id = package_action_id(package)
    assert seen == [approval] and log.approval_of(action_id) == approval

    assert IdempotentActionLog(WriteAheadLogSink(path)).approval_of(action_id) == approval
    assert log.compact() == 1
    reopened = IdempotentActionLog(WriteAheadLogSink(path))
    assert reopened.approval_of(action_id) == approval and reopened.state(action_id) == "committed"
    assert reopened.approval_of("otra") is None


def test_p7_aborted_action_forgets_its_approval_and_bad_approval_is_an_integrity_error(tmp_path: Path) -> None:
    path = tmp_path / "actions.wal"
    package = _package(requires_human_approval=True)
    log = IdempotentActionLog(WriteAheadLogSink(path))

    def boom(action_id: str) -> None:
        raise RuntimeError("el destino no respondio")

    with pytest.raises(RuntimeError):
        log.execute_package(package, boom, Approval("ana", "2026-12-23T10:00:00Z", "h-1"))
    action_id = package_action_id(package)
    assert log.approval_of(action_id) is not None
    log.resolve(action_id, committed=False)
    assert log.approval_of(action_id) is None
    assert IdempotentActionLog(WriteAheadLogSink(path)).approval_of(action_id) is None

    WriteAheadLogSink(tmp_path / "bad.wal").materialize('{"action": "a", "phase": "PREPARED", "approval": {"approver": "ana"}}')
    with pytest.raises(WalIntegrityError):
        IdempotentActionLog(WriteAheadLogSink(tmp_path / "bad.wal"))
    # Una aprobacion cuyos campos no son cadenas tampoco es un registro valido.
    WriteAheadLogSink(tmp_path / "typed.wal").materialize(
        '{"action": "a", "phase": "PREPARED", "approval": {"approver": 5, "approved_at": 1, "content_hash": 2}}'
    )
    with pytest.raises(WalIntegrityError):
        IdempotentActionLog(WriteAheadLogSink(tmp_path / "typed.wal"))


def test_p7_package_without_requirement_runs_without_approval(tmp_path: Path) -> None:
    log = IdempotentActionLog(WriteAheadLogSink(tmp_path / "actions.wal"))
    package = _package(requires_human_approval=False)
    ran: list[str] = []
    assert log.execute_package(package, ran.append) is True
    assert log.execute_package(package, ran.append) is False  # como mucho una vez
    assert ran == [package_action_id(package)] and log.approval_of(package_action_id(package)) is None
    # Otro contenido es otra accion.
    assert package_action_id(_package(False, "h-2")) != package_action_id(package)


# ---------------------------------------------------------------- P4: valores de reasoning_effort medidos contra la API
def test_p4_accepted_efforts_reach_the_payload() -> None:
    high = build_gpt61_sol_planner(reasoning_effort="xhigh", api_key="sk-test")
    highest = build_gpt61_sol_planner(reasoning_effort="max", api_key="sk-test")
    assert high.build_request_payload("Auditar registros", AgentState(), ())[1]["reasoning"] == {"effort": "xhigh"}
    assert highest.build_request_payload("Auditar registros", AgentState(), ())[1]["reasoning"] == {"effort": "max"}
