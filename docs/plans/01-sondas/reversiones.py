"""Verificacion por reversion real de los tests del plan 01, sobre una copia exportada del indice.

Uso, desde la raiz del repositorio:
    git checkout-index -a --prefix=/tmp/sfa-rev/
    python docs/plans/01-sondas/reversiones.py /tmp/sfa-rev "$(command -v python)"

PRED (escrita antes de medir): cada mutacion retira la logica de produccion de un punto, y los
tests de ese punto deben FALLAR con ella puesta. Un 'NO DETECTADA' es un test que no fija su
punto. El arbol de trabajo del repositorio no se toca: todo ocurre en la copia.

El P28 no lleva mutacion: sus tests ejercitan un guard que este plan no modifica.
La segunda tanda cubre ramas secundarias y casos limite de cada punto. La tercera, las del plan 02;
el P4 de ese plan no lleva mutacion: su rama solo existe en Windows.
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
    ("P10", "src/sfa/assiah/sinks.py", 'lambda: self.state(action_id) == "absent"', "lambda: True", ["tests/test_plan_01.py", "-k", "p10"]),
    ("P11", "src/sfa/assiah/sinks.py", 'parsed = self._parse_frame(lines[-1] + b"\\n", expected_prev_hash=prev_hash)', 'parsed = self._parse_frame(lines[-1] + b"\\n")', ["tests/test_plan_01.py", "-k", "p11"]),
    ("P12", "src/sfa/assiah/sinks.py", "                if parsed is None or parsed[0] != count + 1:\n", "                if parsed is None:\n", ["tests/test_plan_01.py", "-k", "p12"]),
    ("P13", "src/sfa/atziluth/axioms.py", "            if src not in forward or dst not in flow_ancestors(forward, src):\n", "            if src not in forward:\n", ["tests/test_plan_01.py", "-k", "p13"]),
    ("P14-wave", "src/sfa/yetzirah/graph.py", "                results = list(pool.map(self._call, ready))\n", "                results = [self._call(n) for n in ready]\n", ["tests/test_plan_01.py", "-k", "p14"]),
    ("P14-type", "src/sfa/yetzirah/graph.py", "        if result.payload is None or not isinstance(result.payload, node.produces):\n", "        if result.payload is None:\n", ["tests/test_plan_01.py", "-k", "p14"]),
    ("P15-selective", "src/sfa/yetzirah/graph.py", "        affected = frozenset({node_id}) | self._dependents[node_id]\n", "        affected = frozenset(self._status)\n", ["tests/test_plan_01.py", "-k", "p15"]),
    ("P15-bound", "src/sfa/yetzirah/graph.py", "            if self._rewinds >= self._max_rewinds:\n", "            if self._rewinds > self._max_rewinds:\n", ["tests/test_plan_01.py", "-k", "p15"]),
    ("P16", "src/sfa/yetzirah/graph.py", "            if self._status[n] is not NodeStatus.VALID:\n", "            if False:\n", ["tests/test_plan_01.py", "-k", "p16_approval or p16_package or p16_non_blocking"]),
    ("P18", "src/sfa/yetzirah/graph.py", "                self._add_work_orders(target, result.defects)\n            self._emit(node_id, used, \"none\", result.defects, ControllerDecision.INVALIDATE_UPSTREAM)\n            return True\n        if result.payload", "                self._add_work_orders(target, result.defects)\n            return True\n        if result.payload", ["tests/test_plan_01.py", "-k", "p18"]),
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
    # --- segunda tanda (revision): ramas secundarias y casos limite
    ("P1-hash", "src/sfa/briah/contracts.py", '            "goal": self.goal,\n', "", ["tests/test_plan_01.py", "-k", "p01"]),
    ("P1-task", "src/sfa/briah/contracts.py", "        if not self.task_id:\n", "        if False:\n", ["tests/test_plan_01.py", "-k", "p01"]),
    ("P1-calls", "src/sfa/briah/contracts.py", "        if self.max_tool_calls < 0:\n", "        if False:\n", ["tests/test_plan_01.py", "-k", "p01"]),
    ("P1-guard", "src/sfa_ai/guardrails.py", "rules=(ToolAllowlistGuard(contract.allowed_tools), *extra_rules)", "rules=tuple(extra_rules)", ["tests/test_plan_01.py", "-k", "p01"]),
    ("P1-stall", "src/sfa_ai/reconciler.py", "            max_reflection_steps=contract.max_attempts,\n            stall_patience=1,\n", "            max_reflection_steps=contract.max_attempts,\n            stall_patience=None,\n", ["tests/test_plan_01.py", "-k", "p01"]),
    ("P2-messages", "src/sfa/briah/contracts.py", '        return [f"{d.code}@{d.locator}: {d.remediation}" for d in self.defects]\n', "        return []\n", ["tests/test_plan_01.py", "-k", "p02"]),
    ("P2-status", "src/sfa/briah/contracts.py", '            object.__setattr__(self, "loop_status", LoopStatus.ACCEPTED)\n', "            pass\n", ["tests/test_plan_01.py", "-k", "p02 or p03"]),
    ("P3-exhausted", "src/sfa/yetzirah/engine.py", "                        loop_status = LoopStatus.EXHAUSTED\n", "                        pass\n", ["tests/test_plan_01.py", "-k", "p03"]),
    ("P3-daat", "src/sfa/yetzirah/engine.py", '                    daat["shin_defects"] = defects\n', "                    pass\n", ["tests/test_plan_01.py", "-k", "p03"]),
    ("P3-leak", "src/sfa/yetzirah/engine.py", '                        daat.pop("shin_defects", None)\n', "                        pass\n", ["tests/test_plan_01.py", "-k", "p03"]),
    ("P3-patience", "src/sfa/yetzirah/engine.py", "        if stall_patience is not None and stall_patience < 1:\n", "        if False:\n", ["tests/test_plan_01.py", "-k", "p03"]),
    ("P6-allowed", "src/sfa_ai/harness.py", "        if call.tool_name not in self._contract.allowed_tools:\n", "        if False:\n", ["tests/test_plan_01.py", "-k", "p06"]),
    ("P6-args", "src/sfa_ai/harness.py", "        if missing or extra:\n", "        if False:\n", ["tests/test_plan_01.py", "-k", "p06"]),
    ("P6-error", "src/sfa_ai/harness.py", '            return ToolFailure("TOOL_ERROR", repr(exc), True)\n', "            raise\n", ["tests/test_plan_01.py", "-k", "p06"]),
    ("P6-count", "src/sfa_ai/harness.py", "            self._used += 1\n", "            pass\n", ["tests/test_plan_01.py", "-k", "p06"]),
    ("P6-blocking", "src/sfa_ai/harness.py", "is_blocking=not self.recoverable", "is_blocking=False", ["tests/test_plan_01.py", "-k", "p06 or p18"]),
    ("P6-duplicate", "src/sfa_ai/harness.py", "        if len(self._tools) != len(tools):\n", "        if False:\n", ["tests/test_plan_01.py", "-k", "p06"]),
    ("P8-kill", "src/sfa_ai/sandbox.py", "            if proc.poll() is None:\n                proc.kill()\n", "", ["tests/test_plan_01.py", "-k", "p08"]),
    # P10-lock retirada (plan 04, P1): la escritura condicionada a la cabeza del WAL ya da el «como mucho
    # una vez» entre hilos; el cerrojo de la instancia protege la coherencia de su memoria, que no se fija con un test.
    ("P10-resolve", "src/sfa/assiah/sinks.py", 'lambda: self.state(action_id) == "prepared"', "lambda: True", ["tests/test_plan_01.py", "-k", "p10"]),
    ("P10-aborted", "src/sfa/assiah/sinks.py", "            self._states.pop(action_id, None)\n", "            pass\n", ["tests/test_plan_01.py", "-k", "p10"]),
    ("P10-phase", "src/sfa/assiah/sinks.py", '            raise WalIntegrityError(f"Fase de accion desconocida en {record!r}.")\n', "            pass\n", ["tests/test_plan_01.py", "-k", "p10"]),
    ("P10-id", "src/sfa/assiah/sinks.py", "json.dumps([run_id, node_id, artifact_version, tool_call_index])", "json.dumps([run_id, node_id, tool_call_index])", ["tests/test_plan_01.py", "-k", "p10"]),
    ("P13-unknown", "src/sfa/atziluth/axioms.py", "for d in sorted(forward[n]) if d not in forward\n", "for d in sorted(forward[n]) if False\n", ["tests/test_plan_01.py", "-k", "p13"]),
    ("P13-cycle", "src/sfa/atziluth/axioms.py", "        return (f\"CYCLE: {' -> '.join(str(x) for x in exc.args[1])}\",)\n", "        return ()\n", ["tests/test_plan_01.py", "-k", "p13"]),
    ("P14-artifact", "src/sfa/yetzirah/graph.py", "        if contract.artifacts:\n", "        if False:\n", ["tests/test_plan_01.py", "-k", "p14"]),
    ("P14-error", "src/sfa/yetzirah/graph.py", '            return used, NodeResult(defects=(StructuredDefect("NODE_ERROR", node_id, repr(exc)),))\n', "            raise\n", ["tests/test_plan_01.py", "-k", "p14"]),
    ("P14-result", "src/sfa/yetzirah/graph.py", "            if not isinstance(result, NodeResult):\n", "            if False:\n", ["tests/test_plan_01.py", "-k", "p14"]),
    ("P14-block", "src/sfa/yetzirah/graph.py", "        if any(d.is_blocking for d in result.defects):\n", "        if False:\n", ["tests/test_plan_01.py", "-k", "p14"]),
    ("P14-count", "src/sfa/yetzirah/graph.py", "                self._executions[node_id] += 1\n", "                self._executions[node_id] += 0\n", ["tests/test_plan_01.py", "-k", "p14"]),
    ("P14-duplicate", "src/sfa/yetzirah/graph.py", "        if len(self._nodes) != len(nodes):\n", "        if False:\n", ["tests/test_plan_01.py", "-k", "p14"]),
    ("P15-undeclared", "src/sfa/yetzirah/graph.py", "            if undeclared:\n", "            if False:\n", ["tests/test_plan_01.py", "-k", "p15"]),
    ("P15-feedback", "src/sfa/yetzirah/graph.py", "        self._feedback[target] = current + tuple(d for d in defects if d.fingerprint not in known)\n", "        pass\n", ["tests/test_plan_01.py", "-k", "p15"]),
    ("P15-stale", "src/sfa/yetzirah/graph.py", "        if stale_inputs:\n", "        if False:\n", ["tests/test_plan_01.py", "-k", "p15"]),
    ("P16-limits", "src/sfa/yetzirah/graph.py", "            limitations=tuple(d for n in members for d in self._limitations.get(n, ())),\n", "            limitations=(),\n", ["tests/test_plan_01.py", "-k", "p16_approval or p16_package or p16_non_blocking"]),
    ("P16-lineage", "src/sfa/yetzirah/graph.py", "        lineage_ids = [n for n in self._order if n in self._ancestors[node_id]]\n", "        lineage_ids = [n for n in self._order if n != node_id]\n", ["tests/test_plan_01.py", "-k", "p16_approval or p16_package or p16_non_blocking"]),
    ("P16-human", "src/sfa/yetzirah/graph.py", "            requires_human_approval=self._contract.require_human_approval,\n", "            requires_human_approval=False,\n", ["tests/test_plan_01.py", "-k", "p16_approval or p16_package or p16_non_blocking"]),
    ("P18-stall", "src/sfa/yetzirah/graph.py", "            stalled = result.loop_status is LoopStatus.STALLED\n", "            stalled = False\n", ["tests/test_plan_01.py", "-k", "p18"]),
    ("P18-stale", "src/sfa/yetzirah/graph.py", '            self._emit(node_id, used, "none", (stale,), ControllerDecision.REJECT)\n', "            pass\n", ["tests/test_plan_01.py", "-k", "p15 or p18"]),
    ("P18-permission", "src/sfa/briah/contracts.py", "    if codes & _HARNESS_PERMISSION:\n", "    if False:\n", ["tests/test_plan_01.py", "-k", "p18"]),
    ("P18-scope", "src/sfa/briah/contracts.py", "    if codes & _HARNESS_SCOPE:\n", "    if False:\n", ["tests/test_plan_01.py", "-k", "p18"]),
    ("P18-dependency", "src/sfa/briah/contracts.py", "    if decision is ControllerDecision.INVALIDATE_UPSTREAM:\n", "    if False:\n", ["tests/test_plan_01.py", "-k", "p18"]),
    ("P20-copy", "src/sfa_ai/models.py", "MappingProxyType(dict(self.arguments))", "MappingProxyType(self.arguments)", ["tests/test_plan_01.py", "-k", "p20"]),
    ("P20-adapter", "src/sfa_ai/adapters.py", '"arguments": dict(s.arguments),', '"arguments": s.arguments,', ["tests"]),
    ("P27-markers", "tests/conftest.py", '_POSIX_ONLY = ("SubprocessPythonSandbox(", "import resource")', '_POSIX_ONLY = ("SubprocessPythonSandbox(",)', ["tests/test_plan_01.py", "-k", "p27_needs"]),
    ("P17-uncited", "examples/ex07_research_graph_pipeline/main.py", "                if source not in citable\n", "                if False\n", ["tests/test_examples.py", "-k", "ex07"]),
    ("P34-message", "src/sfa/yetzirah/engine.py", "este proceso resuelve otro directorio temporal (TMPDIR/TEMP) que el creador.", "x", ["tests/test_plan_01.py", "-k", "p34"]),
    ("P34-fail-closed", "src/sfa/yetzirah/engine.py", '.open("a+b" if create else "r+b")', '.open("a+b")', ["tests/test_plan_01.py", "-k", "p34"]),
    ("P14-deps", "src/sfa/yetzirah/graph.py", "from graphlib import TopologicalSorter\n", "from graphlib import TopologicalSorter\n\nimport sfa.assiah.sinks\n", ["tests/test_plan_01.py", "-k", "p14"]),
    # El P25 edita ex03: el test que mide el heap de step() por numeros de linea sigue midiendo.
    ("ex03-measure", "examples/ex03_zero_gc_game_loop/main.py", "            slot[0] += delta * ((idx % 10) + 1)\n", "            slot[0] += delta * ((idx % 10) + 1); self.junk = bytearray(4096)\n", ["tests/test_examples.py", "-k", "zero_gc_hot_loop"]),
    # --- plan 02
    ("02-P16-quoted", "src/sfa_ai/guardrails.py", '            keyword = "" if quoted else low\n', "            keyword = low\n", ["tests/test_plan_02.py", "-k", "p16"]),
    ("02-P16-join", "src/sfa_ai/guardrails.py", "keyword in cls.JOIN_WORDS", 'keyword.endswith("join")', ["tests/test_plan_02.py", "-k", "p16"]),
    ("02-P16-case", "src/sfa_ai/guardrails.py", "                    elif table not in self._allowed_tables:\n", "                    elif table.lower() not in self._allowed_tables:\n", ["tests/test_plan_02.py", "-k", "p16"]),
    ("02-P16-control", "src/sfa_ai/guardrails.py", '        if cls.QUOTED_MARK in raw_query:\n            return None, None, "FORBIDDEN_CONTROL_CHARACTER"\n', "", ["tests/test_plan_02.py", "-k", "p16"]),
    ("02-P15-final", "src/sfa_ai/reconciler.py", "            if not failed and len(plan.steps) == 1", "            if len(plan.steps) == 1", ["tests/test_plan_02.py", "-k", "p15"]),
    ("02-P15-stop", "src/sfa_ai/reconciler.py", "                    if not obs.recoverable:\n", "                    if False:\n", ["tests/test_plan_02.py", "-k", "p15"]),
    ("02-P1", "README.md", "python -m benchmarks.eval_workflows\n```\n", "python benchmarks/eval_workflows.py\n```\n", ["tests/test_readme_commands.py"]),
    ("02-P2-sinks", "src/sfa/yetzirah/graph.py", "            packages=tuple(self.approval_package(n) for n in self._order if not self._dependents[n])\n", "            packages=(self.approval_package(self._order[-1]),)\n", ["tests/test_plan_02.py", "-k", "p02"]),
    ("02-P2-multi", "src/sfa/yetzirah/graph.py", "        if len(self.packages) > 1:\n", "        if False:\n", ["tests/test_plan_02.py", "-k", "p02"]),
    ("02-P17-merge", "src/sfa/yetzirah/graph.py", "            stale_inputs\n            and result.invalidate\n", "            False\n            and result.invalidate\n", ["tests/test_plan_02.py", "-k", "p17"]),
    ("02-P17-accumulate", "src/sfa/yetzirah/graph.py", "        self._feedback[target] = current + tuple(d for d in defects if d.fingerprint not in known)\n", "        self._feedback[target] = defects\n", ["tests/test_plan_02.py", "-k", "p17"]),
    ("02-P7", "src/sfa/yetzirah/graph.py", "            if self._rewinds >= self._max_rewinds:\n", "            if self._rewinds > self._max_rewinds:\n", ["tests/test_plan_02.py", "-k", "p07"]),
    ("02-P8", "src/sfa/yetzirah/graph.py", "                if not self._apply(node_id, used, result):\n                    go = False\n", "                if not self._apply(node_id, used, result):\n                    go = False\n                    break\n", ["tests/test_plan_02.py", "-k", "p08"]),
    ("02-P18-produces", "src/sfa/yetzirah/graph.py", '        errors += [f"INVALID_PRODUCES: {n.node_id}" for n in nodes if not isinstance(n.produces, type)]\n', "", ["tests/test_plan_02.py", "-k", "p18"]),
    ("02-P18-canonical", "src/sfa/yetzirah/graph.py", "hashlib.sha256(_canonical(result.payload).encode", "hashlib.sha256(repr(result.payload).encode", ["tests/test_plan_02.py", "-k", "p18"]),
    ("02-P5", "src/sfa_ai/sandbox.py", "sys.stderr.write('SFA_NETWORK_NOT_ISOLATED\\\\n'); sys.exit(125)", "sys.stderr.write('SFA_NETWORK_NOT_ISOLATED\\\\n')", ["tests/test_plan_02.py", "-k", "p05"]),
    ("02-P6", "src/sfa/assiah/sinks.py", "        except (ValueError, KeyError, TypeError) as exc:\n", "        except ZeroDivisionError as exc:\n", ["tests/test_plan_02.py", "-k", "p06"]),
    ("02-P20", "src/sfa/assiah/sinks.py", "        if package.requires_human_approval and approval is None:\n", "        if False:\n", ["tests/test_examples.py", "-k", "ex07_publication"]),
    ("02-P3", "src/sfa/yetzirah/engine.py", "(lock_dir or Path(tempfile.gettempdir()))", "Path(tempfile.gettempdir())", ["tests/test_plan_02.py", "-k", "p03"]),
    ("02-P13", "docs/diagrams/01-tree-names-and-layers.svg", 'data-pair="11"', 'data-pair="12"', ["tests/test_diagrams.py"]),
    ("02-P19", "README.md", "*Example:* `ex01`.", "*Example:* `ex99`.", ["tests/test_readme_commands.py", "-k", "examples_exist"]),
    # --- plan 02, revision
    ("02-P16-cte", "src/sfa_ai/guardrails.py", "tok not in frame.active_ctes", 'low not in {c.replace(cls.QUOTED_MARK, "").lower() for c in frame.active_ctes}', ["tests/test_plan_02.py", "-k", "p16"]),
    ("02-P16-dot", "src/sfa_ai/guardrails.py", 'r"^[A-Za-z_][A-Za-z0-9_]*$", unquoted', 'r"^[A-Za-z_][A-Za-z0-9_.]*$", unquoted', ["tests/test_plan_02.py", "-k", "p16"]),
    ("02-P3-missing", "src/sfa/yetzirah/engine.py", "        if lock_dir is not None and not lock_dir.is_dir():\n", "        if False:\n", ["tests/test_plan_02.py", "-k", "p03"]),
    ("02-P18-cyclic", "src/sfa/yetzirah/graph.py", "        except (TypeError, RecursionError) as exc:", "        except TypeError as exc:", ["tests/test_plan_02.py", "-k", "p18"]),
    # --- plan 03 (P1 no tiene test en la suite: lo guarda el control de publicacion; P4 es un tipo: lo guarda mypy)
    ("03-P3-lowercase", "src/sfa_ai/guardrails.py", "                    if not lowercase:\n", "                    if False:\n", ["tests/test_plan_03.py", "-k", "p3_"]),
    ("03-P3-verbatim", "src/sfa_ai/guardrails.py", "            frozenset(allowed_tables)\n", "            frozenset(t.lower() for t in allowed_tables)\n", ["tests/test_plan_03.py", "-k", "p3_"]),
    ("03-P8", "src/sfa/yetzirah/engine.py", "            if external_materialize is not None:\n                external_materialize(next_state)\n", "", ["tests/test_plan_03.py", "-k", "p8_"]),
    ("03-P9", "src/sfa/assiah/sinks.py", 'f"{package.contract_hash}:{package.artifact.content_hash}"', "package.contract_hash", ["tests/test_examples.py", "-k", "ex07_publication_id"]),
    ("03-P2", "examples/ex04_wal_resilient_ledger/main.py", '        run_demo(Path(tmp) / "ledger.wal")\n', '        run_demo(Path("data/ledger.wal"))\n', ["tests/test_readme_commands.py"]),
    ("03-P5", "src/sfa_ai/harness.py", "given - required - spec.optional_args", "given - required", ["tests/test_plan_03.py", "-k", "p5_"]),
    ("03-P6", "src/sfa/assiah/sinks.py", '"COMMITTED" if state == "committed" else "PREPARED"', '"PREPARED"', ["tests/test_plan_03.py", "-k", "p6_"]),
    ("03-P7-mismatch", "src/sfa/assiah/sinks.py", "        if approval is not None and approval.content_hash != package.artifact.content_hash:\n", "        if False:\n", ["tests/test_plan_03.py", "-k", "p7_"]),
    ("03-P7-record", "src/sfa/assiah/sinks.py", '_write(action_id, "PREPARED", approval,', '_write(action_id, "PREPARED", None,', ["tests/test_plan_03.py", "-k", "p7_"]),
    ("03-P7-compact", "src/sfa/assiah/sinks.py", '"PREPARED", self._approvals.get(action_id))', '"PREPARED", None)', ["tests/test_plan_03.py", "-k", "p7_"]),
    ("03-P7-aborted", "src/sfa/assiah/sinks.py", "            self._approvals.pop(action_id, None)\n", "            pass\n", ["tests/test_plan_03.py", "-k", "p7_"]),
    ("03-P7-approver", "src/sfa/briah/contracts.py", "        if not self.approver:\n", "        if False:\n", ["tests/test_plan_03.py", "-k", "p7_"]),
    # --- plan 03, revision
    ("03-P11", "src/sfa_ai/guardrails.py", 'table_scan_out.append(f" {cls.QUOTED_MARK}{unquoted} ")', "table_scan_out.append(cls.QUOTED_MARK + unquoted)", ["tests/test_plan_03.py", "-k", "p11_"]),
    ("03-P6-stale", "src/sfa/assiah/sinks.py", "            while True:\n                self._reload()\n                records = [\n", "            while True:\n                records = [\n", ["tests/test_plan_03.py", "-k", "p6_"]),
    ("03-P7-types", "src/sfa/assiah/sinks.py", "not all(isinstance(v, str) for v in dataclasses.astuple(approval))", "False", ["tests/test_plan_03.py", "-k", "p7_"]),
    # --- plan 04
    ("04-P1-cas", "src/sfa/assiah/sinks.py", "            if expected_head is not None and (self._lsn, self._last_hash) != expected_head:\n", "            if False:\n", ["tests/test_plan_04.py", "-k", "p1_"]),
    ("04-P1-reload", "src/sfa/assiah/sinks.py", "            except WalHeadMismatch:\n                self._reload()\n                continue\n            self._apply(record)\n", "            except WalHeadMismatch:\n                return False\n            self._apply(record)\n", ["tests/test_plan_04.py", "-k", "p1_"]),
    ("04-P1-stale", "src/sfa/assiah/sinks.py", "                if self._wal.head() == self._head:\n", "                if True:\n", ["tests/test_plan_04.py", "-k", "p1_"]),
    ("04-P3", "README.md", "assert result.status == \"accepted\" and result.rewinds == 1", "assert result.status == \"accepted\" and result.rewinds == 2", ["tests/test_readme_commands.py", "-k", "python_block"]),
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
    except subprocess.TimeoutExpired:
        proc = subprocess.CompletedProcess([], 1, "no termina en 120 s", "")
    finally:
        path.write_text(original, encoding="utf-8")
    tail = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr.strip()[-120:]
    detected = proc.returncode == 1
    bad += not detected
    print(f"[{name}] {'detectada' if detected else 'NO DETECTADA'} (rc={proc.returncode}) {tail}")
print(f"\nmutaciones: {len(M)} | no detectadas o abortadas: {bad}")
