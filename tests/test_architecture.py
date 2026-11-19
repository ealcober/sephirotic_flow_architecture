from __future__ import annotations

import ast
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sfa.assiah.sinks import WriteAheadLogSink
from sfa.briah.contracts import ValidationResult, verify_rota_roundtrip
from sfa.yetzirah.engine import SephiroticEngine
from sfa_ai import (
    AgentPlan,
    AgentState,
    AstCodeSafetyGuard,
    CompositeGuevuraGuard,
    SqlReadOnlyGuard,
    SwarmOrchestrator,
    ToolAllowlistGuard,
    ToolCall,
    build_gpt61_sol_planner,
)


def test_olamot_inward_dependency_rule() -> None:
    """Verifica mediante AST que las capas internas nunca importan capas externas."""
    sfa_root = Path(__file__).resolve().parents[1] / "src" / "sfa"
    forbidden_by_layer: dict[str, set[str]] = {
        "atziluth": {"sfa.briah", "sfa.yetzirah", "sfa.assiah", "sfa_ai"},
        "briah": {"sfa.yetzirah", "sfa.assiah", "sfa_ai"},
        "yetzirah": {"sfa.assiah", "sfa_ai"},
        "assiah": {"sfa.yetzirah", "sfa_ai"},
    }
    for layer, forbidden in forbidden_by_layer.items():
        for py_file in (sfa_root / layer).glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert not any(
                            alias.name == f or alias.name.startswith(f + ".")
                            for f in forbidden
                        ), f"{py_file} viola Dependency Rule importando {alias.name}"
                elif isinstance(node, ast.ImportFrom) and node.module:
                    assert not any(
                        node.module == f or node.module.startswith(f + ".")
                        for f in forbidden
                    ), f"{py_file} viola Dependency Rule importando {node.module}"


def test_cas_prevents_lost_updates_under_concurrent_dispatch() -> None:
    """Dos hilos despachando en paralelo no pierden actualizaciones (sin lost updates)."""
    engine = SephiroticEngine[int, int](
        initial_state=0,
        jesed_mutate=lambda state, delta: state + delta,
        guevura_validate=lambda cand, curr: ValidationResult(valid=True),
        max_cas_retries=16,
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(engine.dispatch, 1) for _ in range(25)]
        assert all(f.result() for f in futures)
    assert engine.state == 25
    assert engine.version == 25


def test_parallel_swarm_goals_preserve_all_approved_plans_and_materialize_own_plan() -> None:
    class EchoPlanner:
        def propose(
            self,
            goal: str,
            state: AgentState,
            feedback: tuple[str, ...] = (),
        ) -> AgentPlan:
            return AgentPlan(
                goal=goal,
                steps=(ToolCall("sql_query", {"query": f"SELECT '{goal}';"}),),
            )

    class CollectingSink:
        def __init__(self) -> None:
            self.seen_goals: list[str] = []

        def materialize(self, view_model: AgentPlan) -> None:
            self.seen_goals.append(view_model.goal)

    sink = CollectingSink()
    swarm = SwarmOrchestrator(
        planner=EchoPlanner(),
        guard=CompositeGuevuraGuard(
            rules=(ToolAllowlistGuard(frozenset({"sql_query"})), SqlReadOnlyGuard())
        ),
        maljut_sink=sink,
    )
    goals = [f"goal-{i}" for i in range(6)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(swarm.execute_goal, goals))

    assert all(results)
    assert len(swarm.state.approved_plans) == 6
    assert sorted(sink.seen_goals) == sorted(goals)


def test_blocks_statistics_sys_rce_and_mysql_conditional_comment_bypasses() -> None:
    guard = CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"python_exec", "sql_query"})),
            AstCodeSafetyGuard(),
            SqlReadOnlyGuard(),
        )
    )
    exploit_plan = AgentPlan(
        goal="Advanced bypasses",
        steps=(
            ToolCall(
                "python_exec",
                {"code": "import statistics\nstatistics.sys.modules['os'].system('id')"},
            ),
            ToolCall(
                "sql_query",
                {"query": "SELECT 1 /*!50000 ; DROP TABLE users */"},
            ),
            ToolCall(
                "sql_query",
                {"query": "SELECT * INTO leaked_users FROM users"},
            ),
        ),
    )
    verdict = guard.validate(AgentState(pending_plan=exploit_plan), AgentState())
    assert verdict.valid is False
    assert any("FORBIDDEN_MODULE_ATTR: 'statistics.sys'" in e for e in verdict.errors)
    assert any("FORBIDDEN_EXECUTABLE_SQL_COMMENT" in e for e in verdict.errors)
    assert any("FORBIDDEN_SQL_OP: 'INTO'" in e for e in verdict.errors)


def test_wal_crc32_discards_torn_trailing_write(tmp_path: Path) -> None:
    wal_file = tmp_path / "atomic.wal"
    wal = WriteAheadLogSink(wal_file)
    wal.materialize_batch(['{"tx":1,"amt":-100}', '{"tx":1,"amt":100}'])

    with wal_file.open("ab") as fh:
        fh.write(b'2|deadbeef|["{\\"tx\\":2,\\"amt\\":-50}"')

    recovered = WriteAheadLogSink(wal_file).recover_batches()
    assert len(recovered) == 1
    assert len(recovered[0]) == 2


def test_adapter_extracts_fenced_json_with_prose_and_preserves_native_types() -> None:
    def mock_post(url: str, headers: dict[str, str], body: bytes, timeout: float) -> str:
        text = (
            "Here is the validated audit plan:\n```json\n"
            '{"steps": [{"tool_name": "sql_query", "arguments": {"query": "SELECT 1;", "limit": 10, "readonly": true}}]}'
            "\n```"
        )
        return json.dumps(
            {"output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}]}
        )

    planner = build_gpt61_sol_planner(api_key="sk-test", http_post=mock_post)
    plan = planner.propose("Test", AgentState())
    assert plan.steps[0].arguments["limit"] == 10
    assert plan.steps[0].arguments["readonly"] is True


def test_rota_algebraic_roundtrip_with_colons_and_commas() -> None:
    from examples.ex04_wal_resilient_ledger.main import LedgerEntry, LedgerRota, LedgerState

    sample = LedgerState(
        entries=(
            LedgerEntry("cash:eur,main", -250, "tx:2026,01"),
            LedgerEntry("sales:consulting", 250, "tx:2026,01"),
        )
    )
    assert verify_rota_roundtrip(LedgerRota(), sample) is True


def test_engine_undo_and_redo_cycle() -> None:
    engine = SephiroticEngine[int, int](
        initial_state=10,
        jesed_mutate=lambda s, d: s + d,
        guevura_validate=lambda c, s: ValidationResult(valid=True),
    )
    assert engine.dispatch(5) is True
    assert engine.state == 15
    assert engine.undo() is True
    assert engine.state == 10
    assert engine.redo() is True
    assert engine.state == 15


def test_causal_commit_order_and_write_ahead_atomicity_with_maljut() -> None:
    class EchoPlanner:
        def propose(
            self,
            goal: str,
            state: AgentState,
            feedback: tuple[str, ...] = (),
        ) -> AgentPlan:
            return AgentPlan(
                goal=goal,
                steps=(ToolCall("sql_query", {"query": f"SELECT '{goal}';"}),),
            )

    class OrderedSink:
        def __init__(self) -> None:
            self.materialized_goals: list[str] = []

        def materialize(self, view_model: AgentPlan) -> None:
            self.materialized_goals.append(view_model.goal)

    sink = OrderedSink()
    swarm = SwarmOrchestrator(
        planner=EchoPlanner(),
        guard=CompositeGuevuraGuard(
            rules=(ToolAllowlistGuard(frozenset({"sql_query"})), SqlReadOnlyGuard())
        ),
        maljut_sink=sink,
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(swarm.execute_goal, [f"g-{i}" for i in range(8)]))

    assert all(results)
    assert sink.materialized_goals == [p.goal for p in swarm.state.approved_plans]

    class FailingSink:
        def materialize(self, view_model: AgentPlan) -> None:
            raise OSError("Simulated disk I/O failure before fsync")

    failing_swarm = SwarmOrchestrator(
        planner=EchoPlanner(),
        guard=CompositeGuevuraGuard(
            rules=(ToolAllowlistGuard(frozenset({"sql_query"})), SqlReadOnlyGuard())
        ),
        maljut_sink=FailingSink(),
    )
    try:
        failing_swarm.execute_goal("should-rollback-ram")
    except OSError:
        pass
    assert failing_swarm.state.approved_plans == ()
    assert failing_swarm.state.pending_plan is None


def test_legitimate_datetime_and_decimal_pass_while_dos_and_sql_tricks_fail() -> None:
    guard = CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"python_exec", "sql_query"})),
            AstCodeSafetyGuard(),
            SqlReadOnlyGuard(),
        )
    )
    legit_plan = AgentPlan(
        goal="Legit datetime and SQL escape",
        steps=(
            ToolCall(
                "python_exec",
                {
                    "code": (
                        "import datetime\n"
                        "import decimal\n"
                        "ts = datetime.datetime.now().isoformat()\n"
                        "amt = decimal.Decimal('10.50').quantize(decimal.Decimal('0.01'))\n"
                    )
                },
            ),
            ToolCall(
                "sql_query",
                {"query": "SELECT id FROM logs WHERE note = 'user''s DELETE attempt';"},
            ),
        ),
    )
    assert guard.validate(AgentState(pending_plan=legit_plan), AgentState()).valid is True

    dos_and_sql_plan = AgentPlan(
        goal="DoS and SQL bypasses",
        steps=(
            ToolCall("python_exec", {"code": "x = 1 << 10000000"}),
            ToolCall("python_exec", {"code": "y = [1] * (1000 * 1000)"}),
            ToolCall("python_exec", {"code": "def f(n):\n    return f(n)\nf(1)"}),
            ToolCall("sql_query", {"query": "SELECT pg_sleep(3600);"}),
            ToolCall("sql_query", {"query": "SELECT randomblob(1000000000);"}),
            ToolCall("sql_query", {"query": "SELECT $$DROP TABLE users$$;"}),
        ),
    )
    verdict = guard.validate(AgentState(pending_plan=dos_and_sql_plan), AgentState())
    assert verdict.valid is False
    assert any("FORBIDDEN_EXCESSIVE_SHIFT" in e for e in verdict.errors)
    assert any("FORBIDDEN_EXCESSIVE_ALLOCATION" in e for e in verdict.errors)
    assert any("FORBIDDEN_RECURSION" in e for e in verdict.errors)
    assert any("PG_SLEEP" in e for e in verdict.errors)
    assert any("RANDOMBLOB" in e for e in verdict.errors)
    assert any("FORBIDDEN_DOLLAR_QUOTING" in e for e in verdict.errors)


def test_wal_truncates_corrupt_tail_so_subsequent_writes_recover(tmp_path: Path) -> None:
    wal_file = tmp_path / "recover_and_append.wal"
    wal1 = WriteAheadLogSink(wal_file)
    wal1.materialize_batch(['{"tx":1,"amt":-100}', '{"tx":1,"amt":100}'])

    with wal_file.open("ab") as fh:
        fh.write(b'2|badcrc00|["truncated"')

    wal2 = WriteAheadLogSink(wal_file)
    wal2.materialize_batch(['{"tx":2,"amt":-50}', '{"tx":2,"amt":50}'])

    wal3 = WriteAheadLogSink(wal_file)
    recovered = wal3.recover_batches()
    assert len(recovered) == 2
    assert len(recovered[1]) == 2


def test_undo_and_redo_preserve_history_if_before_commit_fails() -> None:
    should_fail = False

    def flaky_persist(state: int) -> None:
        if should_fail:
            raise OSError("Disk I/O error during rollback")

    engine = SephiroticEngine[int, int](
        initial_state=1,
        jesed_mutate=lambda s, d: s + d,
        guevura_validate=lambda c, s: ValidationResult(valid=True),
        before_commit=flaky_persist,
        on_undo=flaky_persist,
    )
    assert engine.dispatch(9) is True
    assert engine.state == 10

    should_fail = True
    try:
        engine.undo()
    except OSError:
        pass
    assert engine.state == 10

    should_fail = False
    assert engine.undo() is True
    assert engine.state == 1


def test_zerogc_slice_typed_releases_cast_views_cleanly() -> None:
    from sfa.atziluth.axioms import SephirotNode
    from sfa.yetzirah.engine import ZeroGCBuffer

    buf = ZeroGCBuffer(byte_size=80, stride=8)
    view = buf.slice_typed(level=0, node=SephirotNode.KETER, format_char="d")
    view[0] = 3.14159
    assert view[0] == 3.14159
    buf.close()


def test_blocks_mutual_recursion_comprehension_nesting_huge_range_and_backslash_sql() -> None:
    guard = CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"python_exec", "sql_query"})),
            AstCodeSafetyGuard(),
            SqlReadOnlyGuard(),
        )
    )
    plan = AgentPlan(
        goal="Subtle bypasses",
        steps=(
            ToolCall(
                "python_exec",
                {"code": "def f(n):\n    return g(n)\ndef g(n):\n    return f(n)\nf(1)"},
            ),
            ToolCall(
                "python_exec",
                {"code": "x = [[[i for i in range(5)] for j in range(5)] for k in range(5)]"},
            ),
            ToolCall(
                "python_exec",
                {"code": "total = sum(range(10**12))"},
            ),
            ToolCall(
                "sql_query",
                {"query": r"SELECT * FROM users WHERE name = 'admin\' ; DROP TABLE users -- '"},
            ),
        ),
    )
    verdict = guard.validate(AgentState(pending_plan=plan), AgentState())
    assert verdict.valid is False
    assert any("FORBIDDEN_RECURSION" in e for e in verdict.errors)
    assert any("FORBIDDEN_EXCESSIVE_LOOP_NESTING" in e for e in verdict.errors)
    assert any("FORBIDDEN_EXCESSIVE_EXPONENT_VALUE" in e for e in verdict.errors)
    assert any("FORBIDDEN_BACKSLASH_ESCAPE" in e for e in verdict.errors)


def test_blocks_str_format_dunder_permutations_dos_and_sql_nested_comments() -> None:
    import pytest
    from sfa.atziluth.axioms import SephirotNode
    from sfa.yetzirah.engine import ZeroGCBuffer

    guard = CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"python_exec", "sql_query"})),
            AstCodeSafetyGuard(),
            SqlReadOnlyGuard(),
        )
    )
    plan = AgentPlan(
        goal="Latest audit bypasses",
        steps=(
            ToolCall("python_exec", {"code": 'x = "{0.__class__.__mro__}".format("")'}),
            ToolCall("python_exec", {"code": "import itertools\nx = list(itertools.permutations(range(20)))"}),
            ToolCall("sql_query", {"query": "EXPLAIN ANALYZE DELETE FROM users;"}),
            ToolCall("sql_query", {"query": "WITH RECURSIVE t(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM t) SELECT * FROM t;"}),
            ToolCall("sql_query", {"query": "SELECT /* outer /* inner */ DROP TABLE users */ 1;"}),
        ),
    )
    verdict = guard.validate(AgentState(pending_plan=plan), AgentState())
    assert verdict.valid is False
    assert any("FORBIDDEN_METHOD_CALL: 'format'" in e for e in verdict.errors)
    assert any("FORBIDDEN_MODULE_ATTR: 'itertools.permutations'" in e for e in verdict.errors)
    assert any("FORBIDDEN_SQL_OP: 'EXPLAIN'" in e for e in verdict.errors)
    assert any("FORBIDDEN_SQL_OP: 'RECURSIVE'" in e for e in verdict.errors)
    assert any("FORBIDDEN_NESTED_SQL_COMMENT" in e for e in verdict.errors)

    # Verify slice_typed releases raw_view if .cast('d') fails on misaligned stride=4
    buf = ZeroGCBuffer(byte_size=40, stride=4)
    with pytest.raises(TypeError):
        buf.slice_typed(level=0, node=SephirotNode.KETER, format_char="d")
    assert len(buf._slices) == 0
    buf.close()


def test_zerogc_ipc_attach_create_false_and_ex04_undo_wal_sync(tmp_path: Path) -> None:
    from examples.ex04_wal_resilient_ledger.main import (
        LedgerEntry,
        LedgerIntent,
        LedgerRota,
        LedgerState,
        ledger_mutate,
        ledger_validate,
        replay,
        serialize,
    )
    from sfa.atziluth.axioms import SephirotNode
    from sfa.yetzirah.engine import ZeroGCBuffer

    creator = ZeroGCBuffer(byte_size=80, stride=8, create=True)
    try:
        c_view = creator.slice_typed(level=0, node=SephirotNode.TIFERET, format_char="d")
        c_view[0] = 123.5

        consumer = ZeroGCBuffer(byte_size=80, name=creator.name, stride=8, create=False)
        try:
            r_view = consumer.slice_typed(level=0, node=SephirotNode.TIFERET, format_char="d")
            assert r_view[0] == 123.5
        finally:
            consumer.close()
    finally:
        creator.close()

    wal_path = tmp_path / "sync_undo.wal"
    wal = WriteAheadLogSink(wal_path)

    def sync_wal(st: LedgerState) -> None:
        wal.compact([serialize(e) for e in st.entries])

    engine = SephiroticEngine[LedgerState, LedgerIntent](
        initial_state=LedgerState(),
        jesed_mutate=ledger_mutate,
        guevura_validate=ledger_validate,
        before_commit=sync_wal,
        on_undo=sync_wal,
        rota_codec=LedgerRota(),
    )
    tx = (
        LedgerEntry("cash", -500, "tx-undo"),
        LedgerEntry("revenue", 500, "tx-undo"),
    )
    assert engine.dispatch(LedgerIntent(tx, "apply")) is True
    assert len(replay(wal_path).entries) == 2

    assert engine.undo() is True
    assert len(engine.state.entries) == 0
    assert len(replay(wal_path).entries) == 0


def test_blocks_chained_seq_mult_lambda_recursion_nested_range_and_pg_stat() -> None:
    guard = CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"python_exec", "sql_query"})),
            AstCodeSafetyGuard(),
            SqlReadOnlyGuard(),
        )
    )
    plan = AgentPlan(
        goal="Latest bypass vectors",
        steps=(
            ToolCall("python_exec", {"code": "a = [0] * 1000\nb = a * 1000"}),
            ToolCall("python_exec", {"code": "f = lambda x: f(x)\nf(1)"}),
            ToolCall("python_exec", {"code": "for i in range(5000):\n    for j in range(5000):\n        pass"}),
            ToolCall("sql_query", {"query": "SELECT set_config('log_statement', 'none', false);"}),
            ToolCall("sql_query", {"query": "SELECT pg_stat_file('/etc/passwd');"}),
            ToolCall("sql_query", {"query": "SELECT pg_ls_waldir();"}),
        ),
    )
    verdict = guard.validate(AgentState(pending_plan=plan), AgentState())
    assert verdict.valid is False
    assert any("FORBIDDEN_CHAINED_SEQUENCE_MULTIPLICATION" in e for e in verdict.errors)
    assert any("FORBIDDEN_RECURSION" in e for e in verdict.errors)
    assert any("FORBIDDEN_NESTED_RANGE_LIMIT" in e for e in verdict.errors)
    assert any("SET_CONFIG" in e for e in verdict.errors)
    assert any("PG_STAT_FILE" in e for e in verdict.errors)
    assert any("PG_LS_WALDIR" in e for e in verdict.errors)


def test_blocks_numeric_str_dos_comb_extend_var_nested_loop_and_catalogs_while_allowing_quoted_id() -> None:
    guard = CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"python_exec", "sql_query"})),
            AstCodeSafetyGuard(),
            SqlReadOnlyGuard(),
        )
    )
    ok_plan = AgentPlan(
        goal="Read quoted column",
        steps=(
            ToolCall("sql_query", {"query": 'SELECT "set", "select" FROM config WHERE id = 1;'}),
            ToolCall("python_exec", {"code": "import math\nx = math.comb(10, 3)"}),
        ),
    )
    assert guard.validate(AgentState(pending_plan=ok_plan), AgentState()).valid is True

    bad_plan = AgentPlan(
        goal="Latest DoS and catalog vectors",
        steps=(
            ToolCall("python_exec", {"code": "x = int('9' * 200) ** 32"}),
            ToolCall("python_exec", {"code": "import decimal\nd = decimal.Decimal('1e99999999')"}),
            ToolCall("python_exec", {"code": "import math\nc = math.comb(10000, 5000)"}),
            ToolCall("python_exec", {"code": "a = [1, 2]\na.extend(a)"}),
            ToolCall("python_exec", {"code": "r = range(10000)\nfor i in r:\n    for j in r:\n        pass"}),
            ToolCall("sql_query", {"query": "SELECT * FROM pg_shadow;"}),
            ToolCall("sql_query", {"query": "SELECT lo_unlink(12345);"}),
            ToolCall("sql_query", {"query": "SELECT pg_reload_conf();"}),
        ),
    )
    verdict = guard.validate(AgentState(pending_plan=bad_plan), AgentState())
    assert verdict.valid is False
    assert any("FORBIDDEN_DYNAMIC_NUMERIC_CONVERSION" in e for e in verdict.errors)
    assert any("FORBIDDEN_EXCESSIVE_DECIMAL_EXPONENT" in e for e in verdict.errors)
    assert any("FORBIDDEN_COMBINATORIAL_BOUND" in e for e in verdict.errors)
    assert any("FORBIDDEN_SELF_REFERENTIAL_MUTATION" in e for e in verdict.errors)
    assert any("FORBIDDEN_DYNAMIC_NESTED_ITERABLE" in e for e in verdict.errors)
    assert any("PG_SHADOW" in e for e in verdict.errors)
    assert any("LO_UNLINK" in e for e in verdict.errors)
    assert any("PG_RELOAD_CONF" in e for e in verdict.errors)


def test_swarm_sink_failure_with_compensate_sink_does_not_deadlock_or_corrupt_concurrent_commits() -> None:
    import time

    class FastPlanner:
        def propose(
            self,
            goal: str,
            state: AgentState,
            feedback: tuple[str, ...] = (),
        ) -> AgentPlan:
            if goal == "slow-failing-goal":
                time.sleep(0.03)
            return AgentPlan(
                goal=goal,
                steps=(ToolCall("sql_query", {"query": f"SELECT '{goal}';"}),),
            )

    class FlakyMaljutSink:
        def __init__(self) -> None:
            self.committed_goals: list[str] = []

        def materialize(self, view_model: AgentPlan) -> None:
            if view_model.goal == "slow-failing-goal":
                raise RuntimeError("External API timeout in Maljut")
            self.committed_goals.append(view_model.goal)

    class CompensateSink:
        def __init__(self) -> None:
            self.compensated_goals: list[str] = []

        def materialize(self, view_model: AgentPlan) -> None:
            self.compensated_goals.append(view_model.goal)

    maljut = FlakyMaljutSink()
    comp = CompensateSink()
    swarm = SwarmOrchestrator(
        planner=FastPlanner(),
        guard=CompositeGuevuraGuard(
            rules=(ToolAllowlistGuard(frozenset({"sql_query"})), SqlReadOnlyGuard())
        ),
        maljut_sink=maljut,
        compensate_sink=comp,
    )

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_fail = pool.submit(swarm.execute_goal, "slow-failing-goal")
        time.sleep(0.005)
        f_ok = pool.submit(swarm.execute_goal, "fast-ok-goal")
        assert f_ok.result(timeout=2.0) is True
        try:
            f_fail.result(timeout=2.0)
        except RuntimeError:
            pass

    assert comp.compensated_goals == ["slow-failing-goal"]
    assert "fast-ok-goal" in maljut.committed_goals
    assert any(p.goal == "fast-ok-goal" for p in swarm.state.approved_plans)


def test_all_ten_sephirot_hooks_and_new_guardrail_bypasses() -> None:
    from sfa.atziluth.axioms import SephirotNode

    events: list[str] = []

    def _tap(tag: str, val: int) -> int:
        events.append(tag)
        return val

    engine = SephiroticEngine[int, int](
        initial_state=0,
        keter_dispatch=lambda x: _tap("keter", x),
        jojma_ingest=lambda x: _tap("jojma", x),
        bina_parse=lambda x: _tap("bina", x) + 1,
        jesed_mutate=lambda s, x: _tap("jesed", s + x),
        guevura_validate=lambda c, s: (
            ValidationResult(True) if _tap("guevura", c) >= 0 else ValidationResult(False)
        ),
        netsaj_schedule=lambda s: events.append("netsaj"),
        yesod_project=lambda s: f"view:{s}",
        maljut_sink=lambda v: events.append(f"maljut:{v}"),
    )
    assert len(engine.active_nodes()) == 10
    assert SephirotNode.YESOD in engine.active_nodes()
    assert engine.dispatch(4) is True
    assert engine.state == 5
    assert engine.yesod_view == "view:5"
    assert events == ["keter", "jojma", "bina", "jesed", "guevura", "netsaj", "maljut:view:5"]

    guard = CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"python_exec", "sql_query"})),
            AstCodeSafetyGuard(),
            SqlReadOnlyGuard(allowed_tables=frozenset({"users"})),
        )
    )
    bad = AgentPlan(
        goal="Nested comprehension OOM, dunder method def, UNION & repeat()",
        steps=(
            ToolCall("python_exec", {"code": "x = [[[0] * 1000 for _ in range(50)] for _ in range(50)]"}),
            ToolCall("python_exec", {"code": "class X:\n    def __del__(self):\n        pass"}),
            ToolCall("sql_query", {"query": "SELECT id FROM users UNION SELECT password FROM users;"}),
            ToolCall("sql_query", {"query": "SELECT repeat('a', 1000000) FROM users;"}),
            ToolCall("sql_query", {"query": "SELECT * FROM secret_keys;"}),
        ),
    )
    verdict = guard.validate(AgentState(pending_plan=bad), AgentState())
    assert verdict.valid is False
    assert any("FORBIDDEN_EXCESSIVE_ALLOCATION" in e for e in verdict.errors)
    assert any("FORBIDDEN_DUNDER_FUNC_DEF" in e for e in verdict.errors)
    assert any("FORBIDDEN_SQL_OP: 'UNION'" in e for e in verdict.errors)
    assert any("FORBIDDEN_SQL_OP: 'REPEAT'" in e for e in verdict.errors)
    assert any("FORBIDDEN_SQL_TABLE: 'secret_keys'" in e for e in verdict.errors)


def test_concurrent_maljut_failure_retracts_failed_plan_even_when_other_thread_commits_first() -> None:
    import threading

    proceed_fail = threading.Event()

    class TwoThreadPlanner:
        def propose(
            self,
            goal: str,
            state: AgentState,
            feedback: tuple[str, ...] = (),
        ) -> AgentPlan:
            return AgentPlan(
                goal=goal,
                steps=(ToolCall("sql_query", {"query": f"SELECT '{goal}';"}),),
            )

    class InterleavedSink:
        def materialize(self, view_model: AgentPlan) -> None:
            if view_model.goal == "thread-1-fail":
                proceed_fail.wait(timeout=2.0)
                raise OSError("Simulated I/O failure after thread-2 committed")

    swarm = SwarmOrchestrator(
        planner=TwoThreadPlanner(),
        guard=CompositeGuevuraGuard(
            rules=(ToolAllowlistGuard(frozenset({"sql_query"})), SqlReadOnlyGuard())
        ),
        maljut_sink=InterleavedSink(),
    )

    def run_t1() -> None:
        try:
            swarm.execute_goal("thread-1-fail")
        except OSError:
            pass

    def run_t2() -> bool:
        res = swarm.execute_goal("thread-2-ok")
        proceed_fail.set()
        return res

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(run_t1)
        f2 = pool.submit(run_t2)
        assert f2.result(timeout=2.0) is True
        f1.result(timeout=2.0)

    approved_goals = [p.goal for p in swarm.state.approved_plans]
    assert approved_goals == ["thread-2-ok"]


def test_blocks_quoted_table_comma_join_advisory_lock_attr_read_and_in_loop_growth() -> None:
    guard = CompositeGuevuraGuard(
        rules=(
            ToolAllowlistGuard(frozenset({"python_exec", "sql_query"})),
            AstCodeSafetyGuard(),
            SqlReadOnlyGuard(allowed_tables=frozenset({"users"})),
        )
    )
    bad = AgentPlan(
        goal="Latest audit vectors",
        steps=(
            ToolCall("sql_query", {"query": 'SELECT * FROM "secret_keys";'}),
            ToolCall("sql_query", {"query": "SELECT * FROM users, secret_keys;"}),
            ToolCall("sql_query", {"query": "SELECT pg_advisory_lock(1);"}),
            ToolCall("python_exec", {"code": "x = 1000\ny = [x := x * 1000 for _ in range(100)]"}),
            ToolCall("python_exec", {"code": "z = 'a'\nfor _ in range(100):\n    z = z + z"}),
            ToolCall("python_exec", {"code": "def f(e):\n    return e.with_traceback"}),
        ),
    )
    verdict = guard.validate(AgentState(pending_plan=bad), AgentState())
    assert verdict.valid is False
    assert any("FORBIDDEN_SQL_TABLE: 'secret_keys'" in e for e in verdict.errors)
    assert any("PG_ADVISORY_LOCK" in e for e in verdict.errors)
    assert any("FORBIDDEN_IN_LOOP_EXPONENTIAL_GROWTH" in e for e in verdict.errors)
    assert any("FORBIDDEN_ATTRIBUTE_ACCESS: 'with_traceback'" in e for e in verdict.errors)


def test_zerogc_slice_cache_is_bounded_and_react_observation_loop_works() -> None:
    from sfa.atziluth.axioms import SephirotNode
    from sfa.yetzirah.engine import ZeroGCBuffer

    with ZeroGCBuffer(byte_size=80, stride=8) as buf:
        for _ in range(500):
            v = buf.slice_typed(level=0, node=SephirotNode.KETER, format_char="d")
            v[0] = 7.0
        assert len(buf._slices) == 2

    class TwoStepObservationPlanner:
        def propose(
            self,
            goal: str,
            state: AgentState,
            feedback: tuple[str, ...] = (),
        ) -> AgentPlan:
            if "OBSERVACIONES_PREVIAS" not in goal:
                return AgentPlan(
                    goal=goal,
                    steps=(ToolCall("sql_query", {"query": "SELECT count(*) FROM users;"}, "STEP_1"),),
                )
            return AgentPlan(
                goal=goal,
                steps=(ToolCall("sql_query", {"query": "SELECT id FROM users LIMIT 1;"}, "FINAL: done"),),
            )

    swarm = SwarmOrchestrator(
        planner=TwoStepObservationPlanner(),
        guard=CompositeGuevuraGuard(
            rules=(ToolAllowlistGuard(frozenset({"sql_query"})), SqlReadOnlyGuard())
        ),
    )
    ok, obs = swarm.execute_with_observation(
        "Inspect users",
        tool_executor=lambda call: f"rows_for({call.arguments['query']})",
        max_observation_turns=3,
    )
    assert ok is True
    assert len(obs) == 2
    assert "SELECT count(*) FROM users;" in obs[0]
