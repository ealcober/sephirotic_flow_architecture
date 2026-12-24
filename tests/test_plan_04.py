"""Tests del plan 04 (docs/plans/04-hallazgos-tras-v1.3.0.md), agrupados por punto."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from sfa.assiah.sinks import IdempotentActionLog, WalHeadMismatch, WriteAheadLogSink

SRC = Path(__file__).resolve().parents[1] / "src"


# ---------------------------------------------------------------- P1: varias instancias sobre un log
def test_p1_two_instances_execute_an_action_once(tmp_path: Path) -> None:
    path = tmp_path / "actions.wal"
    first, second = IdempotentActionLog(WriteAheadLogSink(path)), IdempotentActionLog(WriteAheadLogSink(path))
    ran: list[str] = []
    assert first.execute("x", ran.append) is True
    assert second.execute("x", ran.append) is False  # la segunda instancia ve el registro de la primera
    assert ran == ["x"] and second.state("x") == "committed"


_WORKER = (
    "import sys, time\n"
    "from pathlib import Path\n"
    "from sfa.assiah.sinks import IdempotentActionLog, WriteAheadLogSink\n"
    "wal, out, start, count = sys.argv[1], sys.argv[2], Path(sys.argv[3]), int(sys.argv[4])\n"
    "log = IdempotentActionLog(WriteAheadLogSink(Path(wal)))\n"
    "while not start.exists():\n"
    "    time.sleep(0.001)\n"
    "def effect(action_id):\n"
    "    with open(out, 'a', encoding='utf-8') as fh:\n"
    "        fh.write(action_id + '\\n')\n"
    "for i in range(count):\n"
    "    log.execute(f'a{i}', effect)\n"
)


def test_p1_two_processes_execute_each_action_once(tmp_path: Path) -> None:
    wal, out, start, count = tmp_path / "actions.wal", tmp_path / "effects.txt", tmp_path / "start", 100
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    args = [sys.executable, "-c", _WORKER, str(wal), str(out), str(start), str(count)]
    procs = [subprocess.Popen(args, env=env) for _ in range(2)]
    time.sleep(1.0)  # los dos abren el log antes de empezar
    start.touch()
    assert [p.wait(timeout=120) for p in procs] == [0, 0]
    effects = out.read_text(encoding="utf-8").split()
    assert sorted(effects) == sorted(f"a{i}" for i in range(count))  # cada accion, una sola vez
    reopened = IdempotentActionLog(WriteAheadLogSink(wal))
    assert all(reopened.state(f"a{i}") == "committed" for i in range(count))


def test_p1_stale_instance_resolves_and_compacts_foreign_actions(tmp_path: Path) -> None:
    path = tmp_path / "actions.wal"
    stale = IdempotentActionLog(WriteAheadLogSink(path))
    other = IdempotentActionLog(WriteAheadLogSink(path))
    ran: list[str] = []
    assert other.execute("x", ran.append) is True

    def boom(action_id: str) -> None:
        raise RuntimeError("el destino no respondio")

    with pytest.raises(RuntimeError):
        other.execute("y", boom)  # `y` queda en duda
    stale.resolve("y", committed=True)  # la instancia desfasada la ve al releer
    assert stale.compact() == 2
    reopened = IdempotentActionLog(WriteAheadLogSink(path))
    assert (reopened.state("x"), reopened.state("y")) == ("committed", "committed")


def test_p1_append_if_head_rejects_a_foreign_head(tmp_path: Path) -> None:
    path = tmp_path / "log.wal"
    wal = WriteAheadLogSink(path)
    old = wal.head()
    WriteAheadLogSink(path).materialize("ajeno")  # otro escritor anade
    size = path.stat().st_size
    with pytest.raises(WalHeadMismatch):
        wal.append_if_head(["mio"], old)
    assert path.stat().st_size == size  # no se escribio nada
    with pytest.raises(WalHeadMismatch):
        wal.compact(["mio"], expected_head=old)
    assert path.stat().st_size == size
    records, head = wal.recover_with_head()
    assert records == ["ajeno"] and head == wal.head()
    new = wal.append_if_head(["mio"], head)
    assert new == wal.head() and new[0] == 2
    assert WriteAheadLogSink(path).recover_records() == ["ajeno", "mio"]
