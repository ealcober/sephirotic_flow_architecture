"""Tests del plan docs/plans/02-arreglos-y-pendientes-del-plan-01.md.

Cada test lleva el prefijo test_pNN_ del punto del plan que fija.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path

import pytest

from sfa.assiah.sinks import IdempotentActionLog, WalIntegrityError, WriteAheadLogSink
from sfa.atziluth.axioms import LoopStatus, NodeStatus, SephirotNode, StructuredDefect
from sfa.briah.contracts import ArtifactEnvelope, DecisionTraceRecord, RunContract
from sfa.yetzirah.engine import ZeroGCBuffer
from sfa.yetzirah.graph import GraphNode, NodeResult, NodeRun, SephiroticGraphRuntime
from sfa_ai import (
    AgentPlan,
    AgentState,
    HarnessPolicyGate,
    SqlReadOnlyGuard,
    SwarmOrchestrator,
    ToolCall,
    ToolSpec,
)


# ---------------------------------------------------------------- P16: identificadores entrecomillados
def _sql_errors(query: str, allowed: frozenset[str] = frozenset({"users"})) -> list[str]:
    guard = SqlReadOnlyGuard(allowed_tables=allowed, max_tables=2)
    return guard.check_plan(AgentPlan("t", (ToolCall("sql_query", {"query": query}),)))


def _sqlite() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.executescript(
        "CREATE TABLE users(id, last_join); CREATE TABLE secrets(secret); "
        'CREATE TABLE "order"(secret_amount); '
        "INSERT INTO users VALUES (1, 2); INSERT INTO secrets VALUES ('S'); "
        'INSERT INTO "order" VALUES (99);'
    )
    return db


@pytest.mark.parametrize(
    ("query", "leaked"),
    [
        ('SELECT secrets.secret FROM users AS "where", secrets', [("S",)]),
        ('SELECT secret_amount FROM "order"', [(99,)]),
        ("SELECT secrets.secret FROM users AS `group`, secrets", [("S",)]),
        ("SELECT secrets.secret FROM users AS [having] CROSS JOIN secrets", [("S",)]),
    ],
)
def test_p16_quoted_reserved_words_do_not_end_the_from_clause(query: str, leaked: list[tuple[object, ...]]) -> None:
    # El vector es real: un motor lo ejecuta y devuelve el dato de la tabla no permitida.
    assert _sqlite().execute(query).fetchall() == leaked
    errors = _sql_errors(query)
    assert any("FORBIDDEN_SQL_TABLE" in error for error in errors), errors


def test_p16_column_ending_in_join_is_accepted() -> None:
    query = "SELECT last_join, id FROM users"
    assert _sqlite().execute(query).fetchall() == [(2, 1)]
    assert _sql_errors(query) == []
    # Las palabras de JOIN de verdad siguen abriendo la clausula.
    assert any("'secrets'" in e for e in _sql_errors("SELECT * FROM users STRAIGHT_JOIN secrets"))
    assert any("'secrets'" in e for e in _sql_errors("SELECT * FROM users LEFT JOIN secrets ON 1 = 1"))


def test_p16_quoted_allowed_table_is_accepted() -> None:
    assert _sql_errors('SELECT id FROM "users"') == []
    assert _sql_errors('SELECT "select" FROM users') == []  # columna con nombre de palabra clave
    assert _sql_errors('WITH "recent" AS (SELECT id FROM users) SELECT id FROM "recent"') == []


def test_p16_quoted_table_with_other_case_is_rejected() -> None:
    assert _sql_errors('SELECT id FROM "Users"') == ["STEP[0] FORBIDDEN_SQL_TABLE: 'Users'"]
    # Sin comillas y con mayusculas: PostgreSQL la plegaria y MySQL en Linux leeria otra tabla.
    assert _sql_errors("SELECT id FROM Users") == ["STEP[0] FORBIDDEN_SQL_TABLE: 'Users' (unquoted names must be lowercase)"]
    assert _sql_errors("SELECT id FROM users\x00") == ["STEP[0] FORBIDDEN_CONTROL_CHARACTER"]


# ---------------------------------------------------------------- P15: un fallo de herramienta no converge
def _harness_contract(max_tool_calls: int = 3) -> RunContract:
    return RunContract("t", frozenset({"search"}), frozenset({"corpus"}), 3, max_tool_calls)


def _search_gate(contract: RunContract, handled: list[str], broken: bool = False) -> HarnessPolicyGate:
    def search(args: Mapping[str, object]) -> str:
        handled.append(str(args["source"]))
        if broken:
            raise RuntimeError("indice no disponible")
        return "dato"

    return HarnessPolicyGate(contract, [ToolSpec("search", search, frozenset({"query"}), "source")])


class _ScriptedPlanner:
    """Planificador de prueba: un plan por turno, en orden."""

    def __init__(self, *plans: tuple[ToolCall, ...]) -> None:
        self._plans = plans
        self.turns = 0

    def propose(self, goal: str, state: AgentState, feedback: tuple[str, ...] = ()) -> AgentPlan:
        steps = self._plans[min(self.turns, len(self._plans) - 1)]
        self.turns += 1
        return AgentPlan(goal, steps)


def _search(source: str, reasoning: str = "") -> ToolCall:
    return ToolCall("search", {"query": "q", "source": source}, reasoning)


def test_p15_final_plan_with_denied_tool_does_not_converge() -> None:
    contract = _harness_contract()
    handled: list[str] = []
    planner = _ScriptedPlanner((_search("secret_hr_salaries", "FINAL: listo"),))
    swarm = SwarmOrchestrator.from_contract(contract, planner)
    converged, observations = swarm.execute_with_observation("g", _search_gate(contract, handled).invoke)
    assert converged is False
    assert handled == []  # la llamada no llego al handler
    assert "SOURCE_NOT_ALLOWED" in observations[0]
    # El mismo plan sobre una fuente del contrato si converge.
    ok, _ = SwarmOrchestrator.from_contract(contract, _ScriptedPlanner((_search("corpus", "FINAL: listo"),))).execute_with_observation(
        "g", _search_gate(contract, handled).invoke
    )
    assert ok is True and handled == ["corpus"]


def test_p15_non_recoverable_failure_stops_the_remaining_turns() -> None:
    contract = _harness_contract(max_tool_calls=1)
    handled: list[str] = []
    planner = _ScriptedPlanner((_search("corpus"), _search("corpus")), (_search("corpus", "FINAL: listo"),))
    swarm = SwarmOrchestrator.from_contract(contract, planner)
    converged, observations = swarm.execute_with_observation("g", _search_gate(contract, handled).invoke)
    assert converged is False
    assert planner.turns == 1  # agotado el presupuesto, no hay segundo turno
    assert handled == ["corpus"] and "TOOL_BUDGET_EXHAUSTED" in observations[-1]


def test_p15_recoverable_failure_lets_the_loop_continue() -> None:
    contract = _harness_contract()
    handled: list[str] = []
    broken = _search_gate(contract, handled, broken=True)
    planner = _ScriptedPlanner((_search("corpus", "FINAL: listo"),), (_search("corpus", "FINAL: listo"),))
    swarm = SwarmOrchestrator.from_contract(contract, planner)
    converged, observations = swarm.execute_with_observation("g", broken.invoke, max_observation_turns=2)
    # Un fallo recuperable (la herramienta lanzo) no converge ese turno, y el bucle sigue.
    assert converged is False and planner.turns == 2
    assert all("TOOL_ERROR" in obs for obs in observations)


# ---------------------------------------------------------------- grafo: P2, P17, P7, P8 y P18
_Inputs = Mapping[str, ArtifactEnvelope[object]]
_Feedback = tuple[StructuredDefect, ...]
_GRAPH_CONTRACT = RunContract("t", frozenset(), frozenset(), 3, 1)


def _leaf(value: object) -> NodeRun:
    return lambda contract, inputs, feedback: NodeResult(payload=value)


def _graph(nodes: list[GraphNode], **options: object) -> SephiroticGraphRuntime:
    return SephiroticGraphRuntime(_GRAPH_CONTRACT, nodes, **options)  # type: ignore[arg-type]


def test_p02_each_sink_gets_its_own_package() -> None:
    result = _graph(
        [GraphNode("src", _leaf("S")), GraphNode("x", _leaf("X"), depends_on=("src",)), GraphNode("y", _leaf("Y"), depends_on=("src",))]
    ).run()
    assert result.status is LoopStatus.ACCEPTED
    assert [p.artifact.artifact_id for p in result.packages] == ["x", "y"]
    assert all([n for n, _, _ in p.lineage] == ["src"] for p in result.packages)


def test_p02_single_package_is_refused_with_several_sinks() -> None:
    result = _graph([GraphNode("x", _leaf("X")), GraphNode("y", _leaf("Y"))]).run()
    with pytest.raises(ValueError, match="GRAPH_MULTIPLE_SINKS: x, y"):
        result.package


def test_p02_single_sink_keeps_package() -> None:
    result = _graph([GraphNode("src", _leaf("S")), GraphNode("out", _leaf("O"), depends_on=("src",))]).run()
    assert result.package is not None and result.package is result.packages[0]
    assert result.package.artifact.artifact_id == "out"
    blocked = StructuredDefect("NO", "a", "x", True)
    stopped = _graph([GraphNode("a", lambda c, i, f: NodeResult(defects=(blocked,)))]).run()
    assert stopped.packages == () and stopped.package is None


def _excluding(contract: RunContract, inputs: _Inputs, feedback: _Feedback) -> NodeResult:
    """Como el `discover` de ex07: excluye lo que nombran sus ordenes de trabajo, sin memoria propia."""
    excluded = {d.locator for d in feedback}
    return NodeResult(payload=tuple(s for s in ("ok", "bad_a", "bad_b") if s not in excluded))


def _flags(bad: str, source: str = "discover") -> NodeRun:
    def run(contract: RunContract, inputs: _Inputs, feedback: _Feedback) -> NodeResult:
        payload = inputs[source].payload
        assert isinstance(payload, tuple)
        if bad in payload:
            return NodeResult(defects=(StructuredDefect("STALE", bad, "excluir"),), invalidate=("discover",))
        return NodeResult(payload="ok")

    return run


def test_p17_parallel_verifiers_converge() -> None:
    result = _graph(
        [
            GraphNode("discover", _excluding),
            GraphNode("ver_a", _flags("bad_a"), depends_on=("discover",), may_invalidate=("discover",)),
            GraphNode("ver_b", _flags("bad_b"), depends_on=("discover",), may_invalidate=("discover",)),
        ]
    ).run()
    assert result.status is LoopStatus.ACCEPTED
    # Los dos defectos de la misma oleada comparten una ronda.
    assert result.rewinds == 1 and dict(result.executions)["discover"] == 2
    assert next(a for a in result.artifacts if a.artifact_id == "discover").payload == ("ok",)


def test_p17_work_orders_accumulate_across_rounds() -> None:
    def relay(contract: RunContract, inputs: _Inputs, feedback: _Feedback) -> NodeResult:
        return NodeResult(payload=inputs["discover"].payload)

    # `ver_b` corre una oleada despues que `ver_a`: sus ordenes llegan en rondas distintas, y
    # `discover` tiene que seguir recibiendo la primera cuando llega la segunda.
    result = _graph(
        [
            GraphNode("discover", _excluding),
            GraphNode("ver_a", _flags("bad_a"), depends_on=("discover",), may_invalidate=("discover",)),
            GraphNode("mid", relay, depends_on=("discover", "ver_a")),
            GraphNode("ver_b", _flags("bad_b", source="mid"), depends_on=("mid",), may_invalidate=("discover",)),
        ],
        max_graph_rewinds=2,
    ).run()
    assert result.status is LoopStatus.ACCEPTED and result.rewinds == 2
    assert next(a for a in result.artifacts if a.artifact_id == "discover").payload == ("ok",)


def _always_invalidates(contract: RunContract, inputs: _Inputs, feedback: _Feedback) -> NodeResult:
    return NodeResult(defects=(StructuredDefect("STALE", "a", "otra vez"),), invalidate=("a",))


@pytest.mark.parametrize("bound", [0, 2])
def test_p07_rewinds_never_exceed_the_bound(bound: int) -> None:
    result = _graph(
        [GraphNode("a", _leaf("A")), GraphNode("v", _always_invalidates, depends_on=("a",), may_invalidate=("a",))],
        max_graph_rewinds=bound,
    ).run()
    assert result.status is LoopStatus.EXHAUSTED
    assert result.rewinds == bound
    assert dict(result.executions)["a"] == bound + 1


def test_p08_every_execution_of_a_stopped_wave_is_traced() -> None:
    trace: list[DecisionTraceRecord] = []
    blocked = StructuredDefect("NO", "a", "x", True)
    failing = StructuredDefect("ODD", "c", "y")
    result = _graph(
        [
            GraphNode("a", lambda c, i, f: NodeResult(defects=(blocked,))),
            GraphNode("b", _leaf("B")),
            GraphNode("c", lambda c, i, f: NodeResult(defects=(failing,))),
        ],
        trace_sink=trace.append,
    ).run()
    # Un bloqueo y un rechazo en la misma oleada: gana el mas grave, y nada se queda sin decidir.
    assert result.status is LoopStatus.BLOCKED
    assert [(t.node_id, str(t.decision)) for t in trace] == [("a", "block"), ("b", "accept"), ("c", "reject")]
    assert len(trace) == sum(runs for _, runs in result.executions)
    assert dict(result.node_status)["b"] is NodeStatus.VALID
    assert [a.artifact_id for a in result.artifacts] == ["b"]


def test_p18_generic_produces_is_rejected_at_construction() -> None:
    with pytest.raises(ValueError, match="INVALID_PRODUCES: a"):
        _graph([GraphNode("a", _leaf(("x",)), produces=tuple[str, ...])])
    assert _graph([GraphNode("a", _leaf(("x",)), produces=tuple)]).run().status is LoopStatus.ACCEPTED


def test_p18_artifact_hash_is_stable_across_processes() -> None:
    code = (
        "from sfa import GraphNode, NodeResult, RunContract, SephiroticGraphRuntime\n"
        "payload = {'conjunto': frozenset({'alfa', 'beta', 'gamma', 'delta'}), 'lista': [1, 2.5, None, True]}\n"
        "contract = RunContract('t', frozenset(), frozenset(), 3, 1)\n"
        "node = GraphNode('a', lambda c, i, f: NodeResult(payload=payload))\n"
        "print(SephiroticGraphRuntime(contract, [node]).run().artifacts[0].content_hash)\n"
    )
    src_dir = str(Path(__file__).resolve().parents[1] / "src")
    hashes = {
        subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONPATH": src_dir, "PYTHONHASHSEED": seed},
            timeout=60,
        ).stdout.strip()
        for seed in ("1", "2", "3")
    }
    assert len(hashes) == 1 and len(next(iter(hashes))) == 64
    # Contenidos distintos dan hashes distintos, tambien cuando solo cambia el tipo del contenedor.
    first = _graph([GraphNode("a", _leaf((1, 2)))]).run().artifacts[0].content_hash
    second = _graph([GraphNode("a", _leaf([1, 2]))]).run().artifacts[0].content_hash
    assert first != second


def test_p18_non_canonical_payload_becomes_defect() -> None:
    result = _graph([GraphNode("a", _leaf(object()))]).run()
    assert result.status is LoopStatus.REJECTED
    assert [(d.code, d.locator) for d in result.defects] == [("PAYLOAD_NOT_CANONICAL", "a")]
    # Un grafo terminado no reejecuta nada: solo lo que marque invalidate().
    runtime = _graph([GraphNode("a", _leaf("A"))])
    assert runtime.run().executions == runtime.run().executions == (("a", 1),)
    runtime.invalidate("a")
    assert runtime.run().executions == (("a", 2),)


# ---------------------------------------------------------------- P5: aislamiento de red que falla
def _unshare_available() -> bool:
    probe = "import os; os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNET)"
    return subprocess.run([sys.executable, "-c", probe], capture_output=True).returncode == 0


def test_p05_failed_network_isolation_stops_before_running_the_program() -> None:
    if not _unshare_available():
        pytest.skip("el host no permite os.unshare(CLONE_NEWUSER | CLONE_NEWNET)")
    # En un interprete propio: tras entrar en un espacio de nombres de usuario sin mapear, el
    # kernel niega el siguiente unshare (EPERM), que es el que pide el sandbox para aislar la red.
    script = (
        "import os\n"
        "from sfa_ai import SubprocessPythonSandbox\n"
        "os.unshare(os.CLONE_NEWUSER)\n"
        "r = SubprocessPythonSandbox(isolate_network=True).execute_code('print(41 + 1)')\n"
        "print(repr((r.success, r.returncode, r.stdout, r.stderr)))\n"
    )
    src_dir = str(Path(__file__).resolve().parents[1] / "src")
    proc = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": src_dir}, timeout=60
    )
    assert proc.stdout.strip() == repr((False, 125, "", "SFA_NETWORK_NOT_ISOLATED")), proc.stderr


# ---------------------------------------------------------------- P6: registros ajenos en el log idempotente
@pytest.mark.parametrize("record", ['{"x": 1}', "no es json", "[1, 2]", '{"action": "a"}', "7"])
def test_p06_foreign_records_raise_integrity_error(record: str, tmp_path: Path) -> None:
    WriteAheadLogSink(tmp_path / "foreign.wal").materialize(record)
    with pytest.raises(WalIntegrityError, match="Registro de accion invalido"):
        IdempotentActionLog(WriteAheadLogSink(tmp_path / "foreign.wal"))


# ---------------------------------------------------------------- P3: lock_dir explicito
_SRC_DIR = str(Path(__file__).resolve().parents[1] / "src")
_ATTACH_AND_ADD = (
    "import sys\n"
    "from pathlib import Path\n"
    "from sfa.atziluth.axioms import SephirotNode\n"
    "from sfa.yetzirah.engine import ZeroGCBuffer\n"
    "with ZeroGCBuffer(byte_size=80, name=sys.argv[1], stride=8, create=False, lock_dir=Path(sys.argv[2])) as buf:\n"
    "    cell = buf.slice_typed(level=0, node=SephirotNode.MALJUT, format_char='d')\n"
    "    with buf.ipc_lock():\n"
    "        cell[0] += 41.0\n"
)


def _other_temp_env(other: Path) -> dict[str, str]:
    return {**os.environ, "PYTHONPATH": _SRC_DIR, **{name: str(other) for name in ("TMPDIR", "TEMP", "TMP")}}


def test_p03_consumer_with_lock_dir_attaches_from_another_temp_dir(tmp_path: Path) -> None:
    lock_dir, other = tmp_path / "locks", tmp_path / "other"
    lock_dir.mkdir()
    other.mkdir()
    with ZeroGCBuffer(byte_size=80, stride=8, lock_dir=lock_dir) as owner:
        cell = owner.slice_typed(level=0, node=SephirotNode.MALJUT, format_char="d")
        cell[0] = 1.0
        proc = subprocess.run(
            [sys.executable, "-c", _ATTACH_AND_ADD, owner.name, str(lock_dir)],
            capture_output=True, text=True, env=_other_temp_env(other), timeout=60,
        )
        assert proc.returncode == 0, proc.stderr
        assert cell[0] == 42.0
        assert (lock_dir / f"sfa_shm_{owner.name}.lock").exists()
        assert list(other.iterdir()) == []


def test_p03_wrong_lock_dir_fails_closed(tmp_path: Path) -> None:
    lock_dir, other = tmp_path / "locks", tmp_path / "other"
    lock_dir.mkdir()
    other.mkdir()
    with ZeroGCBuffer(byte_size=80, stride=8, lock_dir=lock_dir) as owner:
        proc = subprocess.run(
            [sys.executable, "-c", _ATTACH_AND_ADD, owner.name, str(other)],
            capture_output=True, text=True, env=_other_temp_env(other), timeout=60,
        )
    assert proc.returncode != 0
    assert "FileNotFoundError" in proc.stderr and "lock_dir" in proc.stderr
    assert list(other.iterdir()) == []


# ---------------------------------------------------------------- P4: esperar el cerrojo lo que haga falta
_HOLD_IPC_LOCK = (
    "import sys, time\n"
    "from sfa.yetzirah.engine import ZeroGCBuffer\n"
    "with ZeroGCBuffer(byte_size=80, name=sys.argv[1], stride=8, create=False) as buf:\n"
    "    with buf.ipc_lock():\n"
    "        print('held', flush=True)\n"
    "        time.sleep(float(sys.argv[2]))\n"
)
_HOLD_WAL_LOCK = (
    "import sys, time\n"
    "from pathlib import Path\n"
    "from sfa.assiah.sinks import WriteAheadLogSink\n"
    "sink = WriteAheadLogSink(Path(sys.argv[1]))\n"
    "with sink._exclusive_file_lock():\n"
    "    print('held', flush=True)\n"
    "    time.sleep(float(sys.argv[2]))\n"
)


def _waits_while_held(hold: float, tmp_path: Path) -> tuple[float, float]:
    """Segundos que espera cada cerrojo mientras otro proceso lo retiene `hold` segundos."""
    env = {**os.environ, "PYTHONPATH": _SRC_DIR}
    waits = []
    with ZeroGCBuffer(byte_size=80, stride=8) as owner:
        holder = subprocess.Popen(
            [sys.executable, "-c", _HOLD_IPC_LOCK, owner.name, str(hold)], stdout=subprocess.PIPE, text=True, env=env
        )
        assert holder.stdout is not None and holder.stdout.readline().strip() == "held"
        start = time.perf_counter()
        with owner.ipc_lock():
            waits.append(time.perf_counter() - start)
        assert holder.wait(timeout=hold + 30) == 0
    sink = WriteAheadLogSink(tmp_path / "held.wal")
    sink.materialize("antes")
    holder = subprocess.Popen(
        [sys.executable, "-c", _HOLD_WAL_LOCK, str(tmp_path / "held.wal"), str(hold)], stdout=subprocess.PIPE, text=True, env=env
    )
    assert holder.stdout is not None and holder.stdout.readline().strip() == "held"
    start = time.perf_counter()
    sink.materialize("despues")
    waits.append(time.perf_counter() - start)
    assert holder.wait(timeout=hold + 30) == 0
    assert sink.recover_records() == ["antes", "despues"]
    return waits[0], waits[1]


def test_p04_waiter_gets_the_lock_when_the_holder_releases(tmp_path: Path) -> None:
    ipc_wait, wal_wait = _waits_while_held(1.0, tmp_path)
    assert 0.8 <= ipc_wait < 10 and 0.8 <= wal_wait < 10


@pytest.mark.skipif(sys.platform != "win32", reason="mide el limite de 10 s de msvcrt.locking")
def test_p04_lock_outlasts_ten_seconds_on_windows(tmp_path: Path) -> None:
    ipc_wait, wal_wait = _waits_while_held(12.0, tmp_path)
    assert ipc_wait >= 11 and wal_wait >= 11


# ---------------------------------------------------------------- casos limite fijados en la revision
@pytest.mark.parametrize(
    "query",
    [
        # Medidos en motores reales (sonda_sql_motores.py): PostgreSQL lee `secrets` con el primero y
        # MySQL con los otros dos, porque el CTE y la tabla que se lee no tienen la misma grafia.
        'WITH "SECRETS" AS (SELECT a FROM users) SELECT * FROM secrets',
        "WITH `SECRETS` AS (SELECT a FROM users) SELECT * FROM secrets",
        "WITH SECRETS AS (SELECT a FROM users) SELECT * FROM secrets",
        'WITH secrets AS (SELECT a FROM users) SELECT * FROM "SECRETS"',
        'WITH "X" AS (SELECT a FROM users) SELECT * FROM X',
    ],
)
def test_p16_cte_is_recognized_only_by_its_exact_spelling(query: str) -> None:
    errors = _sql_errors(query)
    assert any("FORBIDDEN_SQL_TABLE" in error for error in errors), errors


def test_p16_cte_with_the_same_spelling_is_accepted() -> None:
    assert _sql_errors("WITH recent AS (SELECT id FROM users) SELECT id FROM recent") == []
    assert _sql_errors("WITH Recent AS (SELECT id FROM users) SELECT id FROM Recent") == []
    assert _sql_errors('WITH "Recent" AS (SELECT id FROM users) SELECT id FROM "Recent"') == []


def test_p16_dot_inside_a_quoted_identifier_is_rejected() -> None:
    # "public.users" es un solo identificador en cualquier motor, no la tabla users del esquema public.
    allowed = frozenset({"public.users"})
    assert _sql_errors('SELECT id FROM "public.users"', allowed) == ["STEP[0] FORBIDDEN_COMPLEX_QUOTED_IDENTIFIER"]
    assert _sql_errors('SELECT id FROM "public"."users"', allowed) == []
    assert _sql_errors("SELECT id FROM public.users", allowed) == []


def test_p03_missing_lock_dir_is_rejected_before_creating_the_segment(tmp_path: Path) -> None:
    missing = tmp_path / "no-existe"
    with pytest.raises(ValueError, match="lock_dir"):
        ZeroGCBuffer(byte_size=80, stride=8, name="sfa_p03_missing_dir", lock_dir=missing)
    # El segmento no llego a crearse: no queda nada que adjuntar con ese nombre.
    with pytest.raises(FileNotFoundError):
        ZeroGCBuffer(byte_size=80, stride=8, name="sfa_p03_missing_dir", create=False)


def test_p18_cyclic_payload_becomes_defect() -> None:
    cyclic: list[object] = [1]
    cyclic.append(cyclic)
    result = _graph([GraphNode("a", _leaf(cyclic))]).run()
    assert result.status is LoopStatus.REJECTED
    assert [d.code for d in result.defects] == ["PAYLOAD_NOT_CANONICAL"]


def test_p08_run_again_resumes_what_a_stop_left_pending() -> None:
    blocked = StructuredDefect("NO", "a", "x", True)
    runtime = _graph(
        [
            GraphNode("a", lambda c, i, f: NodeResult(defects=(blocked,))),
            GraphNode("b", _leaf("B")),
            GraphNode("c", _leaf("C"), depends_on=("b",)),
        ]
    )
    first = runtime.run()
    assert first.status is LoopStatus.BLOCKED and dict(first.executions) == {"a": 1, "b": 1, "c": 0}
    second = runtime.run()  # reanuda: corre lo que quedo pendiente y no repite lo ya hecho
    assert second.status is LoopStatus.BLOCKED and dict(second.executions) == {"a": 1, "b": 1, "c": 1}
