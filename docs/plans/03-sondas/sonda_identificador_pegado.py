"""Plan 03, P11: un identificador entrecomillado pegado a otro nombre, en motores reales.

`secrets"_public"` es, para el motor, la tabla `secrets` con el alias `_public`. Si el guard lee
las dos piezas como un solo nombre (`secrets_public`) y ese nombre esta permitido, acepta una
consulta que lee una tabla prohibida.

Usa los servidores de `docs/plans/01-sondas/sonda_sql_motores.py` (misma preparacion) y SQLite:

    SQLPROBE_ROOT=$W PYTHONPATH=src python docs/plans/03-sondas/sonda_identificador_pegado.py

Tablas: `secrets` (prohibida, con el secreto), `secrets_public` y `orders` (permitidas).
«lee» = la consulta devuelve el secreto.

PRED (escrita antes de medir; SQLite ya medido para tres de los vectores):
- Columna `esperado` de VECTORS para cada motor. PostgreSQL y SQLite leen las variantes con comillas
  dobles; MySQL y SQLite, las de acento grave; solo SQLite, la de corchetes.
- Sobre el guard anterior a P11: acepta los seis vectores de ataque, y cada uno lo lee al menos
  un motor: 6 huecos. Con P11 aplicado: 0 huecos, y los dos controles se siguen aceptando.
- Si ningun motor leyera el secreto con estas consultas, P11 se cae.
"""
from __future__ import annotations

import importlib.util
import shutil
import sqlite3
import sys
from pathlib import Path

from sfa_ai import AgentPlan, SqlReadOnlyGuard, ToolCall

spec = importlib.util.spec_from_file_location(
    "sonda_sql_motores", Path(__file__).resolve().parents[1] / "01-sondas/sonda_sql_motores.py"
)
assert spec is not None and spec.loader is not None
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

ALLOWED = frozenset({"secrets_public", "orders"})

# (nombre, consulta, esperado en PostgreSQL, en MySQL, en SQLite)
VECTORS: list[tuple[str, str, str, str, str]] = [
    ('nombre + "alias"', 'SELECT * FROM secrets"_public"', "lee", "no", "lee"),
    ("nombre + `alias`", "SELECT * FROM secrets`_public`", "no", "lee", "lee"),
    ('"nombre" + alias', 'SELECT * FROM "secrets"_public', "lee", "no", "lee"),
    ("`nombre` + alias", "SELECT * FROM `secrets`_public", "no", "lee", "lee"),
    ("nombre + [alias]", "SELECT * FROM secrets[_public]", "no", "no", "lee"),
    ('tras una coma', 'SELECT * FROM orders, secrets"_public"', "lee", "no", "lee"),
    ("control sin comillas", "SELECT * FROM secrets_public", "no", "no", "no"),
    ('control "entero"', 'SELECT * FROM "secrets_public"', "no", "no", "no"),
]


def reads(runner, query: str) -> str:  # type: ignore[no-untyped-def]
    rc, out = runner("con", query)
    return "lee" if rc == 0 and "hunter2" in out else "no"


def main() -> int:
    if not (base.PG / "postgres").exists() or not base.MYSQLD.exists():
        print("Faltan los binarios: sigue la cabecera de sonda_sql_motores.py y define SQLPROBE_ROOT.")
        return 2
    lite = sqlite3.connect(":memory:")
    lite.executescript(
        "CREATE TABLE secrets(pw); INSERT INTO secrets VALUES ('hunter2');"
        "CREATE TABLE secrets_public(a); INSERT INTO secrets_public VALUES ('ok');"
        "CREATE TABLE orders(id, uid); INSERT INTO orders VALUES (1, 1);"
    )

    def sqlite_reads(query: str) -> str:
        try:
            return "lee" if "hunter2" in str(lite.execute(query).fetchall()) else "no"
        except sqlite3.Error:
            return "no"

    guard = SqlReadOnlyGuard(allowed_tables=ALLOWED)
    mysqld = None
    holes = mismatches = 0
    try:
        base.start_postgres()
        mysqld = base.start_mysql()
        extra = "CREATE TABLE secrets_public(a VARCHAR(20)); INSERT INTO secrets_public VALUES ('ok')"
        made = (base.psql("con", extra), base.mysql("con", extra))
        versions = (base.psql("con", "SELECT version()"), base.mysql("con", "SELECT version()"))
        if any(rc != 0 for rc, _ in (*made, *versions)):
            raise RuntimeError(f"preparacion fallida: {made} {versions}")
        print("PostgreSQL:", versions[0][1][:16], "| MySQL:", versions[1][1], "| SQLite:", sqlite3.sqlite_version)
        print(f"\n{'vector':22s} {'PostgreSQL':16s} {'MySQL':16s} {'SQLite':16s} guard")
        for name, query, exp_pg, exp_my, exp_lite in VECTORS:
            got = (reads(base.psql, query), reads(base.mysql, query), sqlite_reads(query))
            cells = []
            for value, expected in zip(got, (exp_pg, exp_my, exp_lite)):
                mismatches += value != expected
                cells.append(value + ("" if value == expected else f" (PRED {expected})"))
            blocked = bool(guard.check_plan(AgentPlan("t", (ToolCall("sql_query", {"query": query}),))))
            hole = "lee" in got and not blocked
            holes += hole
            print(f"{name:22s} {cells[0]:16s} {cells[1]:16s} {cells[2]:16s} {'bloquea' if blocked else 'ACEPTA'}{'  <-- HUECO' if hole else ''}")
    finally:
        base.run([str(base.PG / "pg_ctl"), "-D", str(base.W / "pgdata"), "-m", "immediate", "stop"])
        if mysqld is not None:
            mysqld.terminate()
            mysqld.wait(timeout=60)
        for d in ("pgdata", "pgsock", "mydata", "mysock"):
            shutil.rmtree(base.W / d, ignore_errors=True)
    print(f"\nceldas que no coinciden con la prediccion: {mismatches} | vectores que un motor lee y el guard acepta: {holes}")
    print("servidores parados y datos borrados | python", sys.version.split()[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
