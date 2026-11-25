"""Tanda de challenge (solo lectura sobre el repo). Cada bloque: PRED escrita antes de ejecutar."""
from __future__ import annotations

import datetime
import fcntl
import sqlite3
import sys
import tempfile
import threading
import time
from pathlib import Path

from sfa.assiah.sinks import WriteAheadLogSink
from sfa_ai import (AgentPlan, AstCodeSafetyGuard, CompositeGuevuraGuard, SqlReadOnlyGuard,
                    SubprocessPythonSandbox, SwarmOrchestrator, ToolAllowlistGuard, ToolCall)

TMP = Path(tempfile.mkdtemp(prefix="sfa_ch_"))


def rep(name: str, pred: str, obs: object) -> None:
    print(f"[{name}] PRED: {pred}\n[{name}] OBS : {obs}\n")


# C1 recover_batches deja _last_hash obsoleto (punto 21)
p = TMP / "c1.wal"
a, b = WriteAheadLogSink(p), WriteAheadLogSink(p)
a.materialize_batch(["a1"])
b.materialize_batch(["b1"])
a.recover_batches()           # refresca _known_stat y _lsn, no _last_hash
a.materialize_batch(["a2"])   # encadena sobre el hash de a1, no de b1
rep("C1", "al reabrir se pierde a2 (cadena rota)", WriteAheadLogSink(p).recover_records())

# C2 guard SQL: comentario '--' sin espacio (MySQL lo lee como doble negacion) y FROM (t)
sg = SqlReadOnlyGuard(allowed_tables=frozenset({"users"}))
for q in ["SELECT 1 --1 FROM secrets", "SELECT * FROM (secrets)", "SELECT a, (b + 1) AS c FROM users"]:
    rep("C2", "0 violaciones en los tres (el tercero es legitimo)",
        (q, sg.check_plan(AgentPlan("t", (ToolCall("sql_query", {"query": q}),)))))
con = sqlite3.connect(":memory:")
con.executescript("CREATE TABLE secrets(pw);INSERT INTO secrets VALUES('hunter2');")
rep("C2b", "SQLite acepta FROM (secrets)", con.execute("SELECT * FROM (secrets)").fetchall())

# C3 strftime con ancho: el guard lo acepta; se mide si glibc respeta el ancho
g = AstCodeSafetyGuard()
code = 'import datetime\nx = datetime.date(2020, 1, 1).strftime("%9999Y")\nprint(len(x))'
rep("C3", "0 violaciones", g.check_plan(AgentPlan("t", (ToolCall("python_exec", {"code": code}),))))
rep("C3b", "longitud 9999 si glibc respeta el ancho; 4 si no",
    len(datetime.date(2020, 1, 1).strftime("%9999Y")))

# C4 sandbox estricto en Linux: los limites se aplican y el test existente seguiria pasando
sb = SubprocessPythonSandbox(timeout_seconds=2.0, max_memory_mb=128, strict_rlimits=True)
r = sb.execute_code("import math\nprint(int(math.sqrt(169)))")
rep("C4", "success=True stdout=13 con strict=True", (r.success, r.stdout, r.returncode))

# C5 ipc_lock con descriptor cacheado
lockp = TMP / "c5.lock"
fh = lockp.open("a+b")
n = 20000
t0 = time.perf_counter()
for _ in range(n):
    fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
rep("C5", "< 2 us por par lock/unlock con fd cacheado", f"{(time.perf_counter() - t0) / n * 1e6:.2f} us")
fh.close()

# C6 parche candidato del punto 7: _io_lock en abort_unmaterialized_commit (en memoria)
from sfa.yetzirah import engine as E  # noqa: E402

_orig = E.SephiroticEngine.abort_unmaterialized_commit


def _abort_locked(self, *args, **kw):  # type: ignore[no-untyped-def]
    with self._io_lock:
        return _orig(self, *args, **kw)


E.SephiroticEngine.abort_unmaterialized_commit = _abort_locked  # type: ignore[method-assign]


class Planner:
    def propose(self, goal, state, feedback=()):  # type: ignore[no-untyped-def]
        return AgentPlan(goal=goal, steps=(ToolCall("noop", {}),))


gate, entered = threading.Event(), threading.Event()


class SlowSink:
    block = False

    def materialize(self, plan):  # type: ignore[no-untyped-def]
        if self.block:
            entered.set()
            gate.wait(5)


comp: list[str] = []


class Comp:
    def materialize(self, plan):  # type: ignore[no-untyped-def]
        comp.append(plan.plan_id)


sink = SlowSink()
sw = SwarmOrchestrator(Planner(), CompositeGuevuraGuard((ToolAllowlistGuard(frozenset({"noop"})),)),
                       maljut_sink=sink, compensate_sink=Comp())
sw.execute_goal("g1")
p1 = sw.state.approved_plans[0].plan_id
sink.block = True
t = threading.Thread(target=sw.execute_goal, args=("g2",))
t.start()
entered.wait(5)
res: list[bool] = []
rt = threading.Thread(target=lambda: res.append(sw.rollback_plan(p1)))
rt.start()
time.sleep(0.2)
rep("C6a", "rollback espera (bloqueado por _io_lock) mientras la I/O sigue abierta", rt.is_alive())
gate.set()
t.join()
rt.join(5)
rep("C6b", "rollback=True y p1 fuera de approved_plans; g2 sigue dentro",
    (res, p1 in [x.plan_id for x in sw.state.approved_plans], [x.goal for x in sw.state.approved_plans]))
E.SephiroticEngine.abort_unmaterialized_commit = _orig  # type: ignore[method-assign]
print("python", sys.version.split()[0])
