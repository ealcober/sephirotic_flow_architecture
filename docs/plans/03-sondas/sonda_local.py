"""Plan 03: mediciones locales de P1, P2, P3 (coste de la regla), P5, P6, P8 y P9. Solo lectura.

Mide el estado anterior a la implementacion del plan (`94b5881`): sus sustituciones buscan ese texto.
Todo lo que modifica ficheros lo hace sobre copias exportadas con `git archive HEAD` a una carpeta
temporal que se borra al terminar. Desde la raiz del repositorio, con el entorno del proyecto:

    PYTHONPATH=src python docs/plans/03-sondas/sonda_local.py > docs/plans/03-sondas/sonda_local.out

PRED (escritas antes de medir):
- P1. (a) `HEAD` emite `SetuptoolsDeprecationWarning` sobre `project.license`. (b) Con
  `license = "MIT"` y `setuptools>=77.0` no lo emite, y METADATA lleva `License-Expression: MIT` y
  `License-File: LICENSE`. (c) Con `license = "MIT"` y `setuptools<77` la construccion falla: por eso
  sube el minimo. Si (b) avisa o falla, el remedio del esqueleto se cae. Con (b) instalado en un
  entorno nuevo (`pip install -e ".[dev]"`), la suite da lo mismo que en el repositorio
  (300 passed, 1 skipped) en Python 3.14 y 3.12.
- P2. Los comandos del README solo dejan ficheros nuevos en `data/` (`ledger.wal`, `ai_ledger.wal` y
  sus `.lock`), y en la segunda pasada los dos `.wal` crecen. Si aparece otro fichero, el remedio
  tiene que cubrirlo tambien. `ex04` imprime mas asientos en la segunda pasada que en la primera.
- P3. Con la regla candidata (lista literal; una tabla vale si su grafia exacta esta en la lista y
  cada parte sin comillas va en minusculas) fallan pocos tests (menos de 10) y todos usan una tabla
  escrita con mayusculas. Si fallan tests ajenos a eso, la regla tiene un efecto que no entiendo.
  SQLite trata `USERS` y `users` como la misma tabla, con comillas y sin ellas.
- P5. Un argumento no declarado da `INVALID_ARGUMENTS`.
- P6. Abrir el registro es lineal en el numero de acciones. Un registro por accion (compactado)
  baja el tiempo de apertura a menos de la mitad. Si no baja, compactar no arregla el daño declarado.
- P9. Dos paquetes de `ex07` con el mismo contrato y contenido distinto reciben el mismo
  `publication_id`. Si los identificadores difieren, el punto se cae.
- P8. Tras despacho con `external_materialize`, `undo()` con compensacion y `redo()`, el estado dice 5
  y el mundo exterior esta vacio. Con `before_commit` o `maljut_sink` el efecto si se repite.
  Si el mundo exterior tiene el 5, el punto se cae.
"""
from __future__ import annotations

import dataclasses
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from sfa.assiah.sinks import IdempotentActionLog, WriteAheadLogSink
from sfa.briah.contracts import RunContract
from sfa.yetzirah.engine import SephiroticEngine, ValidationResult
from sfa_ai.harness import HarnessPolicyGate, ToolSpec
from sfa_ai.models import ToolCall

ROOT = Path(__file__).resolve().parents[3]
PRUNE = {".git", ".venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def export(tmp: Path, name: str) -> Path:
    copy = tmp / name
    copy.mkdir()
    archive = subprocess.run(["git", "archive", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(copy)], input=archive, check=True)
    return copy


def subst(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{path.name}: {text.count(old)} coincidencias para {old!r}"
    path.write_text(text.replace(old, new), encoding="utf-8")


def tail(proc: subprocess.CompletedProcess[str]) -> str:
    lines = (proc.stdout + proc.stderr).strip().splitlines()
    return lines[-1] if lines else "(sin salida)"


def p1(tmp: Path) -> None:
    print("== P1. Licencia en pyproject.toml")
    variants = {
        "a HEAD": [],
        'b license="MIT", setuptools>=77.0': [
            ('license = { text = "MIT" }', 'license = "MIT"'),
            ('requires = ["setuptools>=68.0"]', 'requires = ["setuptools>=77.0"]'),
        ],
        'c license="MIT", setuptools<77': [
            ('license = { text = "MIT" }', 'license = "MIT"'),
            ('requires = ["setuptools>=68.0"]', 'requires = ["setuptools>=68.0,<77"]'),
        ],
    }
    copies: dict[str, Path] = {}
    for i, (name, edits) in enumerate(variants.items()):
        copy = export(tmp, f"p1_{i}")
        copies[name] = copy
        for old, new in edits:
            subst(copy / "pyproject.toml", old, new)
        out = tmp / f"wheel_{i}"
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "wheel", str(copy), "--no-deps", "-w", str(out), "-v"],
            capture_output=True, text=True, timeout=600,
        )
        log = proc.stdout + proc.stderr
        setuptools = sorted(set(re.findall(r"setuptools-(\d+\.\d+(?:\.\d+)?)", log)))
        warned = "SetuptoolsDeprecationWarning" in log and "project.license" in log
        meta: list[str] = []
        for wheel in out.glob("*.whl") if out.exists() else []:
            with zipfile.ZipFile(wheel) as zf:
                name_meta = next(n for n in zf.namelist() if n.endswith("METADATA"))
                meta = [ln for ln in zf.read(name_meta).decode().splitlines() if ln.startswith("License")]
        print(f"  ({name}) exit={proc.returncode} setuptools={setuptools} aviso={'SI' if warned else 'no'} METADATA={meta}")
        if proc.returncode != 0:
            err = [ln.strip() for ln in log.splitlines() if "rror" in ln and "license" in ln.lower()]
            print(f"      error: {err[:2]}")

    fixed = copies['b license="MIT", setuptools>=77.0']
    for label, make in (
        ("3.14", [sys.executable, "-m", "venv"]),
        ("3.12", ["uv", "venv", "--quiet", "--seed", "--python", "/usr/bin/python3.12"]),
    ):
        venv = tmp / f"venv_{label}"
        subprocess.run([*make, str(venv)], capture_output=True, text=True, check=True, timeout=300)
        py = str(venv / "bin/python")
        inst = subprocess.run(
            [py, "-m", "pip", "install", "-q", "-e", f"{fixed}[dev]"], capture_output=True, text=True, timeout=900
        )
        warned = "SetuptoolsDeprecationWarning" in inst.stdout + inst.stderr
        env = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "VIRTUAL_ENV"}}
        suite = subprocess.run(
            [py, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=fixed, env=env, capture_output=True, text=True, timeout=900
        )
        show = subprocess.run([py, "-m", "pip", "show", "sephirotic-flow-architecture"], capture_output=True, text=True)
        lic = [ln for ln in show.stdout.splitlines() if ln.startswith("License")]
        print(f"  entorno nuevo {label}: pip install -e '.[dev]' exit={inst.returncode} aviso={'SI' if warned else 'no'} | {lic} | pytest: {tail(suite)}")


def snapshot(root: Path) -> dict[str, int]:
    found: dict[str, int] = {}
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in PRUNE]
        for name in files:
            path = Path(base) / name
            found[str(path.relative_to(root))] = path.stat().st_size
    return found


def p2(tmp: Path) -> None:
    print("== P2. Ficheros que dejan los comandos del README")
    copy = export(tmp, "p2")
    readme = (copy / "README.md").read_text(encoding="utf-8")
    blocks = [b for b in re.findall(r"```bash\n(.*?)```", readme, flags=re.S) if "pytest" in b]
    commands = [ln.strip() for b in blocks for ln in b.splitlines() if ln.startswith("python ")]
    env = {**os.environ, "PYTHONPATH": str(copy / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    before = snapshot(copy)
    passes: list[dict[str, int]] = []
    for _ in range(2):
        runs = [
            subprocess.run([sys.executable, *cmd.split()[1:]], cwd=copy, env=env, capture_output=True, text=True, timeout=300)
            for cmd in commands
        ]
        passes.append(snapshot(copy))
        ex04 = next(r.stdout for r, cmd in zip(runs, commands) if "ex04" in cmd).splitlines()[0]
        print(f"  pasada {len(passes)}: {len(commands)} comandos, codigos de salida distintos de 0: {sum(r.returncode != 0 for r in runs)} | ex04: {ex04!r}")
    new = sorted(set(passes[0]) - set(before))
    changed = sorted(k for k in before if passes[1].get(k) != before[k])
    print(f"  ficheros nuevos: {new}")
    print(f"  ficheros versionados que cambian: {changed}")
    for name in new:
        print(f"    {name}: {passes[0][name]} -> {passes[1][name]} bytes")


def p3(tmp: Path) -> None:
    print("== P3. Coste de la regla candidata sobre la suite, y SQLite")
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE users(a)")
    db.execute("INSERT INTO users VALUES ('ok')")
    try:
        db.execute("CREATE TABLE USERS(pw)")
        twin = "creada: son tablas distintas"
    except sqlite3.OperationalError as exc:
        twin = str(exc)
    print(
        f"  SQLite {sqlite3.sqlite_version}: CREATE TABLE USERS -> {twin} | FROM USERS -> {db.execute('SELECT a FROM USERS').fetchall()}"
        f" | FROM \"USERS\" -> {db.execute('SELECT a FROM \"USERS\"').fetchall()}"
    )
    copy = export(tmp, "p3")
    guard = copy / "src/sfa_ai/guardrails.py"
    subst(guard, "frozenset(t.lower() for t in allowed_tables)", "frozenset(allowed_tables)")
    subst(
        guard,
        "                    known = table if self.QUOTED_MARK in tbl else table.lower()\n"
        "                    if known not in self._allowed_tables:",
        "                    exact = all(p.startswith(self.QUOTED_MARK) or p == p.lower() for p in tbl.split('.'))\n"
        "                    if not exact or table not in self._allowed_tables:",
    )
    env = {**os.environ, "PYTHONPATH": f"{copy / 'src'}:{copy}"}
    suite = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rf"], cwd=copy, env=env, capture_output=True, text=True, timeout=900
    )
    print(f"  pytest con la regla candidata: {tail(suite)}")
    for line in suite.stdout.splitlines():
        if line.startswith("FAILED"):
            print(f"    {line[:230]}")


def p5() -> None:
    print("== P5. Argumento no declarado en ToolSpec")
    contract = RunContract("t", frozenset({"search"}), frozenset(), 3, 3)
    gate = HarnessPolicyGate(contract, [ToolSpec("search", lambda args: "ok", required_args=frozenset({"query"}))])
    print("  solo el declarado      :", gate.invoke(ToolCall("search", {"query": "x"}, "t")))
    print("  declarado + uno de mas :", gate.invoke(ToolCall("search", {"query": "x", "limit": 5}, "t")))


def p6(tmp: Path) -> None:
    print("== P6. Apertura de IdempotentActionLog segun el numero de acciones")
    real_fsync = os.fsync
    for n in (2_000, 20_000):
        path = tmp / f"actions_{n}.wal"
        os.fsync = lambda fd: None  # type: ignore[assignment]  # solo para construir el fichero deprisa
        try:
            log = IdempotentActionLog(WriteAheadLogSink(path))
            for i in range(n):
                log.execute(f"a{i}", lambda _id: None)
        finally:
            os.fsync = real_fsync
        size = path.stat().st_size
        t0 = time.perf_counter()
        reopened = IdempotentActionLog(WriteAheadLogSink(path))
        t_open = time.perf_counter() - t0
        assert reopened.state("a0") == "committed"
        records = [json.dumps({"action": f"a{i}", "phase": "COMMITTED"}, sort_keys=True) for i in range(n)]
        WriteAheadLogSink(path).compact(records)
        size_c = path.stat().st_size
        t0 = time.perf_counter()
        compacted = IdempotentActionLog(WriteAheadLogSink(path))
        t_compact = time.perf_counter() - t0
        assert compacted.state(f"a{n - 1}") == "committed" and compacted.state("otra") == "absent"
        print(
            f"  {n:6d} acciones: {2 * n} registros, {size} bytes, abrir {t_open * 1000:.1f} ms"
            f" | un registro por accion: {size_c} bytes, abrir {t_compact * 1000:.1f} ms"
            f" | x{t_open / t_compact:.1f}"
        )


def p8() -> None:
    print("== P8. redo() y el efecto externo de un despacho")

    def run(where: str) -> tuple[int, list[int]]:
        world: list[int] = []
        effect = lambda state: world.append(state)  # noqa: E731
        engine: SephiroticEngine[int, int] = SephiroticEngine(
            0,
            lambda state, intent: state + intent,
            lambda candidate, current: ValidationResult(valid=True),
            on_undo=lambda previous: world.clear(),  # compensacion: retira el efecto externo
            before_commit=effect if where == "before_commit" else None,
            maljut_sink=(lambda projected: world.append(int(projected))) if where == "maljut_sink" else None,  # type: ignore[call-overload]
        )
        engine.dispatch_outcome(5, external_materialize=effect if where == "external_materialize" else None)
        assert engine.state == 5 and world == [5], (engine.state, world)
        assert engine.undo() and engine.state == 0 and world == []
        assert engine.redo()
        return engine.state, world

    for where in ("external_materialize", "before_commit", "maljut_sink"):
        state, world = run(where)
        verdict = "coinciden" if world == [state] else "DIVERGEN"
        print(f"  efecto en {where:20s}: tras dispatch, undo y redo -> estado={state} mundo exterior={world} ({verdict})")


def p9() -> None:
    print("== P9. Identificador de publicacion de ex07")
    sys.path.insert(0, str(ROOT))
    from examples.ex07_research_graph_pipeline import main as ex07

    changed = {key: dataclasses.replace(src, claim=src.claim + " Medido en 2026.") for key, src in ex07.DEMO_CORPUS.items()}
    first, second = ex07.build_pipeline(ex07.DEMO_CORPUS).run().package, ex07.build_pipeline(changed).run().package
    assert first is not None and second is not None
    print(
        f"  contenido distinto: {first.artifact.content_hash != second.artifact.content_hash}"
        f" | version: {first.artifact.version} y {second.artifact.version}"
        f" | mismo contract_hash: {first.contract_hash == second.contract_hash}"
        f" | mismo publication_id: {ex07.publication_id(first) == ex07.publication_id(second)}"
    )


def main() -> int:
    print("commit:", subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(), "| python", sys.version.split()[0])
    tmp = Path(tempfile.mkdtemp(prefix="sfa-plan03-"))
    try:
        p1(tmp)
        p2(tmp)
        p3(tmp)
        p5()
        p6(tmp)
        p8()
        p9()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("carpeta temporal borrada")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
