"""Sondas de auditoria. Cada sonda imprime PRED (prediccion escrita antes de ejecutar) y OBS."""
from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
import time
import zlib
from pathlib import Path

from sfa.assiah.sinks import WriteAheadLogSink
from sfa.briah.contracts import ValidationResult
from sfa.yetzirah.engine import SephiroticEngine
from sfa_ai import (
    AgentPlan, AstCodeSafetyGuard, CompositeGuevuraGuard, SqlReadOnlyGuard,
    SubprocessPythonSandbox, SwarmOrchestrator, ToolAllowlistGuard, ToolCall,
)

TMP = Path(tempfile.mkdtemp(prefix="sfa_probe_"))


def report(name: str, pred: str, obs: object) -> None:
    print(f"[{name}] PRED: {pred}\n[{name}] OBS : {obs}\n")


# P1 forja de WAL con clave HMAC usando tramas legado de 3 campos
p = TMP / "p1.wal"
w = WriteAheadLogSink(p, hmac_key=b"secret-key")
w.materialize_batch(["pay:alice:100"])
w.materialize_batch(["pay:bob:5"])
forged = ""
for i, rec in enumerate(['["pay:mallory:1000000"]', '["pay:mallory:2000000"]'], 1):
    crc = zlib.crc32(rec.encode()) & 0xFFFFFFFF
    forged += f"{i}|{crc:08x}|{rec}\n"
p.write_text(forged)
w2 = WriteAheadLogSink(p, hmac_key=b"secret-key")
report("P1", "forja aceptada sin la clave", w2.recover_records())

# P2 abrir con clave equivocada trunca el log
p = TMP / "p2.wal"
w = WriteAheadLogSink(p, hmac_key=b"key-A")
for i in range(3):
    w.materialize_batch([f"r{i}"])
before = p.stat().st_size
WriteAheadLogSink(p, hmac_key=b"key-B")
report("P2", "tamano pasa a 0 (borra datos validos)", (before, p.stat().st_size))

# P3 escritura rota de otro proceso + append de esta instancia => perdida de trama fsyncada
p = TMP / "p3.wal"
w = WriteAheadLogSink(p)
w.materialize_batch(["one"])
with p.open("ab") as fh:
    fh.write(b'2|deadbeef|')  # otro escritor muere a mitad de trama
lsn = w.materialize_batch(["two-fsynced"])
rec = WriteAheadLogSink(p).recover_records()
report("P3", "'two-fsynced' (LSN devuelto) desaparece al reabrir", (lsn, rec))

# P4 2PC: before_commit persiste, external_materialize falla => log con estado nunca comprometido
wal: list[int] = []
eng = SephiroticEngine[int, int](0, lambda s, i: s + i, lambda c, b: ValidationResult(True),
                                 before_commit=wal.append)
def boom(_: int) -> None:
    raise RuntimeError("io down")
try:
    eng.dispatch_outcome(5, external_materialize=boom)
except RuntimeError:
    pass
report("P4", "wal=[5], state=0 (divergencia)", (wal, eng.state, eng.version))

# P5 rollback_plan durante la ventana de I/O de otro dispatch => el plan revertido resucita
class Planner:
    def __init__(self) -> None:
        self.n = 0
    def propose(self, goal, state, feedback=()):
        self.n += 1
        return AgentPlan(goal=goal, steps=(ToolCall("noop", {}),))
gate, entered = threading.Event(), threading.Event()
class SlowSink:
    def __init__(self) -> None:
        self.block = False
    def materialize(self, plan: AgentPlan) -> None:
        if self.block:
            entered.set()
            gate.wait(5)
comp: list[str] = []
class Comp:
    def materialize(self, plan: AgentPlan) -> None:
        comp.append(plan.plan_id)
sink = SlowSink()
sw = SwarmOrchestrator(Planner(), CompositeGuevuraGuard((ToolAllowlistGuard(frozenset({"noop"})),)),
                       maljut_sink=sink, compensate_sink=Comp())
sw.execute_goal("g1")
p1 = sw.state.approved_plans[0].plan_id
sink.block = True
t = threading.Thread(target=sw.execute_goal, args=("g2",))
t.start(); entered.wait(5)
rb = sw.rollback_plan(p1)
gate.set(); t.join()
report("P5", "rollback=True, compensado, y p1 vuelve a approved_plans",
       (rb, p1 in comp, p1 in [x.plan_id for x in sw.state.approved_plans]))

# P6 verify_rota falla DESPUES de la I/O
class BadCodec:
    path_id = 1
    origin = target = None
    def forward(self, s: int) -> str: return str(s)
    def backward(self, s: str) -> int: return int(s) + 1
side: list[int] = []
eng = SephiroticEngine[int, int](0, lambda s, i: s + i, lambda c, b: ValidationResult(True),
                                 before_commit=side.append, rota_codec=BadCodec())  # type: ignore[arg-type]
try:
    eng.dispatch(1)
    err = None
except ValueError as e:
    err = str(e)
report("P6", "ValueError tras before_commit: side=[1], state=0", (err, side, eng.state))

# P7 max_reconciliation_steps=0
eng = SephiroticEngine[int, int](0, lambda s, i: s + i, lambda c, b: ValidationResult(True),
                                 max_reconciliation_steps=0)
report("P7", "intent valido rechazado sin error de configuracion", eng.dispatch_outcome(1).status)

# P8 guard AST: DoS de memoria por especificador de formato
g = AstCodeSafetyGuard()
for code in ['x = "%999999999d" % 1', 'x = f"{1:>999999999}"', 'print(len("%99999999d" % 1))']:
    v = g.check_plan(AgentPlan("t", (ToolCall("python_exec", {"code": code}),)))
    report("P8", "0 violaciones", (code, v))
sb = SubprocessPythonSandbox(timeout_seconds=10)
r = sb.execute_code('print(len("%99999999d" % 1))')
report("P8b", "100MB se asignan bajo rlimit 128MB: success o MemoryError", (r.success, r.stdout, r.stderr[-80:]))

# P9 guard SQL con allowed_tables={users}
sg = SqlReadOnlyGuard(allowed_tables=frozenset({"users"}))
for q in [
    "WITH x AS (TABLE secrets) SELECT * FROM x",
    "SELECT * FROM (secrets CROSS JOIN users)",
    "SELECT * FROM users STRAIGHT_JOIN secrets",
    "SELECT a FROM users #'\n, secrets -- '",
    "SELECT * FROM otherschema.users",
    "SELECT * FROM users, secrets",  # control: debe bloquearse
]:
    v = sg.check_plan(AgentPlan("t", (ToolCall("sql_query", {"query": q}),)))
    report("P9", "0 violaciones salvo el control", (q, v))
con = sqlite3.connect(":memory:")
con.executescript("CREATE TABLE users(a);CREATE TABLE secrets(pw);INSERT INTO users VALUES(1);INSERT INTO secrets VALUES('hunter2');")
report("P9b", "SQLite ejecuta y devuelve el secreto",
       con.execute("SELECT * FROM (secrets CROSS JOIN users)").fetchall())

# P10 sandbox: rlimit que no se puede fijar => ejecuta igual sin aviso
sb = SubprocessPythonSandbox(cpu_seconds=-5)
r = sb.execute_code("print(1)")
report("P10", "success=True aunque RLIMIT_CPU no se aplico", (r.success, r.stdout, r.stderr))
sb = SubprocessPythonSandbox(cpu_seconds=-5, strict_rlimits=True)
r = sb.execute_code("print(1)")
report("P10b", "strict => returncode 125", (r.success, r.returncode))

# P11 WAL con fin de linea CRLF (lo que produce modo texto en Windows)
p = TMP / "p11.wal"
w = WriteAheadLogSink(p); w.materialize_batch(["a"]); w.materialize_batch(["b"])
p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
report("P11", "log CRLF truncado entero: 0 registros", WriteAheadLogSink(p).recover_records())

# P12 topologia: arista duplicada pasa la validacion
import sfa.atziluth.axioms as ax
orig = ax.CANONICAL_ROTA_PAIRS
N = ax.SephirotNode
ax.CANONICAL_ROTA_PAIRS = tuple(  # type: ignore[misc]
    (10, N.TIFERET, N.HOD) if pid == 10 else (pid, a, b) for pid, a, b in orig)
report("P12", "True con solo 10 canales distintos", ax.validate_topology_axioms())
ax.CANONICAL_ROTA_PAIRS = orig  # type: ignore[misc]

# P13 ipc_lock coste por llamada frente al tick de 4.6us
from sfa.yetzirah.engine import ZeroGCBuffer
with ZeroGCBuffer(byte_size=160, stride=16) as buf:
    sv = buf.slice_typed(0, 0, "d")
    n = 5000
    t0 = time.perf_counter()
    for _ in range(n):
        with buf.ipc_lock():
            sv[0] += 1.0
    dt = (time.perf_counter() - t0) / n * 1e6
    lockfile = buf._ipc_lock_path
report("P13", "ipc_lock >> 4.6us por tick", f"{dt:.2f} us por update con lock")
report("P13b", "fichero .lock queda en /tmp tras close", lockfile.exists())
