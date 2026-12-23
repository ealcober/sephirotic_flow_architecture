"""Verificacion por reversion real de los tests del plan 01, sobre una copia exportada del indice.

Uso, desde la raiz del repositorio:
    git checkout-index -a --prefix=/tmp/sfa-rev/
    python docs/plans/01-sondas/reversiones.py /tmp/sfa-rev "$(command -v python)"

PRED (escrita antes de medir): cada mutacion retira la logica de produccion de un punto, y los
tests de ese punto deben FALLAR con ella puesta. Un 'NO DETECTADA' es un test que no fija su
punto. El arbol de trabajo del repositorio no se toca: todo ocurre en la copia.

El P28 no lleva mutacion: sus tests ejercitan un guard que este plan no modifica.
"""
import subprocess
import sys
from pathlib import Path

BASE = Path(sys.argv[1])
PY = sys.argv[2]

M: list[tuple[str, str, str, str, list[str]]] = [
    ("P1", "src/sfa_ai/reconciler.py", "            max_reflection_steps=contract.max_attempts,\n            stall_patience=1,\n", "            stall_patience=1,\n", ["tests/test_plan_01.py", "-k", "p01"]),
    ("P1b", "src/sfa/briah/contracts.py", '        if self.max_attempts < 1:\n            raise ValueError("max_attempts debe ser mayor que cero.")\n', "", ["tests/test_plan_01.py", "-k", "p01"]),
    ("P2", "src/sfa/briah/contracts.py", 'StructuredDefect("INVARIANT_VIOLATION", msg, msg) for msg', 'StructuredDefect("INVARIANT_VIOLATION", "root", msg) for msg', ["tests/test_plan_01.py", "-k", "p02"]),
    ("P3-blocked", "src/sfa/yetzirah/engine.py", "                    if any(d.is_blocking for d in defects):\n", "                    if False:\n", ["tests/test_plan_01.py", "-k", "p03"]),
    ("P3-stall", "src/sfa/yetzirah/engine.py", "                    patience = self._stall_patience\n", "                    patience = None\n", ["tests/test_plan_01.py", "-k", "p03"]),
    ("P4", "src/sfa/yetzirah/engine.py", "                        if committed is not candidate_to_commit:\n", "                        if False:\n", ["tests/test_plan_01.py", "-k", "p04"]),
    ("P5", "src/sfa_ai/models.py", '            attempts_remaining=int(raw["attempts_remaining"]),\n', "            attempts_remaining=0,\n", ["tests/test_plan_01.py", "-k", "p05"]),
    ("P6-source", "src/sfa_ai/harness.py", "            if source not in self._contract.allowed_sources:\n", "            if False:\n", ["tests/test_plan_01.py", "-k", "p06"]),
    ("P6-budget", "src/sfa_ai/harness.py", "            if self._used >= self._contract.max_tool_calls:\n", "            if False:\n", ["tests/test_plan_01.py", "-k", "p06"]),
    ("P7", "src/sfa_ai/reconciler.py", 'else f"{goal}\\n{render_untrusted_observations(observations)}"', 'else f"{goal}\\nOBSERVACIONES_PREVIAS:\\n" + "\\n".join(observations)', ["tests/test_plan_01.py", "-k", "p07"]),
    ("P8", "src/sfa_ai/sandbox.py", "                    if len(out[key.fd]) > self._max_output_bytes:\n", "                    if False:\n", ["tests/test_plan_01.py", "-k", "p08"]),
    ("P9", "src/sfa_ai/sandbox.py", '        ) if self._isolate_network else ""\n', '        ) if False else ""\n', ["tests/test_plan_01.py", "-k", "p09"]),
    ("P10", "src/sfa/assiah/sinks.py", '        if self.state(action_id) != "absent":\n            return False\n', "", ["tests/test_plan_01.py", "-k", "p10"]),
    ("P11", "src/sfa/assiah/sinks.py", 'parsed = self._parse_frame(lines[-1] + b"\\n", expected_prev_hash=prev_hash)', 'parsed = self._parse_frame(lines[-1] + b"\\n")', ["tests/test_plan_01.py", "-k", "p11"]),
    ("P12", "src/sfa/assiah/sinks.py", "                if parsed is None or parsed[0] != count + 1:\n", "                if parsed is None:\n", ["tests/test_plan_01.py", "-k", "p12"]),
    ("P13", "src/sfa/atziluth/axioms.py", "            if src not in forward or dst not in flow_ancestors(forward, src):\n", "            if src not in forward:\n", ["tests/test_plan_01.py", "-k", "p13"]),
    ("P14-wave", "src/sfa/yetzirah/graph.py", "                results = list(pool.map(self._call, ready))\n", "                results = [self._call(n) for n in ready]\n", ["tests/test_plan_01.py", "-k", "p14"]),
    ("P14-type", "src/sfa/yetzirah/graph.py", "        if result.payload is None or not isinstance(result.payload, node.produces):\n", "        if result.payload is None:\n", ["tests/test_plan_01.py", "-k", "p14"]),
    ("P15-selective", "src/sfa/yetzirah/graph.py", "        affected = frozenset({node_id}) | self._dependents[node_id]\n", "        affected = frozenset(self._status)\n", ["tests/test_plan_01.py", "-k", "p15"]),
    ("P15-bound", "src/sfa/yetzirah/graph.py", "            if self._rewinds > self._max_rewinds:\n", "            if self._rewinds > self._max_rewinds + 1:\n", ["tests/test_plan_01.py", "-k", "p15"]),
    ("P16", "src/sfa/yetzirah/graph.py", "            if self._status[n] is not NodeStatus.VALID:\n", "            if False:\n", ["tests/test_plan_01.py", "-k", "p16_approval or p16_package or p16_non_blocking"]),
    ("P18", "src/sfa/yetzirah/graph.py", "            self._emit(node_id, used, \"none\", result.defects, ControllerDecision.INVALIDATE_UPSTREAM)\n", "", ["tests/test_plan_01.py", "-k", "p18"]),
    ("P17", "examples/ex07_research_graph_pipeline/main.py", "            if corpus[source].stale\n", "            if False\n", ["tests/test_examples.py", "-k", "ex07"]),
    ("P19", "examples/ex07_research_graph_pipeline/main.py", "            if corpus[source].stale\n", "            if False\n", ["tests/test_workflow_regression.py"]),
    ("P20", "src/sfa_ai/models.py", '        object.__setattr__(self, "arguments", MappingProxyType(dict(self.arguments)))\n', "        pass\n", ["tests/test_plan_01.py", "-k", "p20"]),
    ("P21", "src/sfa_ai/adapters.py", "            if len(raw) > MAX_HTTP_RESPONSE_BYTES:\n", "            if False:\n", ["tests/test_plan_01.py", "-k", "p21_http_response"]),
    ("P21-error", "src/sfa_ai/adapters.py", "exc.read(MAX_HTTP_RESPONSE_BYTES).decode", "exc.read().decode", ["tests/test_plan_01.py", "-k", "p21_http_error"]),
    ("P22", "src/sfa_ai/reconciler.py", "                    except Exception as comp:\n", "                    except ZeroDivisionError as comp:\n", ["tests/test_plan_01.py", "-k", "p22_compensation"]),
    ("P23", "src/sfa/yetzirah/engine.py", '.open("a+b" if create else "r+b")', '.open("a+b")', ["tests/test_plan_01.py", "-k", "p23"]),
    ("P25", "examples/ex03_zero_gc_game_loop/main.py", '    "        with buf.ipc_lock():\\n"\n    "            cell[0] += 1.0\\n"\n', '    "        cell[0] += 1.0\\n"\n', ["tests/test_examples.py", "-k", "ex03"]),
    ("P27", "src/sfa_ai/sandbox.py", "        if not _POSIX:\n", "        if False:\n", ["tests/test_plan_01.py", "-k", "p27_sandbox"]),
    ("P27-conftest", "tests/conftest.py", '    return needs_posix(source + "".join(inspect.getsource(helper) for helper in helpers))\n', "    return needs_posix(source)\n", ["tests/test_plan_01.py", "-k", "p27_needs"]),
]

bad = 0
for name, rel, old, new, target in M:
    path = BASE / rel
    original = path.read_text(encoding="utf-8")
    if original.count(old) != 1:
        print(f"[{name}] ABORTA: {original.count(old)} coincidencias en {rel}")
        bad += 1
        continue
    path.write_text(original.replace(old, new), encoding="utf-8")
    try:
        proc = subprocess.run(
            [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *target],
            cwd=BASE, capture_output=True, text=True, timeout=120,
            env={"PYTHONPATH": "src:.", "PATH": "/usr/bin:/bin", "HOME": str(BASE)},
        )
    finally:
        path.write_text(original, encoding="utf-8")
    tail = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr.strip()[-120:]
    detected = proc.returncode == 1
    bad += not detected
    print(f"[{name}] {'detectada' if detected else 'NO DETECTADA'} (rc={proc.returncode}) {tail}")
print(f"\nmutaciones: {len(M)} | no detectadas o abortadas: {bad}")
