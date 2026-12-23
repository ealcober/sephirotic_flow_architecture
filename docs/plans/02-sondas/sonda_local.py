"""Mediciones locales del plan 02 (solo lectura).

    PYTHONPATH=src python docs/plans/02-sondas/sonda_local.py

PRED (escrita antes de medir):
- P5: un proceso puede anidar espacios de nombres de usuario hasta el limite del kernel (32). A partir
  de ahi os.unshare falla, y el sandbox con isolate_network=True termina con 125 y
  SFA_NETWORK_NOT_ISOLATED sin ejecutar el programa. Si el anidamiento no llega a fallar, el P5
  necesita otra forma de provocarlo.
- P11: la segunda validacion de Guevura cuesta una validacion mas por commit. Con un planificador
  simulado sera una fraccion apreciable del despacho (decenas de microsegundos); frente a una llamada
  real a un LLM (cientos de milisegundos) es despreciable. Si superase 1 ms, el challenge del P11
  tendria que plantear evitarla.
"""
from __future__ import annotations

import statistics
import subprocess
import sys
import time

from sfa_ai import (
    AgentPlan,
    AgentState,
    AstCodeSafetyGuard,
    CompositeGuevuraGuard,
    SqlReadOnlyGuard,
    SwarmOrchestrator,
    ToolAllowlistGuard,
    ToolCall,
)

NESTED = (
    "import os\n"
    "from sfa_ai import SubprocessPythonSandbox\n"
    "depth = 0\n"
    "try:\n"
    "    while depth < 64:\n"
    "        os.unshare(os.CLONE_NEWUSER)\n"
    "        depth += 1\n"
    "except OSError as exc:\n"
    "    print('unshare falla a profundidad', depth, 'errno', exc.errno)\n"
    "r = SubprocessPythonSandbox(isolate_network=True).execute_code('print(41 + 1)')\n"
    "print('sandbox:', r.success, r.returncode, repr(r.stdout), repr(r.stderr))\n"
)
proc = subprocess.run([sys.executable, "-c", NESTED], capture_output=True, text=True, timeout=120)
print("[P5]", (proc.stdout.strip() or proc.stderr.strip()[-300:]).replace("\n", " | "))


class Planner:
    def propose(self, goal: str, state: AgentState, feedback: tuple[str, ...] = ()) -> AgentPlan:
        return AgentPlan(
            goal,
            (
                ToolCall("sql_query", {"query": "SELECT id, total FROM orders WHERE total > 10"}),
                ToolCall("python_exec", {"code": "import math\nprint(math.gcd(48, 18))"}),
            ),
        )


guard = CompositeGuevuraGuard(
    rules=(
        ToolAllowlistGuard(frozenset({"sql_query", "python_exec"})),
        SqlReadOnlyGuard(allowed_tables=frozenset({"users", "orders"})),
        AstCodeSafetyGuard(),
    )
)
N = 300
dispatch_runs, validate_runs = [], []
for _ in range(5):
    swarm = SwarmOrchestrator(planner=Planner(), guard=guard)
    start = time.perf_counter()
    for i in range(N):
        assert swarm.execute_goal(f"g{i}")
    dispatch_runs.append((time.perf_counter() - start) / N * 1e6)
    state = swarm.state
    start = time.perf_counter()
    for _ in range(N):
        assert guard.validate(state, state).valid
    validate_runs.append((time.perf_counter() - start) / N * 1e6)
d, v = statistics.median(dispatch_runs), statistics.median(validate_runs)
print(
    f"[P11] despacho completo: mediana {d:.0f} us (min {min(dispatch_runs):.0f}, max {max(dispatch_runs):.0f}) | "
    f"una validacion de Guevura: mediana {v:.0f} us (min {min(validate_runs):.0f}, max {max(validate_runs):.0f}) | "
    f"la segunda validacion es el {100 * v / d:.0f} % del despacho con planificador simulado"
)
