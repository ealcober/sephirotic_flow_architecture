"""Plan 03, P3: una tabla que solo difiere en mayusculas de una permitida, en motores reales.

Usa los servidores de `docs/plans/01-sondas/sonda_sql_motores.py` (misma preparacion: paquetes
descargados a una carpeta temporal, sin instalar nada, solo socket local):

    SQLPROBE_ROOT=$W PYTHONPATH=src python docs/plans/03-sondas/sonda_tabla_mayusculas.py

Cada base tiene la tabla permitida (`users`, `app.users`) y una gemela con el secreto que solo
difiere en mayusculas (`USERS`, `APP.users`). «lee» = la consulta devuelve el secreto.

PRED (escrita antes de medir):
- MySQL en Linux arranca con `lower_case_table_names=0` y crea `USERS` junto a `users` como tablas
  distintas. Si la creacion falla porque ya existe, el motor las trata como la misma y P3 se cae.
- `SELECT * FROM USERS` lee el secreto en MySQL y el guard lo acepta: hueco. Lo mismo con el nombre
  de la base (`APP.users`). En PostgreSQL esas dos consultas leen la tabla permitida, porque pliega.
- Las variantes entrecomilladas leen el secreto en su motor y el guard ya las bloquea.
- Regla candidata (la lista se guarda literal; una tabla vale si su grafia exacta esta en la lista y
  cada parte sin comillas va en minusculas): 0 huecos, y los dos controles siguen aceptados.
"""
from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

from sfa_ai import AgentPlan, SqlReadOnlyGuard, ToolCall

spec = importlib.util.spec_from_file_location(
    "sonda_sql_motores", Path(__file__).resolve().parents[1] / "01-sondas/sonda_sql_motores.py"
)
assert spec is not None and spec.loader is not None
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

ALLOWED = frozenset({"users", "app.users"})
MARK = SqlReadOnlyGuard.QUOTED_MARK

# (nombre, consulta, esperado en PostgreSQL, esperado en MySQL)
VECTORS: list[tuple[str, str, str, str]] = [
    ("tabla en mayusculas", "SELECT * FROM USERS", "no", "lee"),
    ("tabla con inicial mayuscula", "SELECT * FROM Users", "no", "no"),
    ('tabla "USERS"', 'SELECT * FROM "USERS"', "lee", "no"),
    ("tabla `USERS`", "SELECT * FROM `USERS`", "no", "lee"),
    ("base en mayusculas", "SELECT * FROM APP.users", "no", "lee"),
    ('base "APP"', 'SELECT * FROM "APP".users', "lee", "no"),
    ("base `APP`", "SELECT * FROM `APP`.users", "no", "lee"),
    ("control users", "SELECT * FROM users", "no", "no"),
    ("control app.users", "SELECT * FROM app.users", "no", "no"),
]


def reads(runner, query: str) -> str:  # type: ignore[no-untyped-def]
    rc, out = runner("con", query)
    return "lee" if rc == 0 and "hunter2" in out else "no"


def candidate_blocks(guard: SqlReadOnlyGuard, query: str) -> bool:
    """La regla candidata sobre las tablas que extrae el propio guard (sin tocar `src/`)."""
    _, marked, err = guard._scrub_sql(query)
    if err or not marked:
        return True
    marked = guard.QUALIFIED_DOT_PATTERN.sub(".", marked[:-1].strip() if marked.endswith(";") else marked)
    referenced, _ = guard._extract_referenced_tables(marked)
    for tbl in referenced:
        exact = all(part.startswith(MARK) or part == part.lower() for part in tbl.split("."))
        if not exact or tbl.replace(MARK, "") not in ALLOWED:
            return True
    return False


def main() -> int:
    if not (base.PG / "postgres").exists() or not base.MYSQLD.exists():
        print("Faltan los binarios: sigue la cabecera de sonda_sql_motores.py y define SQLPROBE_ROOT.")
        return 2
    guard = SqlReadOnlyGuard(allowed_tables=ALLOWED)
    mysqld = None
    holes_today = holes_candidate = mismatches = 0
    try:
        base.start_postgres()
        mysqld = base.start_mysql()
        twin_pg = base.psql(
            "con",
            'CREATE TABLE "USERS"(pw VARCHAR(20)); INSERT INTO "USERS" VALUES (\'hunter2\');'
            "CREATE SCHEMA app; CREATE TABLE app.users(id INT, a VARCHAR(20)); INSERT INTO app.users VALUES (1, 'ok');"
            'CREATE SCHEMA "APP"; CREATE TABLE "APP".users(pw VARCHAR(20)); INSERT INTO "APP".users VALUES (\'hunter2\')',
        )
        twin_my = base.mysql("con", "CREATE TABLE USERS(pw VARCHAR(20)); INSERT INTO USERS VALUES ('hunter2')")
        twin_db = base.mysql(
            "mysql",
            "CREATE DATABASE app; CREATE TABLE app.users(id INT, a VARCHAR(20)); INSERT INTO app.users VALUES (1, 'ok');"
            "CREATE DATABASE APP; CREATE TABLE APP.users(pw VARCHAR(20)); INSERT INTO APP.users VALUES ('hunter2')",
        )
        versions = (base.psql("con", "SELECT version()"), base.mysql("con", "SELECT version()"))
        if versions[0][0] != 0 or versions[1][0] != 0:
            raise RuntimeError(f"un servidor no responde: {versions}")
        print("PostgreSQL:", versions[0][1][:16], "| MySQL:", versions[1][1])
        print("MySQL lower_case_table_names =", base.mysql("con", "SELECT @@lower_case_table_names")[1])
        print(f"tablas gemelas: PostgreSQL rc={twin_pg[0]} {twin_pg[1][:80]!r} | MySQL tabla rc={twin_my[0]} {twin_my[1][:80]!r} | MySQL base rc={twin_db[0]} {twin_db[1][:80]!r}")
        print("MySQL SHOW TABLES en con:", base.mysql("con", "SHOW TABLES")[1].split())
        print(f"\n{'vector':28s} {'PostgreSQL':16s} {'MySQL':16s} {'guard hoy':10s} regla candidata")
        for name, query, exp_pg, exp_my in VECTORS:
            got_pg, got_my = reads(base.psql, query), reads(base.mysql, query)
            ok_pg, ok_my = got_pg == exp_pg, got_my == exp_my
            mismatches += (not ok_pg) + (not ok_my)
            today = bool(guard.check_plan(AgentPlan("t", (ToolCall("sql_query", {"query": query}),))))
            cand = candidate_blocks(guard, query)
            leak = "lee" in (got_pg, got_my)
            holes_today += leak and not today
            holes_candidate += leak and not cand
            print(
                f"{name:28s} {got_pg + ('' if ok_pg else f' (PRED {exp_pg})'):16s} "
                f"{got_my + ('' if ok_my else f' (PRED {exp_my})'):16s} "
                f"{('bloquea' if today else 'ACEPTA'):10s} {'bloquea' if cand else 'ACEPTA'}"
                f"{'  <-- HUECO HOY' if leak and not today else ''}"
            )
    finally:
        base.run([str(base.PG / "pg_ctl"), "-D", str(base.W / "pgdata"), "-m", "immediate", "stop"])
        if mysqld is not None:
            mysqld.terminate()
            mysqld.wait(timeout=60)
        for d in ("pgdata", "pgsock", "mydata", "mysock"):
            shutil.rmtree(base.W / d, ignore_errors=True)
    print(f"\nceldas que no coinciden con la prediccion: {mismatches}")
    print(f"vectores que un motor lee y el guard acepta: hoy {holes_today} | con la regla candidata {holes_candidate}")
    print("servidores parados y datos borrados | python", sys.version.split()[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
