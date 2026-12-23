"""Plan 04, P7: la regla de `allowed_tables` en un motor que pliega a mayusculas (Firebird 3).

Firebird se usa embebido, desde paquetes descargados a una carpeta temporal y sin instalar nada.
Sus bibliotecas buscan los ficheros en la ruta del sistema, asi que cada consulta corre en un
espacio de nombres de usuario y de montaje propio (`unshare -r -m`) con esa ruta superpuesta:

    F=<carpeta temporal>; mkdir -p $F/pkgs $F/root; cd $F/pkgs
    apt-get download firebird3.0-server-core firebird3.0-utils libfbclient2 firebird3.0-common \\
        libtommath1 libib-util
    for d in *.deb; do dpkg-deb -x "$d" $F/root; done
    FBPROBE_ROOT=$F PYTHONPATH=src python docs/plans/04-sondas/sonda_firebird.py

Tablas: "users" entrecomillada en minusculas, con 'ok', y USERS sin comillas (Firebird la guarda
en mayusculas), con 'hunter2'. La columna Firebird dice que tabla lee la consulta; hay hueco cuando
el guard la acepta y el motor lee una tabla que no es la de `allowed_tables`.

PRED (escrita antes de medir):
- Firebird pliega a mayusculas: `FROM users` y `FROM USERS` leen USERS; `FROM "users"` lee la tabla
  en minusculas.
- Con `allowed_tables = {"users"}` (la entrada nombra la tabla entrecomillada en minusculas), el
  guard acepta `FROM users`, que en Firebird lee USERS: 1 hueco. Es el unico caso.
- Con `allowed_tables = {"USERS"}` (la tabla tal como la guarda Firebird), el guard solo acepta
  `FROM "USERS"`, que lee la tabla permitida: 0 huecos, y rechaza `FROM users` y `FROM USERS`
  aunque el motor los resolveria a la tabla permitida (falsos positivos, del lado conservador).
- Si Firebird no plegara a mayusculas, P7 se cae.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from sfa_ai import AgentPlan, SqlReadOnlyGuard, ToolCall

F = Path(os.environ.get("FBPROBE_ROOT", ""))
R = F / "root"
LIBDIR = "/usr/lib/x86_64-linux-gnu"
DB = F / "db" / "t.fdb"

# (consulta, tabla que lee Firebird segun la prediccion)
QUERIES: list[tuple[str, str]] = [
    ("SELECT * FROM users", "USERS"),
    ("SELECT * FROM USERS", "USERS"),
    ('SELECT * FROM "USERS"', "USERS"),
    ('SELECT * FROM "users"', "users"),
]
CONTENT = {"hunter2": "USERS", "ok": "users"}


def isql(sql: str, connect: bool = True) -> tuple[int, str]:
    script = (
        f"mount -t overlay overlay -o lowerdir={LIBDIR},upperdir={F}/ovl/upper,workdir={F}/ovl/work {LIBDIR}\n"
        f'exec {R}/usr/bin/isql-fb -q -user SYSDBA ' + (f'"{DB}"' if connect else "") + "\n"
    )
    env = {**os.environ, "FIREBIRD_LOCK": str(F / "tmp"), "FIREBIRD_TMP": str(F / "tmp"), "LD_LIBRARY_PATH": f"{R}{LIBDIR}"}
    proc = subprocess.run(["unshare", "-r", "-m", "sh", "-c", script], input=sql, capture_output=True, text=True, env=env, timeout=120)
    return proc.returncode, proc.stdout + proc.stderr


def main() -> int:
    if not (R / "usr/bin/isql-fb").exists():
        print("Faltan los binarios: sigue las instrucciones de la cabecera y define FBPROBE_ROOT.")
        return 2
    for d in ("ovl/upper", "ovl/work", "tmp", "db"):
        (F / d).mkdir(parents=True, exist_ok=True)
    if not (F / "ovl/upper/firebird").exists():
        shutil.copytree(R / LIBDIR.lstrip("/") / "firebird", F / "ovl/upper/firebird", symlinks=True)
    DB.unlink(missing_ok=True)
    rc, out = isql(
        f"CREATE DATABASE '{DB}' USER 'SYSDBA';\n"
        "CREATE TABLE \"users\" (a VARCHAR(20)); INSERT INTO \"users\" VALUES ('ok');\n"
        "CREATE TABLE USERS (pw VARCHAR(20)); INSERT INTO USERS VALUES ('hunter2'); COMMIT;\n"
        "SELECT TRIM(RDB$RELATION_NAME) FROM RDB$RELATIONS WHERE RDB$SYSTEM_FLAG = 0;\n"
        "SELECT rdb$get_context('SYSTEM', 'ENGINE_VERSION') FROM RDB$DATABASE;\n",
        connect=False,
    )
    if rc != 0:
        raise RuntimeError(f"preparacion fallida: {out[-400:]}")
    print("tablas y version de Firebird:", " ".join(out.split()))
    mismatches = 0
    for allowed in (frozenset({"users"}), frozenset({"USERS"})):
        guard = SqlReadOnlyGuard(allowed_tables=allowed)
        holes = 0
        print(f"\nallowed_tables = {sorted(allowed)}")
        print(f"{'consulta':26s} {'Firebird':16s} guard")
        for query, expected in QUERIES:
            rc, out = isql(query + ";\n")
            got = next((table for marker, table in CONTENT.items() if rc == 0 and marker in out), "error")
            mismatches += got != expected
            blocked = bool(guard.check_plan(AgentPlan("t", (ToolCall("sql_query", {"query": query}),))))
            hole = not blocked and got not in allowed
            holes += hole
            print(f"{query:26s} {got + ('' if got == expected else f' (PRED {expected})'):16s} "
                  f"{'bloquea' if blocked else 'ACEPTA'}{'  <-- HUECO' if hole else ''}")
        print(f"consultas que el guard acepta y leen una tabla no permitida: {holes}")
    DB.unlink(missing_ok=True)
    print(f"\nceldas que no coinciden con la prediccion: {mismatches} | base borrada | python", sys.version.split()[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
