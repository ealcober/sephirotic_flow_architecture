# 02 — Arreglos y pendientes tras el plan 01

- **Fecha:** 2026-12-23
- **Origen:** decisión del titular: todo lo que el [plan 01](01-plan-integracion-harness-loops-graphs.md) dejó abierto pasa a este plan, para que aquel pueda sellarse.
- **Estado del documento:** esqueleto. Cada punto trae su evidencia, verificada contra el código en la fecha; el challenge, la implementación, los tests y la documentación de cada uno se escriben con `/challenge-ampliar`.
- **Reglas:** las del proyecto (`claude.md`, sección 1) y el invariante rector: Kéter, Jojmá y Biná actúan como una sola unidad y el flujo conserva la dirección del Tzimtzum.
- **Evidencia medida:** sonda de solo lectura sobre `6410694` (Linux, Python 3.14). Sus cuatro resultados se citan en los puntos P2, P6, P7 y P8.

---

## 1. De dónde viene cada punto

| Punto | Origen en el plan 01 |
| :-- | :-- |
| P1 | Hueco del criterio de aceptación del P19: se ejecutó siempre con `PYTHONPATH=src:.` |
| P2 | Restricción anotada en el §14.4 (paquete del último nodo) |
| P3 | Decisión que el P34 dejó al titular (`lock_dir`) |
| P4 | Predicción del §10 sobre `msvcrt.locking`, sin medir |
| P5 | Registro del §10: la rama de fallo en cerrado del P9 no tiene test |
| P6 | Visto en la revisión al leer `IdempotentActionLog`; no llegó a tener número |
| P7 | Visto en la revisión al leer `SephiroticGraphRuntime`; no llegó a tener número |
| P8 | Restricción anotada en el §14.4 (resultados de una oleada detenida) |
| P9 | P33 del plan 01, trasladado |
| P10 | Registro del §10: valores `xhigh` y `max` |
| P11 | Registro del §10: coste de la segunda validación del P4 |
| P12 | Registro del §10: Windows medido en una sola máquina |

---

## 2. Puntos

### 2.1 Sesgo optimista

#### P1. `python benchmarks/eval_workflows.py` falla tal como lo indica el README
- **Evidencia:** el README lo lista como paso 4 de la verificación local, después de `pip install -e ".[dev]"` ([README.md:279](../../README.md#L279)). El script importa `examples.ex07_research_graph_pipeline.main` ([eval_workflows.py:13](../../benchmarks/eval_workflows.py#L13)) y `examples/` no forma parte del paquete instalado. Medido: `env -u PYTHONPATH .venv/bin/python benchmarks/eval_workflows.py` termina con `ModuleNotFoundError: No module named 'examples'`. Con `PYTHONPATH=src:.` termina con `exit=0`, y así se ejecutó en la implementación y en la revisión del plan 01. Los 7 ejemplos y `bench_zero_gc.py` sí corren sin `PYTHONPATH` (los 7 ejemplos, medidos también en `gate-win11.out`).
- **Daño:** **hoy**: quien sigue el README encuentra un comando roto.
- **Sesgo:** optimista: el plan 01 dio por cumplido el criterio del P19 sin ejecutarlo como está escrito.
- **Falsación:** que el comando del README, sin `PYTHONPATH`, termine con `exit=0` en un entorno con el paquete instalado, y que un test lo ejecute así.
- **Remedio (código y test):** que el script encuentre la raíz del repositorio por sí mismo, o que el README dé el comando que funciona; y un test que lance cada comando del bloque de verificación del README en un subproceso sin `PYTHONPATH`.
- **Estado:** PENDIENTE

#### P2. El paquete de aprobación de un grafo con varios sumideros cubre solo uno
- **Evidencia:** `GraphRunResult.package` es `approval_package(self._order[-1])` ([graph.py:241](../../src/sfa/yetzirah/graph.py#L241)). Medido con un grafo `src → x`, `src → y`: el paquete es el de `y`, su linaje es `['src']` y el artefacto `x` no aparece, aunque el grafo termina `ACCEPTED` con los tres artefactos.
- **Daño:** camino abierto: quien aprueba `result.package` cree aprobar el grafo y aprueba una rama. `ex07` y los escenarios de `eval_workflows.py` tienen un solo sumidero.
- **Sesgo:** optimista.
- **Falsación:** que un grafo con dos sumideros no entregue un paquete que omita un artefacto aceptado sin decirlo.
- **Remedio (código):** a decidir en el challenge: un paquete por sumidero, un paquete que cubra todos los artefactos aceptados, o rechazar el paquete implícito cuando hay más de un sumidero.
- **Estado:** PENDIENTE

### 2.2 Caminos abiertos

#### P3. Compartir un `ZeroGCBuffer` exige que todos los procesos resuelvan el mismo directorio temporal
- **Evidencia:** la ruta del fichero de cerrojo sale de `tempfile.gettempdir()` ([engine.py:115](../../src/sfa/yetzirah/engine.py#L115)). El P34 del plan 01 dejó el comportamiento seguro: un consumidor que resuelve otro directorio falla con `FileNotFoundError` y lo dice (`test_p34_consumer_resolving_another_temp_dir_fails_closed`, en verde en Linux y en Windows 11). En Windows cada usuario tiene su propio `%TEMP%`.
- **Daño:** camino abierto: dos procesos con temporales legítimamente distintos no pueden compartir el buffer.
- **Sesgo:** conservador: falla en cerrado.
- **Falsación:** que un consumidor con otro directorio temporal pueda adjuntarse indicando dónde está el cerrojo del creador, y que sin indicarlo siga fallando.
- **Remedio (código):** un parámetro `lock_dir`, o una ubicación que no dependa del entorno. Amplía la API pública: **decisión del titular** antes de ampliar.
- **Estado:** PENDIENTE

#### P4. En Windows el cerrojo desiste a los 10 segundos; en POSIX espera sin límite
- **Evidencia:** las ramas `win32` llaman a `msvcrt.locking(..., msvcrt.LK_LOCK, 1)` ([engine.py:141](../../src/sfa/yetzirah/engine.py#L141), [sinks.py:101](../../src/sfa/assiah/sinks.py#L101)) y las de POSIX a `fcntl.flock(..., LOCK_EX)`. Según la documentación de `msvcrt.locking`, `LK_LOCK` reintenta una vez por segundo y lanza `OSError` al décimo intento. Los tests de Windows del plan 01 mantienen el cerrojo microsegundos.
- **Daño:** camino abierto: en Windows, un escritor que retiene el cerrojo más de 10 segundos hace que los demás lancen `OSError` en `ipc_lock()` y en el WAL, mientras que en Linux esperan.
- **Sesgo:** optimista: la documentación dice «verified on Linux and on Windows 11» y esta diferencia no está escrita.
- **Falsación:** que, con el cerrojo retenido 12 segundos por otro proceso, el comportamiento en Windows sea el mismo que en Linux, o que la diferencia esté documentada y fijada por un test.
- **Remedio (medición del titular, y código o documentación):** medir en Windows 11; después, reintentar hasta obtenerlo o documentar el límite.
- **Estado:** PENDIENTE

#### P5. La rama de fallo en cerrado del aislamiento de red no tiene test
- **Evidencia:** con `isolate_network=True`, si `os.unshare` falla el hijo escribe `SFA_NETWORK_NOT_ISOLATED` y sale con 125 ([sandbox.py:69](../../src/sfa_ai/sandbox.py#L69)). El §10 del plan 01 lo registra: «no hay forma portable de hacer fallar `os.unshare` sin privilegios». Ninguna mutación de `reversiones.py` toca esa rama.
- **Daño:** camino abierto: una regresión que deje ejecutar sin aislar cuando el aislamiento falla pasaría la suite.
- **Sesgo:** optimista y de seguridad.
- **Falsación:** que un test provoque el fallo de `os.unshare` en el hijo y compruebe el código 125 y que el programa no se ejecuta.
- **Remedio (test):** a decidir en el challenge cómo provocarlo sin simular lógica propia (por ejemplo, agotando el límite de espacios de nombres de usuario del proceso).
- **Estado:** PENDIENTE

### 2.3 Defectos menores

#### P6. Un registro ajeno en el log idempotente no da un error de integridad
- **Evidencia:** `IdempotentActionLog._apply` hace `json.loads(record)` y lee `entry["action"]` y `entry["phase"]` ([sinks.py:347-348](../../src/sfa/assiah/sinks.py#L347-L348)). Medido: con el registro `{"x": 1}` en el WAL, abrir el log lanza `KeyError`; con `no es json`, `JSONDecodeError`. Solo la fase desconocida lanza `WalIntegrityError`.
- **Daño:** camino abierto: quien capture `WalIntegrityError` para tratar un log corrupto no captura estos dos casos.
- **Sesgo:** conservador: falla, pero con otro tipo.
- **Falsación:** que cualquier registro que no sea una acción válida lance `WalIntegrityError`.
- **Remedio (código):** un solo tipo de error para un registro inválido.
- **Estado:** PENDIENTE

#### P7. `rewinds` informa una ronda más de las que se hicieron cuando el grafo se agota
- **Evidencia:** el contador se incrementa antes de comprobar la cota ([graph.py:178-179](../../src/sfa/yetzirah/graph.py#L178-L179)) y el estado `EXHAUSTED` se deduce de `rewinds > max_graph_rewinds` ([graph.py:230](../../src/sfa/yetzirah/graph.py#L230)). Medido con `max_graph_rewinds=2` y un verificador que siempre invalida: `rewinds == 3` y 3 ejecuciones del nodo invalidado.
- **Daño:** documental: la cifra cuenta la invalidación rechazada como si se hubiera hecho.
- **Sesgo:** neutro.
- **Falsación:** que `rewinds` no supere nunca `max_graph_rewinds`.
- **Remedio (código):** comprobar antes de incrementar y deducir `EXHAUSTED` de la decisión, no del contador.
- **Estado:** PENDIENTE

#### P8. Cuando el grafo se detiene, los demás resultados de esa oleada no dejan traza
- **Evidencia:** al primer resultado que detiene el grafo, el bucle sale ([graph.py:223](../../src/sfa/yetzirah/graph.py#L223)). Medido con dos nodos en la misma oleada, uno bloqueante: `executions == (('a', 1), ('b', 1))` y la traza tiene un solo registro, el de `a`. Es la restricción que anota el §14.4 del plan 01.
- **Daño:** documental: una ejecución real sin registro. `claude.md` dice «each decision on a node result», y sobre ese resultado no se toma decisión.
- **Sesgo:** neutro.
- **Falsación:** que cada ejecución contada en `executions` tenga un registro en la traza, o que la documentación diga cuáles no lo tienen.
- **Remedio (código o documentación):** a decidir en el challenge: trazar el descarte, o dejar la restricción escrita en README y `claude.md`.
- **Estado:** PENDIENTE

### 2.4 Documentales y mediciones

#### P9. El *harness* de `sfa_ai` no tiene ningún ejemplo ejecutable
- **Evidencia:** `HarnessPolicyGate`, `ToolFailure`, `ToolSpec`, `HarnessRunState`, `HarnessRunStateRota`, `ArtifactRef` y los dos `from_contract` solo aparecen en los tests y en los `__init__.py` (tabla de símbolos del [informe 03](../audits/2026-12-23/03-integracion-harness-loops-graphs.md), §3). `ex07` usa el contrato, el grafo y el registro idempotente, no la puerta de herramientas. Era el P33 del plan 01.
- **Daño:** documental: la mitad del *harness* no se puede ver funcionando.
- **Sesgo:** neutro.
- **Falsación:** que un ejemplo ejecute herramientas a través de `HarnessPolicyGate` bajo un `RunContract`, guarde su `HarnessRunState` y termine con `exit=0`.
- **Remedio (código de ejemplo):** un ejemplo nuevo o una ampliación de `ex07` en la que `discover` lea el corpus a través de la puerta.
- **Estado:** PENDIENTE

#### P10. Los valores `xhigh` y `max` de `reasoning_effort` no se han verificado contra la API
- **Evidencia:** `reasoning_effort: Literal["low", "medium", "high", "xhigh", "max"]` ([adapters.py:50](../../src/sfa_ai/adapters.py#L50), [adapters.py:290](../../src/sfa_ai/adapters.py#L290)). El titular confirmó el nombre del modelo (P29 del plan 01), no estos dos valores. Los tests usan un transporte simulado.
- **Daño:** camino abierto: un valor que la API rechace falla en la primera llamada real. El valor por defecto, `medium`, no está afectado.
- **Sesgo:** optimista.
- **Falsación:** que una llamada real con cada uno de los dos valores devuelva un plan, o que el tipo admita solo los valores verificados.
- **Remedio (medición del titular o código):** una llamada real con credenciales del titular, o reducir el `Literal`.
- **Estado:** PENDIENTE

#### P11. El coste de la segunda validación del P4 no está medido
- **Evidencia:** cuando `on_commit` devuelve un objeto distinto, Guevurá valida otra vez ([engine.py:483](../../src/sfa/yetzirah/engine.py#L483)). En el enjambre ocurre en cada commit, porque `_record_approved_plan` devuelve un estado nuevo. El §10 del plan 01: «se contaron 3 revalidaciones en los escenarios; no se midió su tiempo».
- **Daño:** ninguno conocido: falta la cifra.
- **Sesgo:** neutro.
- **Falsación:** una medición del tiempo de `execute_goal` con y sin la segunda validación, con su dispersión.
- **Remedio (medición):** medir; si el coste importa, el challenge decide si el enjambre puede evitarla sin perder la garantía.
- **Estado:** PENDIENTE

#### P12. Windows está medido en una sola máquina y con una sola versión de Python
- **Evidencia:** las tres corridas de [`gate-win11.out`](01-sondas/gate-win11.out) son de Windows 11 10.0.26300 con Python 3.13.14. El proyecto declara Python 3.12+ y en Linux se verifica con 3.12 y 3.14.
- **Daño:** camino abierto: una diferencia entre versiones de Python en Windows.
- **Sesgo:** optimista.
- **Falsación:** que el protocolo del P27 del plan 01 pase en Windows con Python 3.12 y con 3.14.
- **Remedio (medición del titular):** repetir el protocolo con esas dos versiones.
- **Estado:** PENDIENTE

---

## 3. Decisiones y mediciones que solo puede dar el titular

| Punto | Qué hace falta |
| :-- | :-- |
| P3 | Decidir si `ZeroGCBuffer` gana un parámetro `lock_dir` |
| P4 | Una medición en Windows 11 con el cerrojo retenido más de 10 segundos |
| P10 | Una llamada real a la API con `xhigh` y con `max`, o la decisión de retirarlos |
| P12 | El protocolo del gate en Windows con Python 3.12 y 3.14 |

El resto de los puntos se puede ampliar e implementar sin esperar.

---

## 4. Orden propuesto

Por dirección y magnitud del sesgo, y sin conflictos de fichero:

**P1 → P2 → P5 → P6 → P7 → P8 → P9 → P11 → P3 → P4 → P10 → P12.**

- P1 y P2 van primero: sesgan hacia el optimismo y uno hace daño hoy.
- P2, P7 y P8 tocan `graph.py`; van seguidos.
- P9 va después de P8, porque el ejemplo nuevo usa la traza.
- P3, P4, P10 y P12 esperan una decisión o una medición del titular.

---

## 5. Registro de afirmaciones sin verificar

Heredadas del §10 del plan 01. No tienen punto porque dependen de entornos que están fuera del repositorio; cada una dice qué la resolvería.

- Que `os.unshare(CLONE_NEWUSER | CLONE_NEWNET)` esté disponible fuera del host de desarrollo. Lo resolvería ejecutar `tests/test_plan_01.py -k p09` en cada entorno de despliegue; donde no lo esté, los dos tests se saltan y `isolate_network` falla en cerrado.
- El comportamiento de los vectores SQL en versiones de PostgreSQL y MySQL distintas de 16.16 y 8.0.46, y en otros motores. Lo resolvería repetir `docs/plans/01-sondas/sonda_sql_motores.py` con esos paquetes.
- Que ningún usuario del motor tenga un Guevurá no determinista: el corte por estancamiento compara huellas de defectos y da por hecho que el mismo candidato produce el mismo veredicto. Por eso `stall_patience` nace desactivado en el motor.
- La frase sobre `msvcrt.locking` del P4 procede de su documentación y no se ha ejecutado.

Fuera de este plan, por irreversible: el whitepaper consta en git como borrado más alta en el commit `3e5bf07`; separarlo exigiría reescribir historial publicado.

---

## 6. Bloqueos abiertos

Ninguno. Las decisiones y mediciones del §3 se resuelven durante la ampliación.
