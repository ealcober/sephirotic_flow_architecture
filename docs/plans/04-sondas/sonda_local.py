"""Plan 04: mediciones locales de P1 y P3, de solo lectura. Mide el estado de `1301f78`.

Todo lo que escribe va a una carpeta temporal que se borra al terminar. Desde la raiz:

    PYTHONPATH=src python docs/plans/04-sondas/sonda_local.py > docs/plans/04-sondas/sonda_local.out

P1 compara `IdempotentActionLog` tal como esta con un prototipo del remedio, definido aqui mismo
sobre subclases (no toca `src/`): la decision se toma con una comparacion de la cabeza del WAL
(LSN y hash de cola) bajo su cerrojo exclusivo, y ante una cabeza ajena se relee el log entero.

PRED (escritas antes de medir):
- P1a. Dos instancias en un proceso, la misma accion: hoy 2 efectos; con el prototipo, 1.
- P1b. Dos procesos que ejecutan las mismas 300 acciones a la vez: hoy cerca de 600 efectos (cada
  proceso decide con lo que leyo al abrir); con el prototipo, exactamente 300. En los dos casos el
  log se reabre sin WalIntegrityError y las 300 acciones constan como `committed`.
- P1c. Coste de `execute` sin escrituras ajenas: el prototipo cuesta lo mismo que hoy (una
  comparacion mas, O(1)); diferencia por debajo del 20 %.
- P1d. Coste con dos instancias que se alternan accion a accion: cada `execute` relee el log
  entero, asi que el coste por accion crece con el numero de acciones (lineal). Si no crece, el
  prototipo no esta releyendo y no es correcto.
- P3. El primer bloque `python` del README se ejecuta y sus `assert` pasan. El segundo se ejecuta
  entero con un transporte HTTP falso que devuelve un plan valido: `execute_goal` devuelve True y
  el sandbox imprime `6`.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zlib
from collections.abc import Callable, Sequence
from pathlib import Path

from sfa.assiah.sinks import IdempotentActionLog, WriteAheadLogSink

ROOT = Path(__file__).resolve().parents[3]
Head = tuple[int, str]


class HeadMismatch(RuntimeError):
    pass


class ProtoWal(WriteAheadLogSink):
    """Prototipo: lectura con cabeza atomica y anadido condicionado a la cabeza esperada."""

    def recover_with_head(self) -> tuple[list[str], Head]:
        with self._exclusive_file_lock():
            count, _, tail, batches = self._scan_locked(collect=True)
            self._lsn, self._last_hash = count, tail
            self._refresh_stat_locked()
            return [r for batch in batches for r in batch], (count, tail)

    def append_if_head(self, records: Sequence[str], expected: Head) -> Head:
        payload = json.dumps(list(records), ensure_ascii=False, separators=(",", ":"))
        crc = zlib.crc32(payload.encode("utf-8")) & 0xFFFFFFFF
        with self._exclusive_file_lock():
            current = None
            if self._path.exists():
                st = self._path.stat()
                current = (st.st_ino, st.st_size)
            if current != self._known_stat:
                self._lsn, self._last_hash = self._read_tail_state()
            if (self._lsn, self._last_hash) != expected:
                raise HeadMismatch
            next_lsn = self._lsn + 1
            chain = self._compute_chain_digest(next_lsn, self._last_hash, payload)
            with self._path.open("ab") as fh:
                fh.write(f"{next_lsn}|{crc:08x}|{chain}|{payload}\n".encode("utf-8"))
                fh.flush()
                if self._sync_mode == "always":
                    os.fsync(fh.fileno())
            self._lsn, self._last_hash = next_lsn, chain
            self._refresh_stat_locked()
            return next_lsn, chain


class ProtoLog(IdempotentActionLog):
    """Prototipo: decide sobre el fichero, no sobre la memoria."""

    def __init__(self, wal: ProtoWal) -> None:
        super().__init__(wal)
        self._pwal = wal
        self._reload()

    def _reload(self) -> None:
        records, self._head = self._pwal.recover_with_head()
        self._states.clear()
        self._approvals.clear()
        for record in records:
            self._apply(record)

    def _write(self, action_id: str, phase: str, guard: Callable[[], bool]) -> bool:
        record = self._encode(action_id, phase, None)
        while True:
            if not guard():
                return False
            try:
                self._head = self._pwal.append_if_head([record], self._head)
            except HeadMismatch:
                self._reload()
                continue
            self._apply(record)
            return True

    def execute(self, action_id: str, effect: Callable[[str], None]) -> bool:
        with self._lock:
            if not self._write(action_id, "PREPARED", lambda: self.state(action_id) == "absent"):
                return False
        effect(action_id)
        with self._lock:
            self._write(action_id, "COMMITTED", lambda: True)
        return True


def make(variant: str, path: Path, sync: str = "always") -> IdempotentActionLog:
    if variant == "hoy":
        return IdempotentActionLog(WriteAheadLogSink(path, sync_mode=sync))  # type: ignore[arg-type]
    return ProtoLog(ProtoWal(path, sync_mode=sync))  # type: ignore[arg-type]


def worker(variant: str, wal: str, out: str, start: str, count: int) -> None:
    log = make(variant, Path(wal))
    while not Path(start).exists():
        time.sleep(0.001)

    def effect(action_id: str) -> None:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(action_id + "\n")

    for i in range(count):
        log.execute(f"a{i}", effect)


def p1(tmp: Path) -> None:
    print("== P1. Dos instancias de IdempotentActionLog sobre el mismo fichero")
    for variant in ("hoy", "prototipo"):
        path = tmp / f"p1a-{variant}.wal"
        first, second = make(variant, path), make(variant, path)
        ran: list[str] = []
        results = (first.execute("x", ran.append), second.execute("x", ran.append))
        print(f"  a) {variant:9s} dos instancias, una accion: execute -> {results}, efectos = {len(ran)}")

    count = 300
    for variant in ("hoy", "prototipo"):
        wal, out, start = tmp / f"p1b-{variant}.wal", tmp / f"p1b-{variant}.out", tmp / f"p1b-{variant}.start"
        args = [sys.executable, __file__, "worker", variant, str(wal), str(out), str(start), str(count)]
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        procs = [subprocess.Popen(args, env=env) for _ in range(2)]
        time.sleep(1.0)  # los dos abren el log antes de empezar
        start.touch()
        codes = [p.wait(timeout=300) for p in procs]
        effects = out.read_text(encoding="utf-8").split()
        duplicated = len(effects) - len(set(effects))
        reopened = make(variant, wal)
        committed = sum(reopened.state(f"a{i}") == "committed" for i in range(count))
        print(f"  b) {variant:9s} dos procesos, {count} acciones: codigos {codes}, efectos = {len(effects)},"
              f" acciones repetidas = {duplicated}, committed al reabrir = {committed}")

    n = 2000
    for variant in ("hoy", "prototipo"):
        log = make(variant, tmp / f"p1c-{variant}.wal", sync="deferred")
        t0 = time.perf_counter()
        for i in range(n):
            log.execute(f"a{i}", lambda _id: None)
        per = (time.perf_counter() - t0) / n * 1e6
        print(f"  c) {variant:9s} {n} acciones, una instancia, sin fsync: {per:.1f} us por execute")

    for n in (200, 400):
        path = tmp / f"p1d-{n}.wal"
        logs = (make("prototipo", path, sync="deferred"), make("prototipo", path, sync="deferred"))
        t0 = time.perf_counter()
        for i in range(n):
            logs[i % 2].execute(f"a{i}", lambda _id: None)
        per = (time.perf_counter() - t0) / n * 1e6
        print(f"  d) prototipo dos instancias alternas, {n} acciones, sin fsync: {per:.1f} us por execute")


def p3() -> None:
    print("== P3. Bloques python del README")
    import sfa_ai.adapters as adapters

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)```", readme, flags=re.S)
    print(f"  bloques python: {len(blocks)}")
    exec(compile(blocks[0], "README.md:bloque-1", "exec"), {})
    print("  bloque 1: se ejecuta y sus assert pasan")

    plan = json.dumps({"steps": [{"tool_name": "sql_query", "arguments": {"query": "SELECT id FROM orders"}, "reasoning": "leer"}]})
    calls: list[str] = []

    def fake_post(url: str, headers: dict[str, str], body: bytes, timeout: float) -> str:
        calls.append(url)
        return json.dumps({"output": [{"type": "message", "content": [{"type": "output_text", "text": plan}]}]})

    original, had_key = adapters._default_http_post, "OPENAI_API_KEY" in os.environ
    adapters._default_http_post = fake_post
    os.environ.setdefault("OPENAI_API_KEY", "sk-test")
    try:
        ns: dict[str, object] = {}
        exec(compile(blocks[1], "README.md:bloque-2", "exec"), ns)
    finally:
        adapters._default_http_post = original
        if not had_key:
            del os.environ["OPENAI_API_KEY"]
    print(f"  bloque 2 con transporte falso: approved = {ns['approved']}, llamadas HTTP = {len(calls)}, sandbox = {ns['result']}")


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "worker":
        worker(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], int(sys.argv[6]))
        return 0
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    print("commit:", commit, "| python", sys.version.split()[0])
    tmp = Path(tempfile.mkdtemp(prefix="sfa-plan04-"))
    try:
        p1(tmp)
        p3()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("carpeta temporal borrada")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
