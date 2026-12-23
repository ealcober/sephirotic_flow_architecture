# 02 — Arreglos y pendientes tras el plan 01

- **Fecha:** 2026-12-23
- **Origen:** decisión del titular: todo lo que el [plan 01](01-plan-integracion-harness-loops-graphs.md) dejó abierto pasa a este plan, para que aquel pueda sellarse.
- **Estado del documento:** sellado el 2026-12-23: 20 puntos, los 20 en `AUDITADO` (revisión en el §10 y sello al final). Cada punto trae su evidencia y sus cinco apartados; los tests nuevos van en `tests/test_plan_02.py` con el prefijo `test_pNN_`, salvo donde el punto nombre otro fichero.
- **Reglas:** las del proyecto (`claude.md`, sección 1) y el invariante rector: Kéter, Jojmá y Biná actúan como una sola unidad y el flujo conserva la dirección del Tzimtzum.
- **Evidencia medida:** sonda de solo lectura sobre `6410694` (Linux, Python 3.14); sus cuatro resultados se citan en los puntos P2, P6, P7 y P8. La evidencia de P1, P13 y P14 se midió sobre `7f200b9`, el commit del sello del plan 01.

---

## 1. De dónde viene cada punto

| Punto | Origen en el plan 01 |
| :-- | :-- |
| P1 | Hueco del criterio de aceptación del P19 (hallazgo H17 del sello): el gate se ejecuta siempre con `PYTHONPATH=src:.` |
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
| P13 | Petición del titular (2026-12-23): tres SVG del Árbol de la Vida empotrados en el README |
| P14 | Petición del titular (2026-12-23): control de secretos, completitud e integridad para publicar el repositorio |
| P15 a P18 | Informe externo aportado por el titular (2026-12-23), confirmado con `sonda_informe_externo.py` |
| P19 | Petición del titular: llevar al README las aplicaciones del informe externo |
| P20 | Visto al contrastar las aplicaciones del informe: nadie aplica `require_human_approval` |

---

## 2. Puntos

### 2.1 Sesgo optimista

#### P1. Ningún test ejecuta los comandos del README tal como están escritos
- **Evidencia:** el sello del plan 01 encontró que el README daba `python benchmarks/eval_workflows.py`, que sin `PYTHONPATH` termina con `ModuleNotFoundError: No module named 'examples'` (hallazgo H17 de su §16). El README da ahora `python -m benchmarks.eval_workflows` ([README.md:279](../../README.md#L279)), medido con `exit=0` sin `PYTHONPATH`. La causa sigue ahí: el script importa `examples.ex07_research_graph_pipeline.main` ([eval_workflows.py:13](../../benchmarks/eval_workflows.py#L13)) y `examples/` no forma parte del paquete instalado, así que lanzado por ruta sigue fallando. El gate del proyecto se ejecuta siempre con `PYTHONPATH=src:.`, y por eso ni la implementación ni la primera revisión del plan 01 lo vieron. Los otros 8 comandos Python del bloque de verificación corren por ruta sin `PYTHONPATH` (medido; los 7 ejemplos, también en `gate-win11.out`).
- **Daño:** camino abierto: un comando del README puede romperse sin que falle ningún test. Hoy, además, `eval_workflows.py` es el único ejecutable del repositorio que no se puede lanzar por ruta.
- **Sesgo:** optimista: el plan 01 dio por cumplido el criterio del P19 sin ejecutarlo como estaba escrito.
- **Falsación:** que un test lance cada comando Python del bloque de verificación del README, tal como está escrito y sin `PYTHONPATH`, y falle si alguno no termina con `exit=0`.
- **Remedio (test, y código o documentación):** ese test; y decidir en el challenge si `eval_workflows.py` debe poder lanzarse por ruta como los demás o si el módulo es su única forma de ejecución.
- **Ampliación:**
  1. **Challenge.** La causa del hallazgo es que nada ejecuta el README: el remedio es un test que lo haga. Hacer que `eval_workflows.py` corra por ruta exigiría manipular `sys.path` dentro del script antes de sus imports, o mover `build_pipeline` al paquete instalado, donde no pinta nada: `examples/` es material de ejemplo. La forma de módulo es la manera estándar de ejecutar un fichero que importa de su propio repositorio. Se queda como única forma y el README dice por qué.
  2. **Verificación.** El test necesita `sfa` importable sin la raíz del repositorio en la ruta. En `.venv` lo da `pip install -e`; el gate de Python 3.12 no instala el paquete. Solución medida: el test pone `PYTHONPATH` solo a `src/`, que equivale a tener el paquete instalado. Con `PYTHONPATH=src` y Python 3.12: por ruta `exit=1`, como módulo `exit=0`, `ex07` por ruta `exit=0`. Sin bloqueos.
  3. **Implementación.**
     - Fichero nuevo `tests/test_readme_commands.py`. Una función extraerá del README el bloque `bash` que contiene `pytest` y, de él, las líneas que empiezan por `python `.
     - Un test parametrizado lanzará cada una con `[sys.executable, *shlex.split(linea)[1:]]`, `cwd` en la raíz del repositorio y el entorno heredado con `PYTHONPATH` puesto a `src/`. Exigirá `returncode == 0`.
     - Un segundo test exigirá que la lista tenga al menos 9 comandos y contenga `-m benchmarks.eval_workflows`: si el extractor no encuentra nada, falla en vez de pasar en vacío.
     - `benchmarks/eval_workflows.py` no cambia.
  4. **Tests.** Nuevos: `test_readme_command_runs_as_written[…]` y `test_readme_verification_block_is_found`. Ninguno existente cambia. **Aceptación:** `pytest tests/test_readme_commands.py` pasa; y con la línea del README devuelta a `python benchmarks/eval_workflows.py`, falla.
  5. **Documentación.** README, tras el bloque de verificación: «`eval_workflows` runs as a module because it imports the `examples` package, which lives in the repository and not in the installed distribution.» `claude.md` §3, regla 4: «The README verification commands are executed as written by `tests/test_readme_commands.py`.»
  - **Cierre.** Verificado con tres ejecuciones bajo `PYTHONPATH=src`. Se cayó hacer el script ejecutable por ruta: pide un apaño de rutas de importación. No queda nada abierto.
- **Estado:** AUDITADO

#### P2. El paquete de aprobación de un grafo con varios sumideros cubre solo uno
- **Evidencia:** `GraphRunResult.package` es `approval_package(self._order[-1])` ([graph.py:241](../../src/sfa/yetzirah/graph.py#L241)). Medido con un grafo `src → x`, `src → y`: el paquete es el de `y`, su linaje es `['src']` y el artefacto `x` no aparece, aunque el grafo termina `ACCEPTED` con los tres artefactos.
- **Daño:** camino abierto: quien aprueba `result.package` cree aprobar el grafo y aprueba una rama. `ex07` y los escenarios de `eval_workflows.py` tienen un solo sumidero.
- **Sesgo:** optimista.
- **Falsación:** que un grafo con dos sumideros no entregue un paquete que omita un artefacto aceptado sin decirlo.
- **Remedio (código):** a decidir en el challenge: un paquete por sumidero, un paquete que cubra todos los artefactos aceptados, o rechazar el paquete implícito cuando hay más de un sumidero.
- **Ampliación:**
  1. **Challenge.** Tres opciones. Rechazar al construir los grafos con varios sumideros restringe grafos legítimos. Un paquete único que los cubra todos rompe `ApprovalPackage.artifact`, que es un artefacto, y a sus consumidores. La tercera es la que respeta la arquitectura: Yesod proyecta lo que Maljút entrega, y cada sumidero es una entrega con su propio linaje. Habrá un paquete por sumidero, y el atajo `package` solo valdrá cuando haya uno.
  2. **Verificación.** `GraphRunResult` solo se construye en `graph.py`. `package` pasa de campo a propiedad: `ex07`, `eval_workflows.py` y los tests leen `result.package` y siguen funcionando con un sumidero. Los sumideros son los nodos sin dependientes, dato que el runtime ya tiene (`self._dependents`). Sin bloqueos.
  3. **Implementación** (en `graph.py`).
     - `GraphRunResult.packages: tuple[ApprovalPackage[object], ...]` sustituye al campo `package`: un paquete por sumidero, en orden topológico; vacío si el grafo no termina `ACCEPTED`.
     - Propiedad `package`: `None` si no hay paquetes; el único si hay uno; `ValueError("GRAPH_MULTIPLE_SINKS: x, y")` si hay varios.
  4. **Tests.** En `tests/test_plan_02.py`: `test_p02_each_sink_gets_its_own_package` (dos sumideros, dos paquetes, cada uno con su linaje), `test_p02_single_package_is_refused_with_several_sinks` (el error nombra los sumideros) y `test_p02_single_sink_keeps_package`. Los tests existentes no cambian. **Aceptación:** `pytest tests/test_plan_02.py -k p02` pasa y la suite completa pasa.
  5. **Documentación.** README («Work Graphs», viñeta *Approval*) y `claude.md` Layer 3: «A graph with several sinks yields one `ApprovalPackage` per sink in `GraphRunResult.packages`; `package` is the single one and raises `GRAPH_MULTIPLE_SINKS` when there are several.»
  - **Cierre.** Verificado contra `graph.py:241` y con la sonda (paquete de `y`, linaje `['src']`). No se cayó nada. No queda nada abierto.
- **Estado:** AUDITADO

### 2.2 Caminos abiertos

#### P3. Compartir un `ZeroGCBuffer` exige que todos los procesos resuelvan el mismo directorio temporal
- **Evidencia:** la ruta del fichero de cerrojo sale de `tempfile.gettempdir()` ([engine.py:115](../../src/sfa/yetzirah/engine.py#L115)). El P34 del plan 01 dejó el comportamiento seguro: un consumidor que resuelve otro directorio falla con `FileNotFoundError` y lo dice (`test_p34_consumer_resolving_another_temp_dir_fails_closed`, en verde en Linux y en Windows 11). En Windows cada usuario tiene su propio `%TEMP%`.
- **Daño:** camino abierto: dos procesos con temporales legítimamente distintos no pueden compartir el buffer.
- **Sesgo:** conservador: falla en cerrado.
- **Falsación:** que un consumidor con otro directorio temporal pueda adjuntarse indicando dónde está el cerrojo del creador, y que sin indicarlo siga fallando.
- **Remedio (código):** un parámetro `lock_dir`, o una ubicación que no dependa del entorno. Amplía la API pública: **decisión del titular** antes de ampliar.
- **Ampliación:**
  1. **Challenge.** Tres opciones. Una ubicación que no dependa del entorno no es portable: en Linux sería `/dev/shm`, en Windows un *mutex* con nombre a través de `ctypes`, es decir, un segundo mecanismo. Dejarlo como está mantiene la restricción. La recomendada es un parámetro `lock_dir`: el directorio temporal es hoy una entrada que el proceso lee del ambiente sin pasar por quien lo llama; con el parámetro, la configuración entra por arriba, de forma explícita, como todo lo demás en esta arquitectura. El valor por defecto no cambia y el consumidor sigue fallando en cerrado.
  2. **Verificación.** Es un parámetro opcional al final del constructor: compatible con todo el código que existe. Amplía la API pública.
     - **Decisión del titular (2026-12-23):** se añade `lock_dir`. Sin bloqueos.
  3. **Implementación** (en `engine.py`). `ZeroGCBuffer(..., lock_dir: Path | None = None)`. La ruta del cerrojo será `(lock_dir o tempfile.gettempdir()) / f"sfa_shm_{name}.lock"`. El mensaje del `FileNotFoundError` nombrará también `lock_dir`. Un `lock_dir` que no es un directorio existente lanza `ValueError` antes de crear o adjuntar el segmento.
  4. **Tests.** `test_p03_consumer_with_lock_dir_attaches_from_another_temp_dir` (un subproceso con otro `TMPDIR`/`TEMP`/`TMP` y el `lock_dir` del creador se adjunta y suma bajo el cerrojo) y `test_p03_wrong_lock_dir_fails_closed`. `test_p34_consumer_resolving_another_temp_dir_fails_closed` no cambia. **Aceptación:** `pytest tests/test_plan_02.py -k p03` pasa.
  5. **Documentación.** README (fila «Shared Memory IPC») y `claude.md` §3.3, tras la frase del directorio temporal: «…or pass the same `lock_dir` to the creator and to every consumer.»
  - **Cierre.** Verificado contra `engine.py:115` y el P34 del plan 01. No queda nada abierto.
- **Estado:** AUDITADO

#### P4. En Windows el cerrojo desiste a los 10 segundos; en POSIX espera sin límite
- **Evidencia:** las ramas `win32` llaman a `msvcrt.locking(..., msvcrt.LK_LOCK, 1)` ([engine.py:141](../../src/sfa/yetzirah/engine.py#L141), [sinks.py:101](../../src/sfa/assiah/sinks.py#L101)) y las de POSIX a `fcntl.flock(..., LOCK_EX)`. Medido en Windows 11 con [`sonda_cerrojo.py`](02-sondas/sonda_cerrojo.py) ([salida](02-sondas/sonda_cerrojo_win11.out)): con el cerrojo retenido 12 segundos por otro proceso, `ipc_lock()` y `materialize()` lanzan `OSError: [Errno 36] Resource deadlock avoided` a los 9,1 s. Los tests de Windows del plan 01 mantienen el cerrojo microsegundos.
- **Daño:** camino abierto: en Windows, un escritor que retiene el cerrojo más de 10 segundos hace que los demás lancen `OSError` en `ipc_lock()` y en el WAL, mientras que en Linux esperan.
- **Sesgo:** optimista: la documentación dice «verified on Linux and on Windows 11» y esta diferencia no está escrita.
- **Falsación:** que, con el cerrojo retenido 12 segundos por otro proceso, el comportamiento en Windows sea el mismo que en Linux, o que la diferencia esté documentada y fijada por un test.
- **Remedio (medición del titular, y código o documentación):** medir en Windows 11; después, reintentar hasta obtenerlo o documentar el límite.
- **Ampliación:**
  1. **Challenge.** Primero hay que saber si el defecto existe. Línea base medida en Linux con [`sonda_cerrojo.py`](02-sondas/sonda_cerrojo.py): con el cerrojo retenido 12 segundos por otro proceso, el que espera lo obtiene a los 12,0 s sin excepción, en `ipc_lock()` y en `materialize()` ([`sonda_cerrojo_linux.out`](02-sondas/sonda_cerrojo_linux.out)). Si Windows lanza `OSError` a los 10 segundos, el remedio es que las dos plataformas se comporten igual: sondear con `LK_NBLCK` y una espera corta hasta obtenerlo, sin límite, como `flock`. De paso desaparece el reintento de un segundo de `LK_LOCK`. Las dos ramas `win32` están en capas distintas y Assiah no puede importar Yetzirah: el bucle, de cuatro líneas, se escribe en los dos sitios, como hoy.
  2. **Verificación.** La sonda en Windows 11 confirma la predicción: `OSError` a los 9,1 s en los dos casos, frente a los 12,0 s sin excepción de Linux. El arreglo no se puede ejecutar en Linux: lo comprueba el titular repitiendo la sonda en Windows tras la implementación, como en el P27 del plan 01. El bucle solo reintenta ante un cerrojo ocupado (`EACCES` o `EDEADLK`); cualquier otro `OSError` se propaga, para no girar sin fin sobre un descriptor inválido. Sin bloqueos.
  3. **Implementación.** En las ramas `win32` de `engine.py` y `sinks.py`, la llamada con `LK_LOCK` pasa a un bucle: `msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)`; si lanza `OSError` con `errno` igual a `EACCES` o `EDEADLK`, `time.sleep(0.01)` y otra vez.
  4. **Tests.** `test_p04_waiter_gets_the_lock_when_the_holder_releases` (retención de 1 segundo, corre en las dos plataformas) y `test_p04_lock_outlasts_ten_seconds_on_windows` (retención de 12 segundos, solo en `win32`). **Aceptación:** en Windows 11, `python docs/plans/02-sondas/sonda_cerrojo.py 12` imprime «obtenido sin excepcion» en sus dos líneas, y `pytest tests/test_plan_02.py -k p04` pasa en las dos plataformas.
  5. **Documentación.** Ninguna si las dos plataformas quedan iguales: la frase «verified on Linux and on Windows 11» pasa a ser cierta también bajo contención larga.
  - **Cierre.** Verificado con la sonda en Linux (12,0 s, sin excepción) y en Windows 11 (`OSError` a los 9,1 s). La predicción se cumple. Tras implementar, la sonda repetida en Windows 11 obtiene los dos cerrojos a los 12,0 s sin excepción (§9). No queda nada abierto.
- **Estado:** AUDITADO

#### P5. La rama de fallo en cerrado del aislamiento de red no tiene test
- **Evidencia:** con `isolate_network=True`, si `os.unshare` falla el hijo escribe `SFA_NETWORK_NOT_ISOLATED` y sale con 125 ([sandbox.py:69](../../src/sfa_ai/sandbox.py#L69)). El §10 del plan 01 lo registra: «no hay forma portable de hacer fallar `os.unshare` sin privilegios». Ninguna mutación de `reversiones.py` toca esa rama.
- **Daño:** camino abierto: una regresión que deje ejecutar sin aislar cuando el aislamiento falla pasaría la suite.
- **Sesgo:** optimista y de seguridad.
- **Falsación:** que un test provoque el fallo de `os.unshare` en el hijo y compruebe el código 125 y que el programa no se ejecuta.
- **Remedio (test):** a decidir en el challenge cómo provocarlo sin simular lógica propia (por ejemplo, agotando el límite de espacios de nombres de usuario del proceso).
- **Ampliación:**
  1. **Challenge.** El esqueleto daba por hecho que no hay forma portable de hacer fallar `os.unshare` sin privilegios. Medido con [`sonda_local.py`](02-sondas/sonda_local.py): tras un `os.unshare(os.CLONE_NEWUSER)` sin mapear identificadores, el siguiente falla con `EPERM` (errno 1), y el sandbox lanzado desde ese proceso con `isolate_network=True` devuelve `success=False`, código 125, `stdout` vacío y `SFA_NETWORK_NOT_ISOLATED` ([`sonda_local.out`](02-sondas/sonda_local.out)). Es una condición real del kernel, sin simular nada propio.
  2. **Verificación.** El test corre en un intérprete propio, porque entrar en un espacio de nombres no se deshace. Donde `os.unshare` no esté disponible, se salta, igual que los dos `test_p09_*`. Sin bloqueos.
  3. **Implementación.** Solo test, en `tests/test_plan_02.py`. Un subproceso hará `os.unshare(os.CLONE_NEWUSER)` y después ejecutará `SubprocessPythonSandbox(isolate_network=True).execute_code("print(41 + 1)")`, imprimiendo el resultado.
  4. **Tests.** `test_p05_failed_network_isolation_stops_before_running_the_program`: exige `(success, returncode, stdout, stderr) == (False, 125, "", "SFA_NETWORK_NOT_ISOLATED")`. Mutación para la verificación por reversión: quitar el `sys.exit(125)` del *runner*. **Aceptación:** `pytest tests/test_plan_02.py -k p05` pasa en el host de desarrollo sin saltarse.
  5. **Documentación.** Ninguna: el comportamiento ya está descrito en README y `claude.md`.
  - **Cierre.** Verificado con la sonda. Se cayó «no hay forma portable de provocarlo». No queda nada abierto.
- **Estado:** AUDITADO

### 2.3 Defectos menores

#### P6. Un registro ajeno en el log idempotente no da un error de integridad
- **Evidencia:** `IdempotentActionLog._apply` hace `json.loads(record)` y lee `entry["action"]` y `entry["phase"]` ([sinks.py:347-348](../../src/sfa/assiah/sinks.py#L347-L348)). Medido: con el registro `{"x": 1}` en el WAL, abrir el log lanza `KeyError`; con `no es json`, `JSONDecodeError`. Solo la fase desconocida lanza `WalIntegrityError`.
- **Daño:** camino abierto: quien capture `WalIntegrityError` para tratar un log corrupto no captura estos dos casos.
- **Sesgo:** conservador: falla, pero con otro tipo.
- **Falsación:** que cualquier registro que no sea una acción válida lance `WalIntegrityError`.
- **Remedio (código):** un solo tipo de error para un registro inválido.
- **Ampliación:**
  1. **Challenge.** Un registro que no es una acción válida es un problema de integridad del log, sea cual sea su forma. Un solo tipo de error permite a quien abre el log tratarlo en un solo sitio.
  2. **Verificación.** `JSONDecodeError` es un `ValueError`; un registro que es una lista da `TypeError` al indexarlo; uno sin las claves, `KeyError`. Los tres se capturan juntos. Sin bloqueos.
  3. **Implementación** (en `sinks.py`, `IdempotentActionLog._apply`). La lectura de `action` y `phase` irá dentro de un `try`; `ValueError`, `KeyError` y `TypeError` se convertirán en `WalIntegrityError` con el registro en el mensaje y la excepción original encadenada.
  4. **Tests.** `test_p06_foreign_records_raise_integrity_error`, parametrizado con `{"x": 1}`, `no es json`, `[1, 2]` y `{"action": "a"}`. `test_p10_unknown_phase_in_the_log_is_an_integrity_error` no cambia. **Aceptación:** `pytest tests/test_plan_02.py -k p06` pasa.
  5. **Documentación.** `claude.md` Layer 4: «Any record that is not a valid action raises `WalIntegrityError`.»
  - **Cierre.** Verificado contra `sinks.py:347-348` y la sonda (`KeyError`, `JSONDecodeError`). No queda nada abierto.
- **Estado:** AUDITADO

#### P7. `rewinds` informa una ronda más de las que se hicieron cuando el grafo se agota
- **Evidencia:** el contador se incrementa antes de comprobar la cota ([graph.py:178-179](../../src/sfa/yetzirah/graph.py#L178-L179)) y el estado `EXHAUSTED` se deduce de `rewinds > max_graph_rewinds` ([graph.py:230](../../src/sfa/yetzirah/graph.py#L230)). Medido con `max_graph_rewinds=2` y un verificador que siempre invalida: `rewinds == 3` y 3 ejecuciones del nodo invalidado.
- **Daño:** documental: la cifra cuenta la invalidación rechazada como si se hubiera hecho.
- **Sesgo:** neutro.
- **Falsación:** que `rewinds` no supere nunca `max_graph_rewinds`.
- **Remedio (código):** comprobar antes de incrementar y deducir `EXHAUSTED` de la decisión, no del contador.
- **Ampliación:**
  1. **Challenge.** El contador tiene que decir cuántas invalidaciones se hicieron. Hoy el estado `EXHAUSTED` se deduce de que el contador supere la cota, y por eso tiene que superarla. El estado terminal se guardará cuando se toma la decisión, que es además más simple que deducirlo después.
  2. **Verificación.** `invalidate()` es pública y permite volver a llamar a `run()`: el estado terminal guardado se reinicia al empezar cada `run()`. Comparte fichero con P2 y P8; van seguidos. Sin bloqueos.
  3. **Implementación** (en `graph.py`).
     - En `_apply`: si `self._rewinds >= self._max_rewinds`, falla con `EXHAUST` sin incrementar; si no, incrementa.
     - `_fail` guardará el estado terminal según la decisión: `BLOCK` da `BLOCKED`, `EXHAUST` da `EXHAUSTED`, el resto `REJECTED`. Si ya hay uno guardado, gana el más grave, en ese orden.
     - `run()` devolverá `ACCEPTED` si todos los nodos están `VALID`, y si no, el estado guardado.
  4. **Tests.** `test_p07_rewinds_never_exceed_the_bound`: con cota 2 y un verificador que siempre invalida, `rewinds == 2`, estado `EXHAUSTED` y 3 ejecuciones del nodo invalidado; con cota 0, `rewinds == 0`. `test_p15_rewinds_are_bounded` no cambia. **Aceptación:** `pytest tests/test_plan_02.py -k p07` pasa.
  5. **Documentación.** `claude.md` Layer 3: «`rewinds` counts the invalidations performed and never exceeds `max_graph_rewinds`.»
  - **Cierre.** Verificado contra `graph.py:178-179` y `:230`, y con la sonda (`rewinds == 3` con cota 2). No queda nada abierto.
- **Estado:** AUDITADO

#### P8. Cuando el grafo se detiene, los demás resultados de esa oleada no dejan traza
- **Evidencia:** al primer resultado que detiene el grafo, el bucle sale ([graph.py:223](../../src/sfa/yetzirah/graph.py#L223)). Medido con dos nodos en la misma oleada, uno bloqueante: `executions == (('a', 1), ('b', 1))` y la traza tiene un solo registro, el de `a`. Es la restricción que anota el §14.4 del plan 01.
- **Daño:** documental: una ejecución real sin registro. `claude.md` dice «each decision on a node result», y sobre ese resultado no se toma decisión.
- **Sesgo:** neutro.
- **Falsación:** que cada ejecución contada en `executions` tenga un registro en la traza, o que la documentación diga cuáles no lo tienen.
- **Remedio (código o documentación):** a decidir en el challenge: trazar el descarte, o dejar la restricción escrita en README y `claude.md`.
- **Ampliación:**
  1. **Challenge.** Dos opciones: documentar que esos resultados no se trazan, o no descartarlos. Los nodos ya corrieron y sus resultados son trabajo válido: aplicarlos todos antes de detener el grafo deja cada ejecución con su decisión y su registro, y conserva los artefactos de las ramas que no fallaron. Es lo coherente con Hod, que registra todo lo que pasó.
  2. **Verificación.** Cambia un comportamiento observable: en una oleada con un nodo bloqueante, el artefacto de su hermana pasa a existir. Dos tests existentes afirman lo contrario y se ajustan. La métrica `efficiency` solo cuenta escenarios aceptados y no cambia. Si dos resultados de la oleada detienen el grafo, gana el estado más grave (P7). Sin bloqueos.
  3. **Implementación** (en `graph.py`, `run()`). El bucle que aplica los resultados de una oleada los recorrerá todos; un resultado que detiene el grafo marcará la parada sin interrumpir el recorrido.
  4. **Tests.** Nuevo: `test_p08_every_execution_of_a_stopped_wave_is_traced` (dos nodos en la oleada, uno bloqueante: dos registros de traza, el artefacto de la hermana en `VALID`, el grafo en `LoopStatus.BLOCKED`, y tantos registros como ejecuciones). Cambian: `test_p14_executions_count_every_run_of_a_wave` (su aserción `artifacts == ()` pasa a esperar el artefacto de `b`) y `test_workflow_insufficient_evidence_blocks` (`versions` pasa de vacío a `challenge` en versión 1). **Aceptación:** `pytest tests/test_plan_02.py -k p08` pasa y la suite completa pasa.
  5. **Documentación.** `claude.md` Layer 3: «A wave is applied whole: every node execution is decided and traced, and the graph stops after the wave if any of its results blocks or fails.»
  - **Cierre.** Verificado contra `graph.py:223` y la sonda (2 ejecuciones, 1 registro). Se cayó dejarlo como restricción documentada. No queda nada abierto.
- **Estado:** AUDITADO

### 2.4 Documentales y mediciones

#### P9. El *harness* de `sfa_ai` no tiene ningún ejemplo ejecutable
- **Evidencia:** `HarnessPolicyGate`, `ToolFailure`, `ToolSpec`, `HarnessRunState`, `HarnessRunStateRota`, `ArtifactRef` y los dos `from_contract` solo aparecen en los tests y en los `__init__.py` (tabla de símbolos del [informe 03](../audits/2026-12-23/03-integracion-harness-loops-graphs.md), §3). `ex07` usa el contrato, el grafo y el registro idempotente, no la puerta de herramientas. Era el P33 del plan 01.
- **Daño:** documental: la mitad del *harness* no se puede ver funcionando.
- **Sesgo:** neutro.
- **Falsación:** que un ejemplo ejecute herramientas a través de `HarnessPolicyGate` bajo un `RunContract`, guarde su `HarnessRunState` y termine con `exit=0`.
- **Remedio (código de ejemplo):** un ejemplo nuevo o una ampliación de `ex07` en la que `discover` lea el corpus a través de la puerta.
- **Ampliación:**
  1. **Challenge.** Ampliar `ex07` mezclaría la puerta de herramientas con los cinco escenarios de `eval_workflows.py` y con el presupuesto de las rondas. Un ejemplo propio y pequeño ejercita de una vez todos los símbolos que hoy solo tienen tests: los dos `from_contract`, `HarnessPolicyGate`, `ToolSpec`, `ToolFailure`, `HarnessRunState` y `HarnessRunStateRota`.
  2. **Verificación.** Determinista y sin red: planificador simulado y un corpus en un diccionario. Tras el P15, `HarnessPolicyGate.invoke` se pasa tal cual a `execute_with_observation`, que converge cuando un plan de un solo paso lleva un `reasoning` que empieza por `FINAL` y termina sin converger ante un fallo no recuperable. El P1 lo ejecutará en cuanto entre en el bloque de verificación del README, y el protocolo de Windows lo recoge con su patrón `ex0*`. Sin bloqueos.
  3. **Implementación.** `examples/ex08_harness_tool_gate/main.py`, con `run_demo(wal_path)`:
     - Un `RunContract` con la herramienta `search`, la fuente `corpus` y un presupuesto de llamadas.
     - Dos corridas con `SwarmOrchestrator.from_contract` y `gate.invoke` como ejecutor de herramientas. En la primera, el planificador simulado busca en una fuente no aprobada: la puerta devuelve `SOURCE_NOT_ALLOWED`, la llamada no llega al *handler* y el bucle termina sin converger. En la segunda busca en `corpus` y cierra con `FINAL`.
     - Tras cada corrida, un `HarnessRunState` (fase, estado, defectos sin resolver, llamadas usadas) se guarda en un WAL con `HarnessRunStateRota`; al final se vuelven a leer los dos.
  4. **Tests.** En `tests/test_examples.py`: `test_ex08_gate_blocks_unapproved_source_and_run_state_resumes` (la primera corrida no converge y su estado guardado lleva el defecto `SOURCE_NOT_ALLOWED`; la segunda converge; una sola llamada llegó al *handler* en total; los dos estados leídos del WAL son iguales a los guardados). **Aceptación:** ese test pasa y `python examples/ex08_harness_tool_gate/main.py` termina con `exit=0`.
  5. **Documentación.** README: línea de `ex08` en la estructura del repositorio y en el bloque de verificación; viñeta *Harness* de «Work Graphs»: «`ex08` runs it end to end.» Informe 03 del plan 01: no se toca, está sellado.
  - **Cierre.** Verificado contra `reconciler.py:196-229` y la tabla de símbolos del informe 03. Se cayó ampliar `ex07`. No queda nada abierto.
- **Estado:** AUDITADO

#### P10. Los valores `xhigh` y `max` de `reasoning_effort` no se han verificado contra la API
- **Evidencia:** `reasoning_effort: Literal["low", "medium", "high", "xhigh", "max"]` ([adapters.py:50](../../src/sfa_ai/adapters.py#L50), [adapters.py:290](../../src/sfa_ai/adapters.py#L290)). El titular confirmó el nombre del modelo (P29 del plan 01), no estos dos valores. Los tests usan un transporte simulado.
- **Daño:** camino abierto: un valor que la API rechace falla en la primera llamada real. El valor por defecto, `medium`, no está afectado.
- **Sesgo:** optimista.
- **Falsación:** que una llamada real con cada uno de los dos valores devuelva un plan, o que el tipo admita solo los valores verificados.
- **Remedio (medición del titular o código):** una llamada real con credenciales del titular, o reducir el `Literal`.
- **Ampliación:**
  1. **Challenge.** Es una lista de valores permitidos, y esta arquitectura solo permite lo verificado. La forma barata de verificarlo es una llamada real por valor, que solo puede hacer quien tiene credenciales. [`sonda_reasoning_effort.py`](02-sondas/sonda_reasoning_effort.py) hace tres llamadas pequeñas (`medium` de control, `xhigh` y `max`) y no escribe la clave.
  2. **Verificación.** Sin `OPENAI_API_KEY` la sonda termina con código 2 y no mide (comprobado).
     - Se intentó medir el 2026-12-23 en la sesión de Windows: `OPENAI_API_KEY` no existe en ese entorno y la sonda no se ejecutó.
     - **Decisión del titular (2026-12-23):** se retiran `xhigh` y `max` hasta que una llamada real los confirme. La sonda queda en el repositorio para ese día. Sin bloqueos.
  3. **Implementación** (en `adapters.py`). `xhigh` y `max` se retirarán del `Literal` de `LLMConfig.reasoning_effort` y del de `build_gpt61_sol_planner`, que quedarán en `low`, `medium` y `high`.
  4. **Tests.** Ninguno nuevo de unidad: el tipo lo comprueba mypy. **Aceptación:** `grep -c "xhigh" src/sfa_ai/adapters.py` devuelve 0, `grep -c 'Literal\["low", "medium", "high"\]' src/sfa_ai/adapters.py` devuelve 2, y el gate completo pasa.
  5. **Documentación.** `claude.md` (`adapters.py`): «`reasoning_effort` accepts `low`, `medium` and `high`.» El README no nombra esos valores.
  - **Cierre.** Verificado contra `adapters.py:50` y `:290`; ningún otro fichero de `src/`, `examples/`, `tests/` ni `benchmarks/` usa esos dos valores. Se cayó esperar a la medición: sin clave disponible, lo no verificado se retira. No queda nada abierto.
- **Estado:** AUDITADO

#### P11. El coste de la segunda validación del P4 no está medido
- **Evidencia:** cuando `on_commit` devuelve un objeto distinto, Guevurá valida otra vez ([engine.py:483](../../src/sfa/yetzirah/engine.py#L483)). En el enjambre ocurre en cada commit, porque `_record_approved_plan` devuelve un estado nuevo. El §10 del plan 01: «se contaron 3 revalidaciones en los escenarios; no se midió su tiempo».
- **Daño:** ninguno conocido: falta la cifra.
- **Sesgo:** neutro.
- **Falsación:** una medición del tiempo de `execute_goal` con y sin la segunda validación, con su dispersión.
- **Remedio (medición):** medir; si el coste importa, el challenge decide si el enjambre puede evitarla sin perder la garantía.
- **Ampliación:**
  1. **Challenge.** Medido con [`sonda_local.py`](02-sondas/sonda_local.py), 5 tandas de 300 despachos con un plan de dos pasos (una consulta SQL y un programa Python) y el guard completo: el despacho entero tiene una mediana de 534 µs (505 a 557) y una validación de Guevurá, 229 µs (223 a 251). La segunda validación es el 43 % del despacho cuando el planificador es simulado. Con un planificador real, una llamada a un LLM tarda cientos de milisegundos: 229 µs es menos de una milésima. Evitarla exigiría una excepción a la regla del P4 del plan 01, que es una garantía de seguridad. No compensa.
  2. **Verificación.** El umbral que se fijó antes de medir era 1 ms; la medición queda 4 veces por debajo. Sin bloqueos.
  3. **Implementación.** Ninguna de código.
  4. **Tests.** Ninguno. **Aceptación:** `PYTHONPATH=src python docs/plans/02-sondas/sonda_local.py` imprime la línea `[P11]`, y `grep -c "second Guevura pass" claude.md` devuelve 1.
  5. **Documentación.** `claude.md` (`reconciler.py`): «In `SwarmOrchestrator` every commit costs a second Guevura pass, because `on_commit` returns a new state: 0.2 to 0.3 ms measured for a two-step plan.»
  - **Cierre.** Verificado con la sonda. Se cayó la predicción de «decenas de microsegundos»: son cientos, y aun así por debajo del umbral. No queda nada abierto.
- **Estado:** AUDITADO

#### P12. Windows está medido en una sola máquina y con una sola versión de Python
- **Evidencia:** las tres corridas de [`gate-win11.out`](01-sondas/gate-win11.out) son de Windows 11 10.0.26300 con Python 3.13.14. El proyecto declara Python 3.12+ y en Linux se verifica con 3.12 y 3.14.
- **Daño:** camino abierto: una diferencia entre versiones de Python en Windows.
- **Sesgo:** optimista.
- **Falsación:** que el protocolo del P27 del plan 01 pase en Windows con Python 3.12 y con 3.14.
- **Remedio (medición del titular):** repetir el protocolo con esas dos versiones.
- **Ampliación:**
  1. **Challenge.** El proyecto declara `requires-python = ">=3.12"` y en Linux se verifica con 3.12 y 3.14. En Windows solo consta 3.13. La versión que más importa es 3.12, el suelo declarado: es la única en la que `ZeroGCBuffer` toma la rama sin el parámetro `track` de `SharedMemory`.
  2. **Verificación.** Predicción escrita antes de medir: el gate pasa en las dos versiones con los mismos 16 tests saltados. Se intentó el 2026-12-23: la máquina de Windows solo tiene Python 3.13 de Microsoft Store, sin lanzador `py`, y la sesión no instala intérpretes por su cuenta.
     - **Decisión del titular (2026-12-23):** el punto se cierra dejando escrito que en Windows la versión verificada es la 3.13. Sin bloqueos.
     - **Medición posterior al sello (2026-12-23):** el titular instaló Python 3.12 y 3.14 en la máquina de Windows y el gate pasa con los dos (§11). La frase nombra las tres versiones.
  3. **Implementación.** Ninguna de código: solo la frase de plataformas.
  4. **Tests.** Ninguno nuevo. **Aceptación:** `grep -c "Windows 11 (Python 3.12, 3.13 and 3.14)" README.md claude.md` devuelve 1 en cada fichero.
  5. **Documentación.** README (plataformas) y `claude.md` §3.5: «The WAL and `ZeroGCBuffer` are verified on Linux (Python 3.12 and 3.14) and on Windows 11 (Python 3.12, 3.13 and 3.14).»
  - **Cierre.** Verificado contra `pyproject.toml:10` y la cabecera de `gate-win11.out`. Se cayó medir 3.12 y 3.14 en Windows durante la ampliación, porque la máquina no los tenía; se midieron después del sello (§11). No queda nada abierto.
- **Estado:** AUDITADO

### 2.5 Presentación y publicación

#### P13. El README explica la arquitectura con un diagrama ASCII y sin ninguna imagen
- **Evidencia:** el único diagrama es un bloque de texto de 45 líneas ([README.md:50-94](../../README.md#L50-L94)). Fuera de los *badges*, el README no enlaza ninguna imagen (`grep` de `svg`, `png`, `<img` y `![`). `docs/diagrams/` existe, vacía y sin versionar. El bloque ASCII dibuja Kéter en una capa y Jojmá y Biná en otra, como tres cajas: no muestra la tríada como una unidad, que es el invariante rector, ni los retornos (*Or Jozer*).
- **Daño:** documental, **hoy**: la pieza que explica la arquitectura es la más difícil de leer y no enseña sus dos ideas centrales.
- **Sesgo:** neutro.
- **Falsación:** que existan los tres SVG, que el README los empotre en orden, y que un test compare cada uno con `axioms.py`: los 10 nodos con su índice y su nombre, exactamente los 11 pares canónicos, Daát fuera de los nodos y las cuatro capas; y que cada fichero sea XML bien formado y autocontenido (sin *scripts* ni recursos externos).
- **Remedio (diagramas, test y README):** petición del titular, tres SVG en `docs/diagrams/`:
  1. **Básico y visual:** el Árbol de la Vida con los nombres y símbolos que intervienen en la arquitectura y la función de cada uno, y las cuatro capas (Atziluth, Briah, Yetzirah, Assiah) con la suya.
  2. **Flujo:** la misma figura explicando el descenso 0 → 9, los retornos, el Tzimtzum y el rol arquitectónico de cada etapa, con la tríada superior como una sola unidad.
  3. **Ingeniería:** la versión completa, que sustituye al diagrama ASCII.
  
  Los tres van empotrados en el README, en ese orden.
- **Ampliación:**
  1. **Challenge.**
     - **Decisión del titular (2026-12-23):** cada Sefirá lleva su nombre en latino y en hebreo y su color tradicional; de Jésed y Guevurá hacia abajo, además, su nombre planetario.
     - Un SVG escrito a mano puede desviarse del código. Los tres se generarán con un script de la librería estándar que lee `SephirotNode` y `CANONICAL_ROTA_PAIRS` de `axioms.py`: los 10 nodos y los 11 pares salen del código, y un test compara los ficheros con lo que el script produce.
     - Los datos de presentación (hebreo, color, planeta, función) viven en el script, no en `src/`: Atziluth se queda con los axiomas.
     - El dibujo usa los 11 pares canónicos del proyecto, no los 22 senderos de la figura tradicional: es el mapa de esta arquitectura.
     - El reparto por capas es el que ya enseña el README: Kéter en Atziluth; Jojmá y Biná en Briah; de Jésed a Yesod en Yetzirah; Maljút en Assiah. Encima, un contorno une Kéter, Jojmá y Biná como una sola unidad, rotulado `RunContract`. Daát se dibuja como un bus de trazo discontinuo, sin número y fuera de la cuenta de nodos.
  2. **Verificación.** GitHub muestra un SVG enlazado como imagen y descarta *scripts*: los ficheros serán estáticos, sin recursos externos ni fuentes incrustadas, con fondo propio para leerse igual en modo claro y oscuro, y con `<title>` y `<desc>`. El texto hebreo depende de las fuentes del visor, que cualquier sistema actual trae. La tabla de nombres hebreos y colores procede del conocimiento del agente y no del repositorio: va al registro del §5 para que el titular la repase. Sin bloqueos.
  3. **Implementación.**
     - `docs/diagrams/build_diagrams.py` (librería estándar): escribe los tres ficheros.
     - `docs/diagrams/01-tree-names-and-layers.svg`: el Árbol con los tres pilares; en cada Sefirá, su número, nombre latino, nombre hebreo, color y una línea con su función; las cuatro capas como bandas con su nombre latino y hebreo y su función; los 11 pares numerados.
     - `docs/diagrams/02-tree-flow-and-tzimtzum.svg`: la misma figura con el descenso 0 → 9 (*Or Yashar*), los retornos (*Or Chozer*: Guevurá → Daát/Shin → Jésed; Hod → Tiféret y Hod → Yesod al deshacer; Maljút → Kéter con las observaciones), el Tzimtzum como el sellado de la tríada antes del descenso, y el rol arquitectónico de cada etapa.
     - `docs/diagrams/03-tree-engineering.svg`: la versión completa: los *hooks* del motor en cada nodo, las dos fases del commit con `_io_lock` y `_lock`, el bus `ContextVar` y Shin, el WAL, el sandbox y el runtime de grafos.
     - README, sección «Flow Topology»: el primero tras el párrafo inicial, el segundo tras los párrafos del flujo, y el tercero en el lugar del bloque ASCII, que se retira. Cada imagen con su texto alternativo.
     - Tabla de presentación (escala de colores de la Reina):

       | N.º | Latino | Hebreo | Color | Planeta |
       | --: | :-- | :-- | :-- | :-- |
       | 0 | Kéter | כתר | Blanco | — |
       | 1 | Jojmá | חכמה | Gris | — |
       | 2 | Biná | בינה | Negro | — |
       | 3 | Jésed | חסד | Azul | Júpiter |
       | 4 | Guevurá | גבורה | Rojo | Marte |
       | 5 | Tiféret | תפארת | Amarillo | Sol |
       | 6 | Nétsaj | נצח | Verde | Venus |
       | 7 | Hod | הוד | Naranja | Mercurio |
       | 8 | Yesod | יסוד | Violeta | Luna |
       | 9 | Maljút | מלכות | Cuatro colores: citrino, oliva, bermejo y negro | Tierra |

       Daát: דעת. Capas: Atziluth אצילות, Briah בריאה, Yetzirah יצירה, Assiah עשיה. En los diagramas, los planetas van en inglés, como el resto del README.
  4. **Tests.** Fichero nuevo `tests/test_diagrams.py`:
     - `test_diagram_is_well_formed_and_self_contained[…]`: XML válido, sin `<script>` y sin referencias externas.
     - `test_diagram_matches_the_axioms[…]`: exactamente 10 elementos con `data-node` de 0 a 9 y el nombre de `SephirotNode`; exactamente 11 con `data-pair`, cuyos extremos coinciden con `CANONICAL_ROTA_PAIRS`; Daát con `data-bus` y sin `data-node`; 4 con `data-layer`.
     - `test_diagrams_are_up_to_date`: cada fichero es idéntico a lo que genera el script.
     - `test_readme_embeds_the_three_diagrams_in_order`: el README enlaza los tres en orden y ya no contiene el bloque ASCII.
     - **Aceptación:** `pytest tests/test_diagrams.py` pasa.
  5. **Documentación.** Es el propio punto, más una línea en la estructura del repositorio del README: `docs/diagrams/` «Tree of Life diagrams, generated from the axioms by `build_diagrams.py`».
  - **Cierre.** Verificado contra `README.md:50-94`, `axioms.py` y la carpeta vacía `docs/diagrams/`. Queda para el repaso del titular la tabla de nombres hebreos y colores (§5), que no bloquea.
- **Estado:** AUDITADO

#### P14. El repositorio es privado y no ha pasado un control de publicación
- **Evidencia (medida el 2026-12-23):**
  - **Visibilidad:** `gh repo view` devuelve `PRIVATE`, licencia MIT. El objetivo del titular es publicarlo y dar el proyecto por cerrado.
  - **Secretos:** una búsqueda por patrones de claves (`sk-…`, `AKIA…`, `ghp_…`, claves privadas PEM, `api_key = "…"`) no encuentra nada en el árbol ni en `git log --all -p`. Es una búsqueda por patrones, no una garantía.
  - **Datos personales:** `docs/plans/01-sondas/gate-win11.out` contiene la ruta de usuario de Windows (2 líneas con `C:\Users\…`). El historial tiene dos direcciones de correo de autor (17 commits con una y 38 con la otra), y una de ellas aparece escrita en tres líneas de `docs/audits/2026-11-25/01-auditoria-completa-sfa-v1.1.0.md`.
  - **Completitud:** 89 ficheros versionados, ninguno de `__pycache__` ni `egg-info`. Existen `LICENSE`, `CITATION.cff` y `README.md`; no existen `SECURITY.md`, `CONTRIBUTING.md` ni `.github/`. La descripción del repositorio en GitHub dice «Industrial-grade deterministic, fractal, and Zero-GC … anti-hallucination AI agent swarms» y lleva el *topic* `category-theory`; el README auditado no usa ninguno de esos términos.
  - **Integridad:** `pyproject.toml` y `CITATION.cff` declaran 1.2.0 y la última etiqueta de git es `v1.1.0`.
- **Daño:** camino abierto: publicar no se puede deshacer en la práctica, porque lo publicado se copia y se indexa.
- **Sesgo:** optimista si se publica sin este control.
- **Falsación:** una lista de comprobación ejecutable, con su salida guardada en el repositorio, en verde antes de cambiar la visibilidad.
- **Remedio (control y decisiones del titular):** tres bloques. Secretos y datos personales, en el árbol y en el historial. Completitud: licencia, citación, README veraz, comandos ejecutables y metadatos del repositorio coherentes con la documentación. Integridad: gate en Linux y Windows, etiqueta `v1.2.0`, árbol limpio y `origin` al día. El cambio de visibilidad lo hace el titular, al final.
- **Ampliación:**
  1. **Challenge.** El control tiene que ser ejecutable y dejar su salida, igual que el gate: una lista revisada a ojo no se puede repetir. Se escribe con la librería estándar; una herramienta externa de detección de secretos rompería la regla de cero dependencias para una comprobación que cabe en unas expresiones regulares. Lo que no se puede deshacer se decide antes y lo decide el titular.
  2. **Verificación.** Cuatro cosas piden decisión, cada una con su recomendación:
     - **Correos del historial.** Quitarlos exige reescribir historial publicado: cambian todos los *hashes*, incluidos los que citan los planes y el sello. Recomendación: aceptarlos. Son la identidad con la que el titular firma.
     - **Ruta de usuario en `gate-win11.out`.** Recomendación: sustituir el nombre de usuario por `<user>` en sus 2 líneas y decirlo en la cabecera del fichero. No cambia ningún resultado.
     - **Descripción y *topics* de GitHub.** Recomendación: usar la descripción de `pyproject.toml` y retirar `category-theory`. Es un cambio visible desde fuera: lo ejecuta el titular, o el agente con su visto bueno expreso.
     - **`SECURITY.md` y `CONTRIBUTING.md`.** Las reglas del proyecto solo admiten en la raíz el README y los ficheros de instrucciones. Recomendación: una sección «Security» en el README que remita al aviso privado de vulnerabilidades de GitHub, y ningún fichero nuevo.
     - **Decisión del titular (2026-12-23):** de acuerdo con las cuatro recomendaciones: se aceptan los correos del historial, se sustituye el nombre de usuario por `<user>`, GitHub lleva la descripción de `pyproject.toml` sin el *topic* `category-theory`, y la política de seguridad va en una sección del README. Sin bloqueos.
  3. **Implementación.**
     - `docs/plans/02-sondas/control_publicacion.py` (solo lectura), que comprueba y termina con código 0 solo si todo pasa. Tiene tres modos: sin argumentos comprueba el estado final; `--pre-commit` omite las comprobaciones de estado de git, para ejecutarlo antes del commit; `--release` añade la de la etiqueta:
       1. Secretos: los patrones de claves, sin coincidencias en el árbol ni en `git log --all -p`.
       2. Datos personales: ninguna ruta de usuario (`/home/…`, `/media/…`, `C:\Users\…`) en ficheros versionados.
       3. Árbol: ningún `__pycache__`, `egg-info` ni fichero de más de 1 MB; el único binario es el whitepaper.
       4. Completitud: existen `LICENSE`, `CITATION.cff` y `README.md`; la versión coincide en `pyproject.toml`, `CITATION.cff`, README y `claude.md`; cada enlace relativo de README y `docs/` apunta a un fichero que existe.
       5. Integridad: árbol limpio y `origin/main` igual a `HEAD`; con `--release`, una etiqueta `v<versión>` que apunta a `HEAD`.
     - La salida se guarda en `docs/plans/02-sondas/control_publicacion.out`.
     - En `docs/plans/01-sondas/gate-win11.out`, el nombre de usuario de las 2 rutas `C:\Users\…` pasa a `<user>`, y una línea de cabecera lo dice. Las tres versiones anteriores de ese fichero (commits `dd9e8a3`, `c7a556d` y `ea5450c`) conservan el nombre en el historial: quitarlo de ahí exigiría reescribirlo, igual que los correos.
     - `gh repo edit --description "<descripción de pyproject.toml>" --remove-topic category-theory`, aprobado por el titular.
     - Sección «Security» en el README: «Report vulnerabilities through GitHub's private vulnerability reporting. The guards are defense in depth: the database role and the deployment sandbox are the enforcement boundaries.»
     - Se crea la etiqueta anotada `v1.2.0` sobre el commit del sello de este plan y se publica, con el visto bueno del titular.
     - Lo último, y solo el titular: cambiar la visibilidad del repositorio y activar en GitHub la detección de secretos y la protección de *push*.
  4. **Tests.** Ninguno de unidad: el control es el test. **Aceptación:** con el gate en verde en Linux y en Windows, `python docs/plans/02-sondas/control_publicacion.py` termina con `exit=0` tras el commit y el push; y, con la etiqueta creada, también con `--release`.
  5. **Documentación.** README: la sección «Security» y, en la estructura del repositorio, una nota de que los planes y auditorías de `docs/` están en español.
  - **Cierre.** Verificado con las mediciones del 2026-12-23 que recoge la evidencia del punto. Queda para el final lo que solo hace el titular: aprobar la etiqueta y cambiar la visibilidad.
- **Estado:** AUDITADO

### 2.6 Hallazgos de un informe externo sobre la v1.2.0 (2026-12-23)

El titular aportó un informe externo con cinco huecos. Los cinco se midieron con [`sonda_informe_externo.py`](02-sondas/sonda_informe_externo.py) ([salida](02-sondas/sonda_informe_externo.out)) y se confirman. Ninguno estaba en este plan.

#### P15. Un plan `FINAL` converge aunque la puerta de herramientas haya bloqueado su llamada
- **Evidencia:** `HarnessPolicyGate.execute` convierte un `ToolFailure` en el texto `TOOL_FAILURE {…}` ([harness.py:90](../../src/sfa_ai/harness.py#L90)) y `execute_with_observation` da por convergido un plan de un paso cuyo `reasoning` empieza por `FINAL`, sin mirar qué devolvió la herramienta ([reconciler.py:229](../../src/sfa_ai/reconciler.py#L229)). Medido: un plan `FINAL` que busca en la fuente `secret_hr_salaries`, fuera del contrato, devuelve `converge=True` con 0 llamadas llegadas al *handler* y la observación `SOURCE_NOT_ALLOWED`.
- **Daño:** **hoy**: el orquestador informa de éxito cuando la única acción del plan fue denegada. Los datos no se filtran (la puerta bloquea), pero el resultado es falso.
- **Sesgo:** optimista y de seguridad.
- **Falsación:** que ese mismo plan devuelva `False`, y que un fallo no recuperable detenga los turnos restantes.
- **Remedio (código):** que el bucle de observación reciba el fallo como dato estructurado, no como texto.
- **Ampliación:**
  1. **Challenge.** La información se pierde al convertir el fallo en cadena. `HarnessPolicyGate.invoke` ya devuelve `str | ToolFailure`: el bucle aceptará ese tipo y `execute`, que solo existía para aplanarlo, se retira. Es la misma regla que el resto del plan 01: los defectos viajan estructurados.
  2. **Verificación.** `ToolFailure` vive en `sfa_ai/harness.py`, que `reconciler.py` ya importa. Un ejecutor que devuelve solo `str` sigue siendo válido. `gate.execute` solo lo usan los tests del plan 01, que pasan a `gate.invoke`. Sin bloqueos.
  3. **Implementación.**
     - `ToolExecutor` pasa a devolver `str | ToolFailure`.
     - En `execute_with_observation`: un `ToolFailure` se anota como observación; si no es recuperable, el bucle termina y devuelve `(False, observaciones)`; un turno con algún fallo no converge aunque su plan sea `FINAL`.
     - Se retira `HarnessPolicyGate.execute`.
  4. **Tests.** `test_p15_final_plan_with_denied_tool_does_not_converge`, `test_p15_non_recoverable_failure_stops_the_remaining_turns` (presupuesto agotado) y `test_p15_recoverable_failure_lets_the_loop_continue`. Cambian los tests del plan 01 que pasan `gate.execute`. **Aceptación:** `pytest tests/test_plan_02.py -k p15` pasa y la suite completa pasa.
  5. **Documentación.** `claude.md` (`reconciler.py`): «A tool failure never converges a turn, and a non-recoverable one ends the observation loop.» README (viñeta *Harness*): «Pass `gate.invoke` as the tool executor.»
  - **Cierre.** Verificado con la sonda (bloque G1). No queda nada abierto.
- **Estado:** AUDITADO

#### P16. Un identificador entrecomillado que es palabra reservada salta la lista de tablas del guard SQL
- **Evidencia:** `check_plan` quita las comillas antes de extraer las tablas ([guardrails.py:1113](../../src/sfa_ai/guardrails.py#L1113)) y `_extract_referenced_tables` trata cualquier token igual a una palabra de `CLAUSE_BREAKERS` como fin de la cláusula `FROM` ([guardrails.py:1078](../../src/sfa_ai/guardrails.py#L1078)); además toma por `JOIN` cualquier token que termine en `join` ([guardrails.py:1072](../../src/sfa_ai/guardrails.py#L1072)). Medido con `allowed_tables={"users"}`: el guard acepta `SELECT secrets.secret FROM users AS "where", secrets` y `SELECT secret_amount FROM "order"`, y SQLite las ejecuta devolviendo `[('S',)]` y `[(99,)]`. En sentido contrario, rechaza `SELECT last_join, id FROM users` con `FORBIDDEN_SQL_TABLE: 'id'`.
- **Daño:** **hoy**: dos consultas que leen una tabla no permitida pasan el guard. El guard es defensa en profundidad y la barrera real es el rol de solo lectura de la base de datos, pero la documentación dice que los vectores de salto están verificados.
- **Sesgo:** optimista y de seguridad. El falso positivo sesga hacia lo conservador.
- **Falsación:** que el guard bloquee las dos consultas y acepte la tercera, con las tres ejecutadas en un motor real.
- **Remedio (código y tests):** que un identificador entrecomillado no se interprete nunca como palabra clave.
- **Ampliación:**
  1. **Challenge.** Añadir casos a la lista de palabras no arregla la causa: al quitar las comillas se pierde la diferencia entre un nombre y una palabra clave. El escáner conservará los identificadores entrecomillados como un token marcado; la extracción de tablas no lo tratará como palabra clave y, donde espere una tabla, comparará su contenido exacto con la lista permitida. El falso positivo se arregla comparando con el conjunto cerrado de palabras de `JOIN`, no con una terminación. Es coherente con la regla 2 de `claude.md`: listas cerradas, no patrones.
  2. **Verificación.** Es código de seguridad con muchos tests: la suite del guard y los 11 vectores del plan 01 tienen que seguir en verde, y la sonda de motores reales se repite con los vectores nuevos. Un nombre entrecomillado distingue mayúsculas en PostgreSQL: se compara tal cual, de modo que `"Users"` no equivale a `users` y se rechaza. Sin bloqueos.
  3. **Implementación** (en `guardrails.py`). El paso que neutraliza comillas emitirá cada identificador entrecomillado (comillas dobles, acentos graves o corchetes) como un token con marca; `_extract_referenced_tables` lo contará como relación cuando espere una tabla y lo ignorará como palabra clave; la condición `low.endswith("join")` pasará a la pertenencia a `{"join", "straight_join"}`. Un CTE se identifica por su token exacto, con su grafía y sus comillas: solo se reconoce cuando se referencia escrito igual que en su definición. Un identificador entrecomillado no puede llevar un punto.
  4. **Tests.** `test_p16_quoted_reserved_words_do_not_end_the_from_clause` (los dos vectores, cada uno ejecutado antes en SQLite en memoria para comprobar que lee la tabla prohibida), `test_p16_column_ending_in_join_is_accepted`, `test_p16_quoted_allowed_table_is_accepted` y `test_p16_quoted_table_with_other_case_is_rejected`. Los vectores nuevos se añaden a `sonda_sql_motores.py`. **Aceptación:** `pytest tests/test_plan_02.py -k p16` pasa, `pytest tests -k "sql or p28"` pasa, y la sonda de motores termina con «vectores que un motor lee y el guard acepta: 0».
  5. **Documentación.** README (fila «Database Boundary») y `claude.md` (`guardrails.py`): «Quoted identifiers are never read as keywords and cannot contain a dot; a quoted table name is compared exactly against `allowed_tables`, and a CTE is recognized only when it is referenced with the exact spelling and quoting of its definition.»
  - **Cierre.** Verificado con la sonda (bloque G4) contra SQLite. Queda para la implementación repetir la sonda en PostgreSQL y MySQL.
- **Estado:** AUDITADO

#### P17. Dos verificadores de la misma oleada que invalidan al mismo ancestro hacen oscilar el grafo
- **Evidencia:** al aplicar el primero, el ancestro pasa a `NEEDS_REVALIDATION` y el resultado del segundo se descarta por entradas obsoletas; al aceptar la nueva versión del ancestro se borran sus órdenes de trabajo, y la siguiente invalidación las sustituye en vez de sumarlas ([graph.py](../../src/sfa/yetzirah/graph.py), `_apply`). Medido con dos verificadores y dos defectos distintos sobre `discover`: `EXHAUSTED` con cota 2 (3 rondas) y también con cota 8 (9 rondas).
- **Daño:** **hoy** para cualquier grafo con más de un verificador sobre el mismo nodo: no converge nunca. `ex07` tiene uno solo.
- **Sesgo:** conservador (falla), pero impide un uso legítimo.
- **Falsación:** que ese grafo termine `ACCEPTED`.
- **Remedio (código):** que las órdenes de trabajo de un nodo se acumulen.
- **Ampliación:**
  1. **Challenge.** Una orden de trabajo («excluye esta fuente») sigue siendo cierta después de cumplirla: borrarla obliga al nodo a recordar por su cuenta, y los nodos no tienen memoria. Las órdenes de un nodo se acumularán sin repetir durante toda la corrida. Además, un resultado que invalida a un ancestro ya invalidado en esa misma oleada aporta sus defectos a la misma ronda, sin gastar otra.
  2. **Verificación.** El `discover` de `ex07` excluye todo lo que nombran sus órdenes: acumularlas no cambia su resultado. La comprobación de entradas obsoletas sigue protegiendo los artefactos (P16 del plan 01); solo cambia para los resultados que invalidan. Comparte fichero con P2, P7 y P8. Sin bloqueos.
  3. **Implementación** (en `graph.py`). Las órdenes de cada nodo se guardan como una tupla sin duplicados por huella, a la que cada invalidación añade; no se borran al aceptar el artefacto. En `_apply`, un resultado con `invalidate` cuyo destino ya está en `NEEDS_REVALIDATION` añade sus defectos, se traza como `INVALIDATE_UPSTREAM` y no incrementa `rewinds`.
  4. **Tests.** `test_p17_parallel_verifiers_converge` (el grafo de la sonda termina `ACCEPTED` con `rewinds == 1` y 2 ejecuciones de `discover`) y `test_p17_work_orders_accumulate_across_rounds` (dos verificadores en oleadas distintas). **Aceptación:** `pytest tests/test_plan_02.py -k p17` pasa.
  5. **Documentación.** `claude.md` Layer 3: «Work orders for a node accumulate for the whole run, and invalidations of the same ancestor raised in one wave share a single rewind.»
  - **Cierre.** Verificado con la sonda (bloque G2). No queda nada abierto.
- **Estado:** AUDITADO

#### P18. `produces` con un genérico tumba el grafo, y el hash de un artefacto depende del proceso
- **Evidencia:** `_apply` hace `isinstance(result.payload, node.produces)` fuera de cualquier captura. Medido: con `produces=tuple[str, ...]`, `run()` lanza `TypeError: isinstance() argument 2 cannot be a parameterized generic`. El hash del artefacto es `sha256(repr(payload))`, con un comentario `ponytail:` que ya nombra el límite; medido: el mismo `frozenset` da 3 hashes distintos con 3 valores de `PYTHONHASHSEED`.
- **Daño:** camino abierto: el primero tumba el grafo a mitad de corrida; el segundo hace que un linaje o un `ArtifactRef` guardados no coincidan tras reiniciar el proceso.
- **Sesgo:** el del hash, optimista: dos artefactos iguales parecen distintos, y la comparación entre procesos no vale.
- **Falsación:** que un `produces` no comprobable se rechace al construir el grafo, y que el hash de un artefacto con conjuntos sea el mismo en dos procesos.
- **Remedio (código):** validar `produces` al construir y dar una forma canónica al contenido.
- **Ampliación:**
  1. **Challenge.** Un `produces` inválido es un error de quien define el grafo: se detecta al construir, como las dependencias desconocidas. Para el hash, el comentario `ponytail:` proponía `json.dumps`, que no admite conjuntos ni *dataclasses*; hace falta una función canónica pequeña y recursiva sobre los contenedores de la librería estándar.
  2. **Verificación.** La forma canónica se limita a tipos con valor definido: escalares, cadenas, tuplas y listas en orden, diccionarios y conjuntos ordenados por la forma canónica de sus elementos, y *dataclasses* por sus campos. Cualquier otro objeto se rechaza con `PAYLOAD_NOT_CANONICAL` en vez de usar su `repr`. Una segunda llamada a `run()` sobre un grafo terminado no reejecuta nada: es el comportamiento previsto y se documenta. Sin bloqueos.
  3. **Implementación** (en `graph.py`). En el constructor, un nodo cuyo `produces` no sea una clase produce el error `INVALID_PRODUCES`. Una función `_canonical(payload) -> str` sustituye a `repr` en el hash; un contenido que no sepa representar, o que se contenga a sí mismo, convierte el resultado en el defecto `PAYLOAD_NOT_CANONICAL`. El comentario `ponytail:` se retira.
  4. **Tests.** `test_p18_generic_produces_is_rejected_at_construction`, `test_p18_artifact_hash_is_stable_across_processes` (dos subprocesos con distinto `PYTHONHASHSEED`) y `test_p18_non_canonical_payload_becomes_defect`. **Aceptación:** `pytest tests/test_plan_02.py -k p18` pasa y los ejemplos siguen en `exit=0`.
  5. **Documentación.** `claude.md` Layer 3: «`produces` must be a class; artifact hashes use a canonical form of the payload and are stable across processes. Calling `run()` again resumes the graph: it runs what `invalidate()` marked and what a stop left pending, and nothing else.»
  - **Cierre.** Verificado con la sonda (bloques G3a, G3b y G3c). No queda nada abierto.
- **Estado:** AUDITADO

#### P19. El README no dice para qué sirve la arquitectura
- **Evidencia:** el README describe garantías, capas y ejemplos, y ninguna sección dice en qué problemas encaja. El informe externo propone seis aplicaciones con agentes y cuatro sin ellos. Contrastadas contra el código: cada mecanismo que citan existe, pero varias frases prometen más de lo medido («cero citas inventadas», «cubre casi de forma nativa» el Reglamento Europeo de IA, SOC2 e ISO 42001, «evitando picos de latencia»).
- **Daño:** documental.
- **Sesgo:** optimista si se copian esas frases tal cual.
- **Falsación:** que cada aplicación del README nombre el mecanismo que la sostiene, el ejemplo que lo demuestra si existe, y lo que queda en manos de quien despliega.
- **Remedio (documentación):** una sección «Where It Fits», redactada con ese criterio.
- **Ampliación:**
  1. **Challenge.** Una lista de aplicaciones es una promesa. Vale si cada línea se puede seguir hasta un símbolo y, cuando lo hay, hasta un ejemplo ejecutable. Se quedan fuera las afirmaciones de cumplimiento normativo (nadie las ha verificado, y son jurídicas, no técnicas) y los seis «alcances» de producto, que son estrategia y no documentación de lo que el sistema hace.
  2. **Verificación.** Contraste de cada aplicación:

     | Aplicación | Mecanismo | Demostrado en | Lo que pone quien despliega |
     | :-- | :-- | :-- | :-- |
     | Investigación con citas verificables | `RunContract`, grafo, invalidación selectiva, `ApprovalPackage` | `ex07` | El corpus y la comprobación de vigencia |
     | Contabilidad con invariantes | Guevurá con reglas de dominio, Shin, WAL | `ex06` | Las reglas contables y la conexión al ERP |
     | Analítica texto-a-SQL | Guards, sandbox, sobre de observaciones | `ex02` | El rol de solo lectura de la base de datos, que es la barrera real |
     | Migración de código por módulos | Grafo con verificadores deterministas | Sin ejemplo | Los verificadores (compilador, tipos) |
     | Remediación de incidentes con aprobación humana | `ApprovalPackage`, `IdempotentActionLog` | `ex07`, tras el P20 | Quién aprueba y cómo |
     | Evaluación de expedientes con traza | `BLOCKED`, `limitations`, `DecisionTraceRecord` | `eval_workflows` | Guardar la traza; ninguna norma está verificada |
     | Canalizaciones incrementales de datos | Grafo en memoria, un proceso | `ex07` | Persistir el estado del grafo entre reinicios |
     | Bucles de paso fijo y telemetría local | `ZeroGCBuffer`, `ipc_lock()` | `ex03`, `bench_zero_gc` | Python no es tiempo real: lo medido es 0 bytes asignados, no la latencia |
     | Almacén de estado embebido | Motor con OCC, WAL encadenado | `ex04` | Un solo equipo; todos los escritores usan `WriteAheadLogSink` |
     | Configuración crítica y máquinas de estados | Validación antes de publicar, deshacer | `ex01` | Los validadores |

     Va después de P15, P16 y P20, porque tres filas dependen de ellos. Sin bloqueos.
  3. **Implementación.** Sección nueva en el README, «Where It Fits», después de «Why SFA?»: dos listas (con agentes y sin ellos), una línea por aplicación con el formato «qué resuelve — con qué — ejemplo — qué queda fuera». Una frase final de límites: un solo equipo, sin consenso distribuido, sin garantías de tiempo real y sin certificación normativa.
  4. **Tests.** El test del P1 ya ejecuta los ejemplos citados. Se añade a `tests/test_readme_commands.py` `test_readme_examples_exist`: cada `exNN` nombrado en el README existe en `examples/`. **Aceptación:** ese test pasa y `grep -c -i "EU AI Act\|SOC2\|ISO 42001\|zero hallucination" README.md` devuelve 0.
  5. **Documentación.** Es el propio punto.
  - **Cierre.** Verificado contra los ejemplos y los símbolos de cada fila. Se cayeron las frases de cumplimiento normativo y los alcances de producto. No queda nada abierto.
- **Estado:** AUDITADO

#### P20. Nadie hace cumplir `require_human_approval`
- **Evidencia:** el único uso del campo fuera de su definición es copiarlo al paquete ([graph.py:259](../../src/sfa/yetzirah/graph.py#L259)). `ex07` declara `require_human_approval=True` y publica el paquete en la misma llamada, sin aprobación de nadie.
- **Daño:** documental y de ejemplo: el campo sugiere una puerta que no existe, y el ejemplo de referencia la ignora.
- **Sesgo:** optimista.
- **Falsación:** que el ejemplo no pueda publicar un paquete que requiere aprobación sin recibirla, y que la documentación diga quién la hace cumplir.
- **Remedio (código de ejemplo y documentación):** que la puerta exista donde se ejecuta el efecto.
- **Ampliación:**
  1. **Challenge.** El paquete es una proyección de Yesod: informa, no ejecuta. Quien ejecuta es Maljút, y ahí va la comprobación. Una puerta dentro de la librería exigiría decidir cómo se representa una aprobación (quién, cuándo, con qué firma), que es una ampliación de la API y no un arreglo. Lo mínimo y honesto: el ejemplo la hace cumplir y la documentación dice que el campo viaja en el paquete y lo aplica quien publica.
  2. **Verificación.** `ex07.publish` es el único punto que ejecuta el efecto. `eval_workflows.py` lo llama y tendrá que pasar la aprobación. Sin bloqueos.
  3. **Implementación** (en `ex07`). `publish(package, log, effect, approved_by=None)` lanzará `PermissionError` si el paquete requiere aprobación y `approved_by` está vacío. `run_demo` y `eval_workflows.py` pasarán un aprobador.
  4. **Tests.** En `tests/test_examples.py`: `test_ex07_publication_requires_approval`. **Aceptación:** ese test pasa y `python -m benchmarks.eval_workflows` termina con `exit=0`.
  5. **Documentación.** README («Work Graphs», viñeta *Approval*) y `claude.md` Layer 2: «`requires_human_approval` travels in the package; the code that runs the effect enforces it.»
  - **Cierre.** Verificado con `grep` sobre `src/` y la lectura de `ex07`. No queda nada abierto.
- **Estado:** AUDITADO

---

## 3. Decisiones y mediciones que solo puede dar el titular

| Punto | Qué hace falta |
| :-- | :-- |
| P3 | Resuelto (2026-12-23): se añade `lock_dir` |
| P4 | Resuelto (2026-12-23): la sonda en Windows 11 confirma el defecto. Tras implementar, repetirla |
| P10 | Resuelto (2026-12-23): se retiran `xhigh` y `max` hasta poder medirlos |
| P12 | Resuelto (2026-12-23): se cierra con Windows verificado en Python 3.13 |
| P13 | Resuelto (2026-12-23): nombre latino y hebreo y color tradicional de cada Sefirá, y nombre planetario de Jésed y Guevurá hacia abajo. Queda repasar la tabla del punto |
| P14 | Resuelto (2026-12-23): de acuerdo con las cuatro recomendaciones. Quedan para el final la etiqueta `v1.2.0` y el cambio de visibilidad |

El resto de los puntos se puede ampliar e implementar sin esperar.

---

## 4. Orden propuesto

Por dirección y magnitud del sesgo, y sin conflictos de fichero:

**P16 → P15 → P1 → P2 → P17 → P7 → P8 → P18 → P5 → P6 → P20 → P9 → P11 → P3 → P4 → P10 → P12 → P19 → P13 → P14.**

- P16 y P15 van primero: son de seguridad y hacen daño hoy. P1 y P2 les siguen: sesgan hacia el optimismo.
- P2, P17, P7, P8 y P18 tocan `graph.py`; van seguidos.
- P9 va después de P15, porque el ejemplo nuevo pasa `gate.invoke` al bucle de observación, y de P20.
- P19 va después de P15, P16 y P20, de los que dependen tres de sus filas, y antes de P13: los dos editan el README.
- P3, P4, P10 y P12 esperan una decisión o una medición del titular.
- P13 va después de todos los puntos de código: el diagrama de ingeniería dibuja la arquitectura tal como quede.
- P14 es el último: es el control de cierre y se ejecuta sobre el estado final.

---

## 5. Registro de afirmaciones sin verificar

Heredadas del §10 del plan 01. No tienen punto porque dependen de entornos que están fuera del repositorio; cada una dice qué la resolvería.

- Que `os.unshare(CLONE_NEWUSER | CLONE_NEWNET)` esté disponible fuera del host de desarrollo. Lo resolvería ejecutar `tests/test_plan_01.py -k p09` en cada entorno de despliegue; donde no lo esté, los dos tests se saltan y `isolate_network` falla en cerrado.
- El comportamiento de los vectores SQL en versiones de PostgreSQL y MySQL distintas de 16.16 y 8.0.46, y en otros motores. Lo resolvería repetir `docs/plans/01-sondas/sonda_sql_motores.py` con esos paquetes.
- Que ningún usuario del motor tenga un Guevurá no determinista: el corte por estancamiento compara huellas de defectos y da por hecho que el mismo candidato produce el mismo veredicto. Por eso `stall_patience` nace desactivado en el motor.
- En MySQL sobre Linux los nombres de tabla distinguen mayúsculas: una tabla que solo difiera en mayúsculas de una permitida (`USERS` frente a `users`) pasa el guard, que compara en minúsculas lo no entrecomillado. Exige que esa tabla exista; lo resolvería comparar siempre la grafía exacta, que rechazaría consultas legítimas en PostgreSQL.
- Los valores `xhigh` y `max` de `reasoning_effort` (P10): retirados sin medir. Lo resolvería `sonda_reasoning_effort.py` con una clave. Medidos el 2026-12-23 en el [plan 03](03-evolucion-tras-v1.2.0.md) (P4): la API acepta los dos.

- La tabla de nombres hebreos, colores (escala de la Reina) y planetas del P13 procede del conocimiento del agente, no del repositorio. La resuelve el repaso del titular antes de implementar.
- El P16 está medido contra SQLite; en PostgreSQL y MySQL lo resolverá repetir `sonda_sql_motores.py` con los vectores nuevos.

Fuera de este plan, por irreversible: el whitepaper consta en git como borrado más alta en el commit `3e5bf07`; separarlo exigiría reescribir historial publicado.

Fuera de este plan, un defecto con fecha para el plan 03: `pyproject.toml` declara `license = { text = "MIT" }`, y `setuptools` avisa de que esa forma deja de admitirse el 2027-02-18 (visto al instalar en Windows con Python 3.14 y reproducido en Linux con `pip wheel`). El remedio es la cadena SPDX `license = "MIT"` con `setuptools>=77`; cambia el empaquetado y hay que verificarlo instalando en las dos plataformas.

Fuera de este plan, como candidatos a un plan 03 de evolución (no son defectos): argumentos opcionales en `ToolSpec`; compactación de `IdempotentActionLog`; una puerta de aprobación humana dentro de la librería; `redo()` con efectos externos; un segundo paquete opcional de adaptadores para Assiah; y los alias de nomenclatura que propone el informe externo.

---

## 6. Bloqueos abiertos

Ninguno. Los cuatro que dejó la ampliación se resolvieron el 2026-12-23:

| Punto | Cómo se resolvió |
| :-- | :-- |
| P3 | Decisión del titular: se añade `lock_dir` |
| P4 | Medición en Windows 11: `OSError` a los 9,1 s; el defecto se confirma |
| P10 | Decisión del titular: se retiran `xhigh` y `max` hasta poder medirlos |
| P12 | Decisión del titular: se cierra con Windows verificado en Python 3.13 |
| P14 | Decisión del titular: de acuerdo con las cuatro recomendaciones de publicación |

---

## 7. Afirmaciones que se cayeron al implementar

- **«MySQL ejecuta un alias entrecomillado con comillas dobles que es palabra reservada»** (predicción del P16 al ampliar la sonda de motores). Falso: MySQL 8.0.46 rechaza `users AS "where"` y `users AS "order"`; PostgreSQL 16.16 los ejecuta, y MySQL ejecuta la variante con acentos graves. El guard bloquea los tres ([`sonda_sql_motores.out`](02-sondas/sonda_sql_motores.out): 0 vectores aceptados).
- **«El control de publicación tiene un solo modo»** (P14). La etiqueta va sobre el commit del sello, que todavía no existe al implementar, y el árbol no está limpio antes del commit. El control tiene tres modos.
- **«Sustituir el nombre de usuario lo quita del repositorio»** (P14). Lo quita del árbol; tres commits anteriores lo conservan en el historial.
- **«Las mutaciones del plan 01 siguen valiendo tal cual»**. Cuatro abortaban porque el texto que mutaban cambió con P7, P8 y P17; el arnés se puso al día y se amplió con 21 mutaciones de este plan.
- **«`\\bex(\\d\\d)\\b` encuentra todos los ejemplos del README»** (primera versión de `test_readme_examples_exist`, del agente). No encuentra `ex05_gpt61…`, porque el guion bajo es carácter de palabra. Lección: un extractor se prueba contra la lista que se espera, no contra «al menos uno».

---

## 8. Informe de implementación (2026-12-23)

Ejecución de `challenge-implementar` en el orden del §4, sobre `main`, en un único commit. Línea base: 238 tests, mypy y ruff limpios. Cierre: **290 tests** en Python 3.14 y 3.12 (1 saltado en Linux: el que mide los 12 segundos del cerrojo en Windows), mypy sin errores en 52 ficheros, ruff limpio, los 8 ejemplos y los 2 benchmarks con `exit=0`. Verificación por reversión: 103 mutaciones sobre una copia exportada del índice, 103 detectadas ([`reversiones.out`](02-sondas/reversiones.out)).

| Punto | Qué hace ahora | Cifra medida | Ficheros | Test que lo fija |
| :-- | :-- | :-- | :-- | :-- |
| P16 | Un identificador entrecomillado nunca se lee como palabra clave; `JOIN` es un conjunto cerrado | 0 vectores aceptados en PostgreSQL 16.16, MySQL 8.0.46 y SQLite | `guardrails.py`, `sonda_sql_motores.py` | `test_p16_*` (7) |
| P15 | Un fallo de herramienta no converge un turno; uno no recuperable termina el bucle | El plan `FINAL` con fuente prohibida devuelve `False` | `harness.py`, `reconciler.py` | `test_p15_*` (3) |
| P1 | Un test ejecuta los comandos del README tal como están escritos | 10 comandos, `exit=0` | `tests/test_readme_commands.py` | `test_readme_command_runs_as_written` (10), `test_readme_verification_block_is_found` |
| P2 | Un paquete de aprobación por sumidero | 2 sumideros, 2 paquetes | `graph.py` | `test_p02_*` (3) |
| P17 | Las órdenes de trabajo se acumulan; invalidaciones de la misma oleada comparten ronda | Dos verificadores: `ACCEPTED` con 1 ronda | `graph.py` | `test_p17_*` (2) |
| P7 | `rewinds` cuenta las invalidaciones hechas | Con cota 2, `rewinds == 2` | `graph.py` | `test_p07_*` (2) |
| P8 | La oleada se aplica entera: cada ejecución queda trazada | 3 ejecuciones, 3 registros | `graph.py` | `test_p08_*` (1) |
| P18 | `produces` se valida al construir; el hash usa una forma canónica | 1 hash con 3 semillas distintas | `graph.py` | `test_p18_*` (3) |
| P5 | El fallo en cerrado del aislamiento de red tiene test | Código 125, programa sin ejecutar | `tests/test_plan_02.py` | `test_p05_*` (1) |
| P6 | Cualquier registro inválido del log da `WalIntegrityError` | 5 formas de registro | `sinks.py` | `test_p06_*` (5) |
| P20 | `ex07` no publica sin aprobador | `PermissionError` y 0 efectos | `ex07`, `eval_workflows.py` | `test_ex07_publication_requires_approval` |
| P9 | `ex08`: puerta de herramientas y estado de la corrida en un WAL | 1 llamada llegó al *handler* de 2 corridas | `examples/ex08_harness_tool_gate/` | `test_ex08_gate_blocks_unapproved_source_and_run_state_resumes` |
| P11 | El coste de la segunda validación está escrito | 229 µs | `claude.md` | Aceptación por `grep` |
| P3 | `ZeroGCBuffer` admite `lock_dir` | Un consumidor con otro temporal suma bajo el cerrojo | `engine.py` | `test_p03_*` (2) |
| P4 | En Windows el cerrojo se sondea hasta obtenerlo | En Linux, 1,0 s de espera con 1 s de retención | `engine.py`, `sinks.py` | `test_p04_*` (2; uno solo en Windows) |
| P10 | `reasoning_effort` admite `low`, `medium` y `high` | `grep -c xhigh`: 0 | `adapters.py` | Aceptación por `grep` |
| P12 | La frase de plataformas nombra las versiones medidas | — | `README.md`, `claude.md` | Aceptación por `grep` |
| P19 | Sección «Where It Fits», con cada aplicación ligada a su mecanismo y su ejemplo | 10 aplicaciones; 0 afirmaciones de cumplimiento normativo | `README.md` | `test_readme_examples_exist` |
| P13 | Tres SVG generados desde los axiomas y empotrados en el README | 10 nodos, 11 pares y 4 capas en cada uno | `docs/diagrams/`, `README.md` | `tests/test_diagrams.py` (8) |
| P14 | Control de publicación ejecutable; usuario de Windows fuera del árbol; descripción de GitHub alineada; sección de seguridad | 14 comprobaciones, 0 fallidas | `control_publicacion.py`, `gate-win11.out`, `README.md` | El propio control |

**Qué queda abierto.**

- **Windows:** medido tras la implementación; el resultado está en el §9.
- **Publicación, pasos del titular (P14):** aprobar la etiqueta `v1.2.0` sobre el commit del sello y cambiar la visibilidad.
- **Historial:** el nombre de usuario de Windows y los dos correos siguen en commits anteriores.
- **Sin bloqueos.** El plan se cierra con `/challenge-revision` sobre este commit.

---

## 9. Medición en Windows 11 tras la implementación (2026-12-23)

Ejecutada por el titular sobre `348e69b` (commit `3ef3345`), en Windows 11 10.0.26300 con Python 3.13.14.

| Medición | Resultado |
| :-- | :-- |
| [`sonda_cerrojo_win11.out`](02-sondas/sonda_cerrojo_win11.out) (P4) | Con el cerrojo retenido 12 s por otro proceso, `ipc_lock()` y `materialize()` lo obtienen a los 12,0 s sin excepción. Antes del P4: `OSError` a los 9,1 s |
| [`gate-win11.out`](02-sondas/gate-win11.out): mypy | Sin errores en 52 ficheros |
| ruff | `All checks passed!` |
| pytest | 274 passed, 17 skipped, 0 failed |
| 8 ejemplos | `exit=0` en los 8 |

- Los 17 tests saltados dependen de POSIX: 16 por el sandbox (entre ellos el nuevo `test_p05_*`) y 1 por borrar un fichero abierto.
- `test_p04_lock_outlasts_ten_seconds_on_windows`, que solo corre en Windows, pasa; también `test_p03_*`, `test_p34_*` y los 10 comandos del README.
- Las dos predicciones que quedaban en el §5 sobre Windows se cumplen y salen del registro.

---

## 10. Revisión zero-trust (challenge-revision, 2026-12-23)

Auditoría del commit `348e69b` (`02-arreglos-y-pendientes-del-plan-01: implementación`) contra el código real. Después de él solo hay dos commits con salidas de Windows y su registro en este plan.

### 10.1 Hallazgos y remediación

| # | Punto | Severidad | Hallazgo | Remediación | Test que lo fija |
| :-- | :-- | :-- | :-- | :-- | :-- |
| H1 | P16 | BLOQUEANTE | El guard reconocía un CTE sin distinguir mayúsculas ni comillas, y los motores sí distinguen. Medido: `WITH SECRETS AS (SELECT a FROM users) SELECT * FROM secrets` lee la tabla prohibida en MySQL 8.0.46, también con acentos graves, y la variante con comillas dobles la lee PostgreSQL 16.16. El guard aceptaba las tres. Es anterior a este plan | Un CTE se identifica por su token exacto: grafía y comillas | `test_p16_cte_is_recognized_only_by_its_exact_spelling` (5), `test_p16_cte_with_the_same_spelling_is_accepted` |
| H2 | P3 | BLOQUEANTE | Con un `lock_dir` inexistente, el creador creaba el segmento de memoria, fallaba al abrir el cerrojo y dejaba el segmento sin liberar, con un mensaje pensado para el consumidor | `ValueError` antes de crear o adjuntar el segmento | `test_p03_missing_lock_dir_is_rejected_before_creating_the_segment` |
| H3 | P16 | MENOR | `"public.users"`, que en cualquier motor es un solo identificador, se comparaba como la tabla `users` del esquema `public` | Un identificador entrecomillado no admite punto | `test_p16_dot_inside_a_quoted_identifier_is_rejected` |
| H4 | P18 | MENOR | Un contenido que se contiene a sí mismo tumbaba el grafo con `RecursionError` | Pasa a ser el defecto `PAYLOAD_NOT_CANONICAL` | `test_p18_cyclic_payload_becomes_defect` |
| H5 | P8, P18 | MENOR | `claude.md` decía que un runtime terminado solo reejecuta lo que marca `invalidate()`; uno detenido reanuda además lo que quedó pendiente | Frase precisada | `test_p08_run_again_resumes_what_a_stop_left_pending` |
| H6 | P15 | MENOR | `sonda_informe_externo.py` llama a `HarnessPolicyGate.execute`, que el P15 retiró | Su cabecera dice que mide el estado anterior a la implementación | — |
| H7 | P9 | MENOR | `ex08` guardaba `attempts_remaining` con un valor fijo | Se calcula de los turnos usados | `test_ex08_gate_blocks_unapproved_source_and_run_state_resumes` |
| H8 | P11 | MENOR | «about 0.2 ms»: la medición repetida da 274 µs | «0.2 to 0.3 ms measured» | Aceptación por `grep` |

Todos se cerraron en la primera ronda. El H1 se encontró buscando a propósito nombres que el atacante controla y que el guard y el motor identifican de forma distinta. Lección: un guard léxico que normaliza nombres tiene que normalizarlos como el motor más estricto, no como el más permisivo.

### 10.2 Verificación

| Comprobación | Resultado |
| :-- | :-- |
| `mypy src tests examples benchmarks` | Sin errores en 52 ficheros |
| `ruff check .` | `All checks passed!` |
| `pytest` en Python 3.14 y 3.12 | 300 passed, 1 skipped en los dos (línea base: 238) |
| Gate en Windows 11, sobre `348e69b` | 274 passed, 17 skipped, 0 failed, 8 ejemplos con `exit=0` (§9) |
| Criterios de aceptación de P1 a P20 | Ejecutados uno a uno: pasan todos |
| Sonda SQL en motores reales | 18 vectores en PostgreSQL 16.16 y MySQL 8.0.46: 0 aceptados por el guard ([`sonda_sql_motores.out`](02-sondas/sonda_sql_motores.out)) |
| Verificación por reversión real | 107 mutaciones ([`reversiones.out`](02-sondas/reversiones.out)): 107 detectadas |
| Control de publicación | 14 comprobaciones, 0 fallidas |
| Documentación | 2 bloques Python del README válidos; 10 comandos ejecutados tal como están escritos; los 3 diagramas idénticos a lo que genera el script |

---

## SELLO DE AUDITORÍA (challenge-revision)

- **Estado**: SELLADO Y AUDITADO
- **Alcance verificado**: `P1` a `P20` (100 % conformes)
- **Archivos auditados**:
  - Producción: `src/sfa/yetzirah/engine.py`, `src/sfa/yetzirah/graph.py`, `src/sfa/assiah/sinks.py`, `src/sfa_ai/guardrails.py`, `src/sfa_ai/harness.py`, `src/sfa_ai/reconciler.py`, `src/sfa_ai/adapters.py`.
  - Ejemplos y benchmarks: `examples/ex07_research_graph_pipeline/main.py`, `examples/ex08_harness_tool_gate/main.py`, `benchmarks/eval_workflows.py`.
  - Tests: `tests/test_plan_02.py`, `tests/test_readme_commands.py`, `tests/test_diagrams.py`, `tests/test_examples.py`, `tests/test_plan_01.py`, `tests/test_workflow_regression.py`.
  - Documentación: `README.md`, `claude.md`, `docs/diagrams/build_diagrams.py` y los tres `.svg`.
  - Evidencia: `docs/plans/02-sondas/` (sondas, salidas de Windows 11, control de publicación) y `docs/plans/01-sondas/reversiones.py`, `sonda_sql_motores.py` y `gate-win11.out`.
- **Símbolos y conexiones sellados**:
  - `guardrails.py::SqlReadOnlyGuard` (`QUOTED_MARK`, `JOIN_WORDS`, identidad exacta de los CTE) -> `ex02`, `ex05` y la suite del guard
  - `reconciler.py::ToolExecutor`, `execute_with_observation` -> `harness.py::HarnessPolicyGate.invoke`, `ex08`
  - `harness.py::ToolFailure.as_observation` -> `reconciler.py`
  - `graph.py::GraphRunResult.packages` y `package` -> `ex07`, `eval_workflows.py`
  - `graph.py::_canonical`, `_add_work_orders`, `_stop` -> uso interno del runtime, fijado por `tests/test_plan_02.py`
  - `engine.py::ZeroGCBuffer(lock_dir=…)` -> `tests/test_plan_02.py`
  - `sinks.py::IdempotentActionLog._apply` -> `ex07`, `eval_workflows.py`
  - `ex07::publish(approved_by=…)` -> `ex07::run_demo`, `eval_workflows.py`
  - `docs/diagrams/build_diagrams.py` -> `tests/test_diagrams.py`, `README.md`
- **Verificación técnica**: Tests [OK: 300 en Python 3.14 y 3.12; 274 passed y 17 skipped en Windows 11 sobre `348e69b`] | Linter/Tipos [OK: ruff limpio, mypy sin errores en 52 ficheros] | Documentación [OK: comandos del README ejecutados, diagramas generados desde los axiomas, símbolos citados presentes]
- **Restricciones / Invariantes Vigentes**:
  - Kéter, Jojmá y Biná son una sola unidad sellada; lo que vuelve desde abajo entra por arriba. Los tres diagramas la dibujan así y un test los compara con `axioms.py`.
  - Guard SQL: un identificador entrecomillado nunca es palabra clave ni lleva punto; una tabla entrecomillada y un CTE se comparan con su grafía exacta. Es defensa en profundidad: la barrera es el rol de solo lectura de la base de datos.
  - Bucle de observación: un fallo de herramienta no converge un turno, y uno no recuperable lo termina. El ejecutor es `gate.invoke`.
  - Grafo: un paquete por sumidero; las órdenes de trabajo se acumulan; `rewinds` no supera la cota; cada oleada se aplica entera; `produces` es una clase y el contenido tiene forma canónica.
  - `requires_human_approval` viaja en el paquete; lo hace cumplir quien ejecuta el efecto.
  - `ZeroGCBuffer`: creador y consumidores comparten directorio de cerrojo, el temporal o un `lock_dir` existente; en Windows y en POSIX el cerrojo espera hasta obtenerse.
  - Los comandos del README se ejecutan tal como están escritos en la suite.
  - `reasoning_effort` admite `low`, `medium` y `high`.
  - Publicación: el control `docs/plans/02-sondas/control_publicacion.py` pasa antes de cambiar la visibilidad; con `--release` exige la etiqueta `v1.2.0` en `HEAD`. La etiqueta y el cambio de visibilidad son del titular.
  - Lo que queda sin medir está en el §5; las mejoras que no son defectos, en la lista de candidatos a un plan 03.

---

## 11. Después del sello (2026-12-23)

- **Gate en Windows 11 con Python 3.12 y 3.14**, ejecutado por el titular sobre `e6c9867`, el commit del sello (commit `eefa770`):

  | | Python 3.12.10 | Python 3.14.11 |
  | :-- | :-- | :-- |
  | mypy | Sin errores en 52 ficheros | Sin errores en 52 ficheros |
  | ruff | `All checks passed!` | `All checks passed!` |
  | pytest | 284 passed, 17 skipped, 0 failed | 284 passed, 17 skipped, 0 failed |
  | 8 ejemplos | `exit=0` en los 8 | `exit=0` en los 8 |

  Salidas: [`gate-win11-py312.out`](02-sondas/gate-win11-py312.out) y [`gate-win11-py314.out`](02-sondas/gate-win11-py314.out). Con ellas, el código sellado queda medido en Windows, incluidos los cambios de la revisión, y salen del §5 las dos afirmaciones que quedaban sobre Windows. README y `claude.md` nombran las tres versiones.
- **Etiqueta `v1.2.0`**, aprobada por el titular: se crea sobre el commit que añade este apartado, que es el del sello más las salidas de Windows y la frase de plataformas, sin cambios de código.
