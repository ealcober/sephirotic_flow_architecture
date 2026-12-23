"""Los comandos del README se ejecutan tal como estan escritos (plan 02, P1)."""
from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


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
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    proc = subprocess.run(
        [sys.executable, *shlex.split(command)[1:]], cwd=ROOT, env=env, capture_output=True, text=True, timeout=300
    )
    assert proc.returncode == 0, proc.stderr[-600:]


def test_readme_examples_exist() -> None:
    # Cada ejemplo que el README nombra existe y tiene su main.py.
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    named = sorted(set(re.findall(r"\bex(\d\d)(?!\d)", readme)))  # ex07 y ex07_research_graph_pipeline
    assert len(named) >= 8
    for number in named:
        matches = list((ROOT / "examples").glob(f"ex{number}_*/main.py"))
        assert len(matches) == 1, f"ex{number}"
