# 03 — Informe de trazabilidad: integración de Harness, Loops & Graphs (SFA v1.2.0)

- **Fecha:** 2026-12-23
- **Plan que documenta:** [`docs/plans/01-plan-integracion-harness-loops-graphs.md`](../../plans/01-plan-integracion-harness-loops-graphs.md) (31 puntos, P1 a P31).
- **Alcance:** qué ficheros forman la integración, qué símbolo vive en cada capa y quién lo llama, qué invariantes se comprobaron y con qué comando, qué tests fijan cada punto y qué queda abierto.
- **Entorno de medición:** Linux, Python 3.14 (`.venv`) y Python 3.12 (`/usr/bin/python3.12`).

---

## 1. Invariante rector

Kéter, Jojmá y Biná actúan como una sola unidad y el flujo conserva la dirección del Tzimtzum.

| Qué se afirma | Dónde vive | Qué lo fija |
| :-- | :-- | :-- |
| La tríada es un único objeto inmutable, `RunContract`: objetivo y presupuestos (Kéter), artefactos declarados (Jojmá), fronteras de herramientas y fuentes (Biná) | `src/sfa/briah/contracts.py` | `test_p01_*` (6 tests): congelado, hash canónico, presupuestos validados |
| El contrato se sella una vez y todos los nodos del grafo reciben el mismo objeto | `SephiroticGraphRuntime.__init__` y `_call` en `src/sfa/yetzirah/graph.py` | `test_p14_all_nodes_see_the_same_sealed_contract` |
| En el motor la tríada corre como `_normalize_intent` (Kéter → Jojmá → Biná), antes de Jésed y sin nada intercalado | `src/sfa/yetzirah/engine.py` | `tests/test_audit_2026_11_25.py -k p16` (orden 0 → 9) |
| Lo que vuelve desde abajo entra por arriba: las observaciones como datos de la siguiente intención, las invalidaciones como órdenes de trabajo para un ancestro declarado | `render_untrusted_observations` en `src/sfa_ai/harness.py`; `_apply` en `graph.py` | `test_p07_*`, `test_p15_invalidated_node_receives_defects_as_feedback`, `test_p15_undeclared_return_edge_is_rejected` |
| Un retorno del grafo solo puede apuntar a un ancestro | `validate_flow_graph` en `src/sfa/atziluth/axioms.py` | `test_p13_return_edge_must_target_ancestor` |

---

## 2. Ficheros

### 2.1 Creados

| Fichero | Líneas | Contenido |
| :-- | --: | :-- |
| `src/sfa/yetzirah/graph.py` | 263 | `NodeResult`, `GraphNode`, `GraphRunResult`, `SephiroticGraphRuntime` |
| `src/sfa_ai/harness.py` | 105 | `ToolFailure`, `ToolSpec`, `HarnessPolicyGate`, `render_untrusted_observations` |
| `examples/ex07_research_graph_pipeline/main.py` (y su `__init__.py`) | 192 | `build_pipeline`, `publish`, `run_demo` |
| `benchmarks/eval_workflows.py` | 156 | `run_scenarios`, `WorkflowEvalReport` |
| `tests/test_plan_01.py` | 1329 | 101 tests con prefijo `test_pNN_` |
| `tests/test_workflow_regression.py` | 53 | 6 tests, uno por escenario y uno de métricas |
| `tests/conftest.py` | 37 | `needs_posix`, `function_needs_posix`, `pytest_collection_modifyitems` |
| `docs/plans/01-sondas/reversiones.py` y `reversiones.out` | — | Arnés de verificación por reversión y su salida |
| `docs/audits/2026-12-23/03-integracion-harness-loops-graphs.md` | — | Este informe |

### 2.2 Modificados

| Fichero | Puntos | Cambio |
| :-- | :-- | :-- |
| `src/sfa/atziluth/axioms.py` | P2, P13, P18 | `LoopStatus`, `StructuredDefect`, `NodeStatus`, `ControllerDecision`, `FailureLayer`, `flow_ancestors`, `validate_flow_graph` |
| `src/sfa/briah/contracts.py` | P1, P2, P16, P18 | `RunContract`; `ValidationResult.defects`, `structured()`, `messages()`; `DispatchOutcome.loop_status`, `defects`, `defect_history`, `attempts`; `ArtifactEnvelope`, `ApprovalPackage`, `DecisionTraceRecord`, `classify_failure_layer` |
| `src/sfa/yetzirah/engine.py` | P3, P4, P23 | Bucle con motivo de parada y `stall_patience`; revalidación cuando `on_commit` devuelve un objeto distinto; el consumidor de `ZeroGCBuffer` abre el fichero de cerrojo sin crearlo; docstring de `SephiroticEngine` |
| `src/sfa/assiah/sinks.py` | P10, P11, P12 | `IdempotentActionLog`, `derive_action_id`; la última trama se verifica contra la penúltima antes de añadir; LSN contiguos |
| `src/sfa/__init__.py` | P1 a P18 | Exporta los símbolos nuevos |
| `src/sfa_ai/models.py` | P5, P20 | `ArtifactRef`, `HarnessRunState`, `HarnessRunStateRota`; `ToolCall.arguments` de solo lectura |
| `src/sfa_ai/guardrails.py` | P1 | `CompositeGuevuraGuard.from_contract` |
| `src/sfa_ai/reconciler.py` | P1, P7, P22 | `SwarmOrchestrator.from_contract`, `stall_patience`; sobre de observaciones; el error de Maljút se conserva cuando la compensación falla |
| `src/sfa_ai/adapters.py` | P7, P20, P21 | Aviso de datos no confiables en el prompt de sistema; `dict(s.arguments)`; `MAX_HTTP_RESPONSE_BYTES` |
| `src/sfa_ai/sandbox.py` | P8, P9, P27 | `max_output_bytes`, `isolate_network`, `_POSIX` |
| `src/sfa_ai/__init__.py` | P5, P6, P7 | Exporta los símbolos nuevos |
| `examples/ex03_zero_gc_game_loop/main.py` | P25, P32 | `run_shared_reader`; `measure_hot_loop` mide por línea |
| `tests/test_examples.py` | P17, P25, P32 | 3 tests |
| `README.md`, `claude.md` | P1 a P28, P30 | Frases de cada punto, sección «Work Graphs, Bounded Loops & Harness», versión |
| `pyproject.toml`, `CITATION.cff` | P30 | Versión 1.2.0 |
| `docs/paper/SFA_English_Whitepaper_v1.2.0.docx` | P30, P31 | Renombrado con `git mv`; 19 sustituciones exactas de texto y una sección 7 nueva de 6 párrafos. Git lo registra como borrado más alta: el `.docx` es un zip comprimido y `git diff -M10%` no reconoce el renombrado; el historial anterior se consulta por la ruta `SFA_English_Whitepaper_v1.1.0.docx` |

Ningún test anterior a esta integración se modifica.

---

## 3. Símbolos por capa y quién los llama

La columna «Llamantes» lista los módulos de `src/`, `examples/` y `benchmarks/` que usan el símbolo, sin contar el fichero que lo define ni los `__init__.py`.

| Capa | Símbolo | Llamantes |
| :-- | :-- | :-- |
| Atziluth | `LoopStatus` | `contracts.py`, `engine.py`, `graph.py`, `sfa_ai/models.py`, `eval_workflows.py` |
| Atziluth | `StructuredDefect` | `contracts.py`, `engine.py`, `graph.py`, `sfa_ai/models.py`, `sfa_ai/harness.py`, `ex07` |
| Atziluth | `NodeStatus`, `flow_ancestors`, `validate_flow_graph` | `graph.py` |
| Atziluth | `ControllerDecision`, `FailureLayer` | `contracts.py`, `graph.py` |
| Briah | `RunContract` | `graph.py`, `sfa_ai/guardrails.py`, `sfa_ai/reconciler.py`, `sfa_ai/harness.py`, `ex07` |
| Briah | `ArtifactEnvelope`, `ApprovalPackage` | `graph.py`, `ex07` |
| Briah | `DecisionTraceRecord` | `graph.py`, `ex07`, `eval_workflows.py` |
| Briah | `classify_failure_layer` | `graph.py` |
| Yetzirah | `SephiroticGraphRuntime` | `ex07` (y, a través de él, `eval_workflows.py`) |
| Yetzirah | `stall_patience` (parámetro del motor) | `sfa_ai/reconciler.py`, `ex07` |
| Assiah | `IdempotentActionLog` | `ex07`, `eval_workflows.py` |
| Assiah | `derive_action_id` | `ex07` |
| `sfa_ai` | `render_untrusted_observations` | `sfa_ai/reconciler.py` |
| `sfa_ai` | `HarnessPolicyGate`, `ToolFailure`, `ToolSpec`, `HarnessRunState`, `HarnessRunStateRota`, `ArtifactRef`, `from_contract` | Solo los tests (`test_p01_*`, `test_p05_*`, `test_p06_*`, `test_p07_*`, `test_p20_*`, `test_p22_*`). Es el punto P9 del plan 02 (`docs/plans/02-arreglos-y-pendientes-del-plan-01.md`) |

---

## 4. Invariantes del proyecto

| Invariante | Comprobación | Resultado |
| :-- | :-- | :-- |
| Cero dependencias de terceros | Recorrido AST de los imports de `src/`, `examples/` y `benchmarks/` (35 ficheros) contra `sys.stdlib_module_names`; `dependencies = []` en `pyproject.toml` | 0 imports de terceros |
| Regla de dependencias entre capas | `pytest tests/test_architecture.py -k dependency_rule`; `test_p14_graph_module_respects_dependency_rule` (`graph.py` importa solo `sfa.atziluth.axioms`, `sfa.briah.contracts` y la librería estándar) | Pasan |
| Topología 0..9 con Daát transversal y descenso en orden | `pytest tests/test_audit_2026_11_25.py -k "p16 or p22"` | 4 passed |
| Write-ahead commit en dos fases | Los mismos tests `p22`; `test_p04_on_commit_cannot_bypass_guevura` (el rechazo ocurre antes de cualquier efecto) | Pasan |
| Tipado estricto e inmutabilidad | `mypy src tests examples benchmarks` | `Success: no issues found in 47 source files` |
| Cotas deterministas | `test_p08_*` (salida del sandbox), `test_p21_*` (respuesta HTTP), `test_p15_rewinds_are_bounded` (rondas del grafo), `test_p03_*` (bucle) | Pasan |
| Allowlists fuera del prompt | `test_p06_*` (8 tests: herramienta, fuente, forma de los argumentos, presupuesto) | Pasan |
| Idempotencia de los efectos de Maljút | `test_p10_*` (6 tests) y `test_workflow_crash_during_publication_resumes_without_duplicating` | Pasan |
| Aislamiento entre instrucciones y observaciones | `test_p07_*` | Pasa |

---

## 5. Tests por punto

`tests/test_plan_01.py` (101 tests):

| Punto | Tests | Punto | Tests | Punto | Tests |
| :-- | --: | :-- | --: | :-- | --: |
| P1 | 6 | P9 | 2 | P16 | 3 |
| P2 | 3 | P10 | 6 | P18 | 10 |
| P3 | 10 | P11 | 2 | P20 | 2 |
| P4 | 2 | P12 | 2 | P21 | 2 |
| P5 | 2 | P13 | 4 | P22 | 1 |
| P6 | 8 | P14 | 11 | P23 | 1 |
| P7 | 1 | P15 | 5 | P27 | 2 |
| P8 | 4 | | | P28 | 11 |
| | | | | P34 | 1 |

Fuera de ese fichero: P17 y P25 en `tests/test_examples.py` (`test_ex07_selective_invalidation_and_approval_package`, `test_ex03_shares_buffer_across_processes`), P32 en el mismo fichero (`test_zero_gc_measurement_detects_a_step_that_retains_memory`) y P19 en `tests/test_workflow_regression.py` (6 tests). P24, P26, P29 y P30 se aceptan con los `grep` que fija el plan; P31 con las comprobaciones de la sección 6.

Dos mediciones hechas durante la implementación:

- **P25.** Cuando cada lector arranca por su cuenta, la detección de un cerrojo ausente depende del azar: con 300 incrementos por lector el total es 600 con cerrojo y sin él; con 20 000, sin cerrojo se pierden actualizaciones en 4 de 5 corridas; con 200 000, en 5 de 5. Por eso los lectores se anotan al adjuntarse y esperan una señal de salida común. Así, con 2 lectores y 100 000 incrementos, sin cerrojo se pierden actualizaciones en 10 de 10 corridas (totales entre 101 599 y 133 095 sobre 200 000) y con cerrojo el total es exacto en 10 de 10.
- **P19.** `python -m benchmarks.eval_workflows`: `quality 1.00`, `efficiency 1.19` ejecuciones de nodo por artefacto aceptado (19 sobre 16), `recovery 1.00`, `false_accepts=0`, `false_rejects=0`, `blocked_violations=2`, `duplicate_effects=0`.

---

## 6. Gate

| Comprobación | Resultado |
| :-- | :-- |
| `mypy src tests examples benchmarks` | Sin errores en 47 ficheros |
| `ruff check .` | `All checks passed!` |
| `pytest` en Python 3.14 | 238 passed, 0 saltados |
| `pytest` en Python 3.12 | 238 passed |
| Los 7 ejemplos (`examples/ex01` a `ex07`) | `exit=0` en los 7 |
| `benchmarks/bench_zero_gc.py` y `benchmarks/eval_workflows.py` | `exit=0` en los 2 |
| Bloques Python del README | 2 bloques, `ast.parse` los acepta; el de grafos se ejecuta y sus `assert` pasan |
| Símbolos nuevos citados en README y `claude.md` | 37 comprobados, 37 presentes en `src/` |
| Versión | `grep -rn "1\.1\.0" pyproject.toml CITATION.cff README.md claude.md` no devuelve nada; el texto del whitepaper no contiene «1.1.0» |
| Verificación por reversión real | 82 mutaciones de la lógica de producción, aplicadas sobre una copia exportada del índice ([`reversiones.out`](../../plans/01-sondas/reversiones.out)): las 82 hacen fallar los tests de su punto. El P28 no lleva mutación: sus tests ejercitan un guard que esta integración no modifica |

La línea base antes de la integración era de 128 tests; la integración añade 110.

---

## 7. Abierto

- **Windows (P27).** Gate en verde en Windows 11 (10.0.26300, Python 3.13.14), tercera corrida de `docs/plans/01-sondas/gate-win11.out`: mypy y ruff limpios, 222 passed, 16 skipped (los que dependen de POSIX), 0 failed y 7 ejemplos con `exit=0`. Las dos primeras corridas destaparon el P34: la ruta del cerrojo de `ZeroGCBuffer` depende del directorio temporal de cada proceso; el consumidor falla en cerrado diciendo la causa y la restricción está documentada.
- **Pendientes trasladados:** lo que el plan 01 dejó abierto está en `docs/plans/02-arreglos-y-pendientes-del-plan-01.md` (12 puntos), entre ellos el ejemplo ejecutable del *harness* (antes P33) y un test que ejecute los comandos del README tal como están escritos (`eval_workflows` se lanza como módulo, `python -m benchmarks.eval_workflows`, porque por ruta exige `PYTHONPATH`). El P32 (la medición de heap de `ex03`) está resuelto: `measure_hot_loop` agrupa por línea y `test_zero_gc_measurement_detects_a_step_that_retains_memory` fija que sabe fallar.
- **Sello.** La revisión audita 31 puntos (P1 a P26, P28 a P32) y el P27 se cierra con el gate de Windows 11. El plan 01 está sellado: 33 puntos auditados (P1 a P32 y P34); el sello está al final del plan.
