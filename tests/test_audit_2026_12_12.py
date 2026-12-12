"""Regresiones de docs/audits/2026-12-12/02-parches-produccion-sfa-ai.md.

Cada test lleva el prefijo test_pNN_ del punto del informe que fija.
"""
from __future__ import annotations

import sqlite3
import pytest

from sfa_ai import (
    AgentPlan,
    AgentState,
    LLMConfig,
    OpenAICompatiblePlanner,
    SqlReadOnlyGuard,
    SubprocessPythonSandbox,
    ToolCall,
    build_gpt61_sol_planner,
)


def _contains_open_object(node: object) -> bool:
    if isinstance(node, dict):
        if node.get("type") == "object" and node.get("additionalProperties") is not False:
            return True
        return any(_contains_open_object(val) for val in node.values())
    if isinstance(node, list):
        return any(_contains_open_object(item) for item in node)
    return False


def test_p01_sandbox_resolves_imports_functions_and_genexps_in_module_scope() -> None:
    sandbox = SubprocessPythonSandbox(timeout_seconds=2.0)

    r_import = sandbox.execute_code(
        "import math\ndef f(x):\n    return int(math.sqrt(x))\nprint(f(16))"
    )
    assert r_import.success is True
    assert r_import.stdout == "4"

    r_helpers = sandbox.execute_code(
        "def g(x):\n    return x + 1\ndef f(x):\n    return g(x) * 2\nprint(f(3))"
    )
    assert r_helpers.success is True
    assert r_helpers.stdout == "8"

    r_genexp = sandbox.execute_code(
        "xs = [10, 20]\nprint(list(x + xs[0] for x in [1, 2]))"
    )
    assert r_genexp.success is True
    assert r_genexp.stdout == "[11, 12]"


def test_p01_sandbox_keeps_runner_internals_isolated() -> None:
    sandbox = SubprocessPythonSandbox(timeout_seconds=2.0)
    res = sandbox.execute_code("x = ri\nprint(x)")
    assert res.success is False
    assert res.returncode != 0
    assert "NameError" in res.stderr


def test_p02_responses_json_schema_uses_non_strict_mode_for_open_arguments() -> None:
    planner = build_gpt61_sol_planner(api_key="sk-test")
    _, payload = planner.build_request_payload("Auditar pedidos", AgentState())
    text_cfg = payload["text"]
    assert isinstance(text_cfg, dict)
    fmt = text_cfg["format"]
    assert isinstance(fmt, dict)
    assert fmt["type"] == "json_schema"
    assert _contains_open_object(fmt["schema"]) is True
    assert fmt["strict"] is False


def test_p02_structured_outputs_can_be_disabled_via_config() -> None:
    planner = OpenAICompatiblePlanner(
        config=LLMConfig(api_key="sk-test", use_structured_outputs=False)
    )
    _, payload = planner.build_request_payload("Auditar pedidos", AgentState())
    assert "text" not in payload


def _sql_plan(query: str) -> AgentPlan:
    return AgentPlan(goal="sql", steps=(ToolCall("sql_query", {"query": query}),))


@pytest.mark.parametrize(
    "query",
    [
        'SELECT "pg_read_file"(\'/etc/passwd\') FROM users;',
        'SELECT "load_extension"(\'/tmp/evil.so\') FROM users;',
        'SELECT "pg_sleep"(3600) FROM users;',
        'SELECT "set_config"(\'log_statement\', \'none\', false) FROM users;',
        "SELECT `randomblob`(999999999) FROM users;",
        "SELECT [zeroblob](999999999) FROM users;",
        'SELECT "hex"("zeroblob"(100)) FROM users;',
        'SELECT "printf"(\'%4s\', \'x\') FROM users;',
        'SELECT "pg_catalog" . "pg_read_file"(\'/etc/passwd\') FROM users;',
    ],
)
def test_p03_sql_guard_blocks_quoted_functions_with_table_allowlist(query: str) -> None:
    guard = SqlReadOnlyGuard(allowed_tables=frozenset({"users", "orders"}))
    errors = guard.check_plan(_sql_plan(query))
    assert errors and all("FORBIDDEN_SQL_OP" in e for e in errors)


@pytest.mark.parametrize(
    "query",
    [
        'SELECT * FROM "pg_shadow";',
        "SELECT * FROM `pg_authid`;",
        "SELECT * FROM [sqlite_master];",
        'SELECT * FROM "pg_catalog" . "pg_shadow";',
        'SELECT "pg_read_file"(\'/etc/passwd\');',
    ],
)
def test_p03_sql_guard_blocks_quoted_system_catalogs_without_table_allowlist(
    query: str,
) -> None:
    guard = SqlReadOnlyGuard()
    errors = guard.check_plan(_sql_plan(query))
    assert errors and all("FORBIDDEN_SQL_OP" in e for e in errors)


def test_p03_sql_guard_blocks_spaced_dot_schema_cte_shadow_in_sqlite() -> None:
    con = sqlite3.connect(":memory:")
    con.executescript(
        "CREATE TABLE users(id INT); CREATE TABLE secrets(pw TEXT);"
        "INSERT INTO users VALUES(1); INSERT INTO secrets VALUES('hunter2');"
    )
    query = "WITH main AS (SELECT 1 FROM users) SELECT * FROM main . secrets;"
    assert con.execute(query).fetchall() == [("hunter2",)]

    guard = SqlReadOnlyGuard(allowed_tables=frozenset({"users"}))
    assert guard.check_plan(_sql_plan(query)) == [
        "STEP[0] FORBIDDEN_SQL_TABLE: 'main.secrets'"
    ]
    quoted_query = 'WITH "main" AS (SELECT 1 FROM users) SELECT * FROM "main" . "secrets";'
    assert guard.check_plan(_sql_plan(quoted_query)) == [
        "STEP[0] FORBIDDEN_SQL_TABLE: 'main.secrets'"
    ]


def test_p03_sql_guard_blocks_cte_shadowed_non_allowlisted_function_in_sqlite() -> None:
    con = sqlite3.connect(":memory:")
    con.executescript("CREATE TABLE users(id INT); INSERT INTO users VALUES(1);")
    query = "WITH printf AS (SELECT 1 FROM users) SELECT printf('%4s', 'x') FROM printf;"
    assert con.execute(query).fetchall() == [("   x",)]

    guard = SqlReadOnlyGuard(allowed_tables=frozenset({"users"}))
    errors = guard.check_plan(_sql_plan(query))
    assert errors == ["STEP[0] FORBIDDEN_SQL_OP: 'PRINTF' (function not in allowlist)"]


def test_p03_sql_guard_allows_quoted_keyword_columns_and_pairs_with_sqlite_authorizer() -> None:
    guard = SqlReadOnlyGuard(allowed_tables=frozenset({"users", "orders"}))
    q_cols = 'SELECT "set", "select", "table", "into", "update" FROM users WHERE id = 1;'
    q_dots = 'SELECT u . id, "u" . "into", 1.5 FROM users u;'
    assert guard.check_plan(_sql_plan(q_cols)) == []
    assert guard.check_plan(_sql_plan(q_dots)) == []

    con = sqlite3.connect(":memory:")
    con.executescript(
        'CREATE TABLE users(id INT, "set" TEXT, "select" TEXT, "table" TEXT, "into" TEXT, "update" TEXT);'
        "INSERT INTO users VALUES(1, 's1', 's2', 't1', 'i1', 'u1');"
    )
    allowed_actions = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}

    def read_only_authorizer(
        action: int,
        arg1: str | None,
        arg2: str | None,
        dbname: str | None,
        source: str | None,
    ) -> int:
        return sqlite3.SQLITE_OK if action in allowed_actions else sqlite3.SQLITE_DENY

    con.set_authorizer(read_only_authorizer)
    assert con.execute(q_cols).fetchall() == [("s1", "s2", "t1", "i1", "u1")]
    assert con.execute(q_dots).fetchall() == [(1, "i1", 1.5)]
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("DELETE FROM users;")


def test_p03_sql_guard_blocks_quoted_set_config_even_when_function_allowlisted() -> None:
    guard = SqlReadOnlyGuard(
        allowed_tables=frozenset({"users"}),
        allowed_functions=frozenset({"set_config"}),
    )
    query = 'SELECT "set_config"(\'log_statement\', \'none\', false) FROM users;'
    assert guard.check_plan(_sql_plan(query)) == [
        "STEP[0] FORBIDDEN_SQL_OP: 'SET_CONFIG'"
    ]


def test_p04_sql_guard_scopes_ctes_per_subquery_and_counts_cte_joins() -> None:
    con = sqlite3.connect(":memory:")
    con.executescript(
        "CREATE TABLE users(id INT); CREATE TABLE orders(id INT, uid INT); CREATE TABLE secrets(pw TEXT);"
        "INSERT INTO users VALUES(1); INSERT INTO orders VALUES(10, 1); INSERT INTO secrets VALUES('leaked');"
    )
    guard = SqlReadOnlyGuard(allowed_tables=frozenset({"users", "orders"}), max_tables=4)

    subquery_leak = "SELECT (WITH secrets AS (SELECT 1 FROM users) SELECT 1 FROM secrets), pw FROM secrets;"
    assert con.execute(subquery_leak).fetchall() == [(1, "leaked")]
    assert guard.check_plan(_sql_plan(subquery_leak)) == [
        "STEP[0] FORBIDDEN_SQL_TABLE: 'secrets'"
    ]

    self_shadow = "WITH secrets AS (SELECT * FROM secrets) SELECT * FROM secrets;"
    assert guard.check_plan(_sql_plan(self_shadow)) == [
        "STEP[0] FORBIDDEN_SQL_TABLE: 'secrets'"
    ]

    cte_fanout = "WITH a AS (SELECT * FROM users) SELECT * FROM a, a, a, a, a;"
    assert guard.check_plan(_sql_plan(cte_fanout)) == [
        "STEP[0] FORBIDDEN_EXCESSIVE_TABLE_JOINS: 6 > 4"
    ]

    legit_sub_with = "SELECT * FROM (WITH recent AS (SELECT id FROM orders) SELECT id FROM recent) sub;"
    legit_chained = "WITH r1 AS (SELECT id, uid FROM orders), r2 AS (SELECT uid FROM r1) SELECT u.id FROM r2 JOIN users u ON u.id = r2.uid;"
    assert guard.check_plan(_sql_plan(legit_sub_with)) == []
    assert guard.check_plan(_sql_plan(legit_chained)) == []
    assert con.execute(legit_sub_with).fetchall() == [(10,)]
    assert con.execute(legit_chained).fetchall() == [(1,)]
