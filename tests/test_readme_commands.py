"""Los comandos del README se ejecutan tal como estan escritos (plan 02, P1)."""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# Caches de herramientas: lo unico que puede cambiar en el repositorio al ejecutar un comando.
_PRUNED = {".git", ".venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def _tree() -> dict[str, int]:
    """Ficheros del repositorio y su tamano, tambien los que git ignora."""
    found: dict[str, int] = {}
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in _PRUNED]
        for name in files:
            path = Path(base) / name
            found[str(path.relative_to(ROOT))] = path.stat().st_size
    return found


def _verification_commands() -> list[str]:
    """Lineas `python ...` del bloque bash de verificacion del README (el que lleva `pytest`)."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    blocks = [block for block in re.findall(r"```bash\n(.*?)```", readme, flags=re.S) if "pytest" in block]
    return [line.strip() for block in blocks for line in block.splitlines() if line.startswith("python ")]


def test_readme_verification_block_is_found() -> None:
    # Si el extractor no encontrase nada, el test parametrizado pasaria en vacio.
    commands = _verification_commands()
    assert len(commands) >= 9
    assert "python -m benchmarks.eval_workflows" in commands


@pytest.mark.parametrize("command", _verification_commands())
def test_readme_command_runs_as_written(command: str) -> None:
    # Como quien sigue el README: desde la raiz, con el paquete importable y sin la raiz en la
    # ruta de importacion (PYTHONPATH solo a src/, que equivale a tenerlo instalado).
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    before = _tree()
    proc = subprocess.run(
        [sys.executable, *shlex.split(command)[1:]], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300
    )
    assert proc.returncode == 0, proc.stderr[-600:]
    # Seguir el README no deja nada en el repositorio: ni ficheros nuevos ni ficheros que crecen.
    after = _tree()
    assert after == before, sorted(k for k in {*before, *after} if before.get(k) != after.get(k))


def test_readme_examples_exist() -> None:
    # Cada ejemplo que el README nombra existe y tiene su main.py.
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    named = sorted(set(re.findall(r"\bex(\d\d)(?!\d)", readme)))  # ex07 y ex07_research_graph_pipeline
    assert len(named) >= 8
    for number in named:
        matches = list((ROOT / "examples").glob(f"ex{number}_*/main.py"))
        assert len(matches) == 1, f"ex{number}"


def _python_blocks() -> list[str]:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    return re.findall(r"```python\n(.*?)```", readme, flags=re.S)


def test_readme_python_blocks_are_found() -> None:
    # Un bloque nuevo obliga a decidir que comprueba su test.
    assert len(_python_blocks()) == 2


@pytest.mark.parametrize("index", range(len(_python_blocks())))
def test_readme_python_block_runs_as_written(
    index: int, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> None:
    import sfa_ai.adapters as adapters

    block = _python_blocks()[index]
    # La regla de conftest, aplicada al bloque: nombrar aqui el constructor saltaria tambien el otro bloque.
    plugin = next(p for p in request.config.pluginmanager.get_plugins() if hasattr(p, "needs_posix"))
    if os.name != "posix" and plugin.needs_posix(block):
        pytest.skip("requiere POSIX: el sandbox acota con RLIMIT (modulo resource)")
    plan = json.dumps({"steps": [{"tool_name": "sql_query", "arguments": {"query": "SELECT id FROM orders"}, "reasoning": "leer"}]})
    calls: list[str] = []

    def fake_post(url: str, headers: dict[str, str], body: bytes, timeout: float) -> str:
        # Frontera externa: el modelo responde con un plan valido en formato Responses.
        calls.append(url)
        return json.dumps({"output": [{"type": "message", "content": [{"type": "output_text", "text": plan}]}]})

    monkeypatch.setattr(adapters, "_default_http_post", fake_post)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    namespace: dict[str, object] = {}
    exec(compile(block, f"README.md:python-{index + 1}", "exec"), namespace)
    if index == 1:
        result = namespace["result"]
        assert namespace["approved"] is True and len(calls) == 1
        assert getattr(result, "stdout") == "6"
