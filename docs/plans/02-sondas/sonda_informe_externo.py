"""Contraste de los cinco huecos que afirma un informe externo sobre la v1.2.0 (solo lectura).

    PYTHONPATH=src python docs/plans/02-sondas/sonda_informe_externo.py

Mide el estado anterior a la implementacion del plan 02 (commit f1ae0ef). Tras ella los cinco huecos
estan cerrados y los fijan `test_p15_*` a `test_p18_*`; `HarnessPolicyGate.execute`, que este script
llama, ya no existe.

PRED (escrita antes de medir): cada bloque imprime lo que el informe afirma (AFIRMA) y lo observado.
Un hueco se confirma solo si lo observado coincide; si no, la afirmacion se cae.
"""
from __future__ import annotations

import sqlite3
import subprocess
import sys

from sfa import GraphNode, NodeResult, RunContract, SephiroticGraphRuntime, StructuredDefect
from sfa_ai import AgentPlan, AgentState, HarnessPolicyGate, SqlReadOnlyGuard, SwarmOrchestrator, ToolCall, ToolSpec

contract = RunContract("t", frozenset({"search"}), frozenset({"corpus"}), 3, 1)

# G1. AFIRMA: un plan FINAL de un paso que lee una fuente prohibida converge con True.
handled: list[str] = []
gate = HarnessPolicyGate(contract, [ToolSpec("search", lambda a: handled.append("x") or "dato", frozenset({"query"}), "source")])


class Final:
    def propose(self, goal: str, state: AgentState, feedback: tuple[str, ...] = ()) -> AgentPlan:
        return AgentPlan(goal, (ToolCall("search", {"query": "q", "source": "secret_hr_salaries"}, "FINAL: listo"),))


ok, obs = SwarmOrchestrator.from_contract(contract, Final()).execute_with_observation("g", gate.execute)
print(f"[G1] converge={ok} | llamadas que llegaron al handler={len(handled)} | observacion={obs[0][:70]}")

# G2. AFIRMA: dos verificadores en la misma oleada con defectos distintos oscilan hasta EXHAUSTED.
def discover(c: RunContract, inputs: object, feedback: tuple[StructuredDefect, ...]) -> NodeResult:
    excluded = {d.locator for d in feedback}
    return NodeResult(payload=tuple(s for s in ("ok", "bad_a", "bad_b") if s not in excluded))


def verifier(bad: str):  # type: ignore[no-untyped-def]
    def run(c: RunContract, inputs, feedback) -> NodeResult:  # type: ignore[no-untyped-def]
        if bad in inputs["discover"].payload:
            return NodeResult(defects=(StructuredDefect("STALE", bad, "excluir"),), invalidate=("discover",))
        return NodeResult(payload="ok")
    return run


for rewinds in (2, 8):
    r = SephiroticGraphRuntime(contract, [
        GraphNode("discover", discover),
        GraphNode("ver_a", verifier("bad_a"), depends_on=("discover",), may_invalidate=("discover",)),
        GraphNode("ver_b", verifier("bad_b"), depends_on=("discover",), may_invalidate=("discover",)),
    ], max_graph_rewinds=rewinds).run()
    print(f"[G2] max_graph_rewinds={rewinds}: estado={r.status} rondas={r.rewinds} ejecuciones={dict(r.executions)}")

# G3a. AFIRMA: una segunda llamada a run() no ejecuta nada.
rt = SephiroticGraphRuntime(contract, [GraphNode("a", lambda c, i, f: NodeResult(payload="A"))])
first, second = rt.run(), rt.run()
print(f"[G3a] ejecuciones tras 1.er run={first.executions} tras 2.o run={second.executions}")

# G3b. AFIRMA: produces=tuple[str, ...] tumba el grafo con TypeError.
try:
    r = SephiroticGraphRuntime(contract, [GraphNode("a", lambda c, i, f: NodeResult(payload=("x",)), produces=tuple[str, ...])]).run()  # type: ignore[arg-type]
    print("[G3b] estado:", r.status, [d.code for d in r.defects])
except TypeError as exc:
    print("[G3b] TypeError fuera del grafo:", str(exc)[:70])

# G3c. AFIRMA: el hash de un payload con frozenset cambia entre procesos.
code = ("from sfa import GraphNode, NodeResult, RunContract, SephiroticGraphRuntime\n"
        "c = RunContract('t', frozenset(), frozenset(), 3, 1)\n"
        "r = SephiroticGraphRuntime(c, [GraphNode('a', lambda c, i, f: NodeResult(payload=frozenset({'alfa', 'beta', 'gamma', 'delta'})))]).run()\n"
        "print(r.artifacts[0].content_hash[:12])\n")
hashes = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={"PYTHONPATH": "src", "PYTHONHASHSEED": seed}).stdout.strip() for seed in ("1", "2", "3")}
print(f"[G3c] hashes distintos del mismo payload con 3 semillas: {len(hashes)}")

# G4. AFIRMA: palabras reservadas entrecomilladas saltan la lista de tablas; y un falso positivo con last_join.
guard = SqlReadOnlyGuard(allowed_tables=frozenset({"users"}), max_tables=2)
db = sqlite3.connect(":memory:")
db.executescript('CREATE TABLE users(id, last_join); CREATE TABLE secrets(secret); CREATE TABLE "order"(secret_amount);'
                 "INSERT INTO users VALUES (1, 2); INSERT INTO secrets VALUES ('S'); INSERT INTO \"order\" VALUES (99);")
for q in ('SELECT secrets.secret FROM users AS "where", secrets', 'SELECT secret_amount FROM "order"', "SELECT last_join, id FROM users"):
    errors = guard.check_plan(AgentPlan("t", (ToolCall("sql_query", {"query": q}),)))
    try:
        rows = db.execute(q).fetchall()
    except sqlite3.Error as exc:
        rows = f"SQLite la rechaza: {exc}"
    print(f"[G4] {q!r}: guard={errors or 'ACEPTA'} | SQLite devuelve {rows}")
