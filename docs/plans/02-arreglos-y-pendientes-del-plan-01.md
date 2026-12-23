# 02 — Arreglos y pendientes tras el plan 01

- **Fecha:** 2026-12-23
- **Origen:** decisión del titular: todo lo que el [plan 01](01-plan-integracion-harness-loops-graphs.md) dejó abierto pasa a este plan, para que aquel pueda sellarse.
- **Estado del documento:** esqueleto. Cada punto trae su evidencia, verificada contra el código en la fecha; el challenge, la implementación, los tests y la documentación de cada uno se escriben con `/challenge-ampliar`.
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

---

## 2. Puntos

### 2.1 Sesgo optimista

#### P1. Ningún test ejecuta los comandos del README tal como están escritos
- **Evidencia:** el sello del plan 01 encontró que el README daba `python benchmarks/eval_workflows.py`, que sin `PYTHONPATH` termina con `ModuleNotFoundError: No module named 'examples'` (hallazgo H17 de su §16). El README da ahora `python -m benchmarks.eval_workflows` ([README.md:279](../../README.md#L279)), medido con `exit=0` sin `PYTHONPATH`. La causa sigue ahí: el script importa `examples.ex07_research_graph_pipeline.main` ([eval_workflows.py:13](../../benchmarks/eval_workflows.py#L13)) y `examples/` no forma parte del paquete instalado, así que lanzado por ruta sigue fallando. El gate del proyecto se ejecuta siempre con `PYTHONPATH=src:.`, y por eso ni la implementación ni la primera revisión del plan 01 lo vieron. Los otros 8 comandos Python del bloque de verificación corren por ruta sin `PYTHONPATH` (medido; los 7 ejemplos, también en `gate-win11.out`).
- **Daño:** camino abierto: un comando del README puede romperse sin que falle ningún test. Hoy, además, `eval_workflows.py` es el único ejecutable del repositorio que no se puede lanzar por ruta.
- **Sesgo:** optimista: el plan 01 dio por cumplido el criterio del P19 sin ejecutarlo como estaba escrito.
- **Falsación:** que un test lance cada comando Python del bloque de verificación del README, tal como está escrito y sin `PYTHONPATH`, y falle si alguno no termina con `exit=0`.
- **Remedio (test, y código o documentación):** ese test; y decidir en el challenge si `eval_workflows.py` debe poder lanzarse por ruta como los demás o si el módulo es su única forma de ejecución.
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
- **Estado:** PENDIENTE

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
- **Estado:** PENDIENTE

---

## 3. Decisiones y mediciones que solo puede dar el titular

| Punto | Qué hace falta |
| :-- | :-- |
| P3 | Decidir si `ZeroGCBuffer` gana un parámetro `lock_dir` |
| P4 | Una medición en Windows 11 con el cerrojo retenido más de 10 segundos |
| P10 | Una llamada real a la API con `xhigh` y con `max`, o la decisión de retirarlos |
| P12 | El protocolo del gate en Windows con Python 3.12 y 3.14 |
| P13 | Qué se entiende por «símbolos» en los diagramas: los identificadores del código, las letras hebreas, o los dos |
| P14 | Qué hacer con las dos direcciones de correo del historial y con la ruta de usuario de `gate-win11.out`; la descripción y los *topics* del repositorio; si se añaden `SECURITY.md` y `CONTRIBUTING.md`; y el cambio de visibilidad |

El resto de los puntos se puede ampliar e implementar sin esperar.

---

## 4. Orden propuesto

Por dirección y magnitud del sesgo, y sin conflictos de fichero:

**P1 → P2 → P5 → P6 → P7 → P8 → P9 → P11 → P3 → P4 → P10 → P12 → P13 → P14.**

- P1 y P2 van primero: sesgan hacia el optimismo y uno hace daño hoy.
- P2, P7 y P8 tocan `graph.py`; van seguidos.
- P9 va después de P8, porque el ejemplo nuevo usa la traza.
- P3, P4, P10 y P12 esperan una decisión o una medición del titular.
- P13 va después de todos los puntos de código: el diagrama de ingeniería dibuja la arquitectura tal como quede.
- P14 es el último: es el control de cierre y se ejecuta sobre el estado final.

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
