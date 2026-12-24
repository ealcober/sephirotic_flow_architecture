# 04 — Hallazgos tras la v1.3.0

- **Fecha:** 2026-12-24
- **Origen:** recorrido de la documentación visible con `/champliar-docs` sobre `2c29859` (etiqueta `v1.3.0`): whitepaper, `README.md`, `claude.md`, `CITATION.cff` y los diagramas. Lo que apareció y no es una edición de documentación pasa a este plan, junto con lo que el [plan 03](03-evolucion-tras-v1.2.0.md) dejó en su registro de afirmaciones sin verificar.
- **Estado del documento:** ampliado con `/challenge-ampliar` e implementado con `/challenge-implementar` (2026-12-24). Auditado y sellado con `/challenge-revision` (2026-12-24): los ocho puntos están en `AUDITADO`; no queda ningún bloqueo (§5). El informe de implementación es el §7, la medición de Windows el §8 y la revisión el §9.
- **Evidencia medida:** las sondas de [`04-sondas/`](04-sondas/) son de solo lectura y miden `1301f78`: [`sonda_local.py`](04-sondas/sonda_local.py) prueba un prototipo de P1 sobre subclases y ejecuta los bloques del README, y [`sonda_firebird.py`](04-sondas/sonda_firebird.py) usa Firebird 3 embebido. Cada una lleva su predicción en la cabecera.
- **Reglas:** las del proyecto (`claude.md`, sección 1) y el invariante rector: Kéter, Jojmá y Biná actúan como una sola unidad y el flujo conserva la dirección del Tzimtzum.

---

## 1. Puntos

### 1.1 Caminos abiertos

#### P1. Dos instancias de `IdempotentActionLog` sobre el mismo fichero ejecutan dos veces la misma acción
- **Evidencia:** medido el 2026-12-24: dos instancias abiertas a la vez sobre el mismo log ejecutan la acción `x`, las dos devuelven `True` y el efecto corre 2 veces. Cada instancia decide con el estado que leyó al abrir ([sinks.py:430](../../src/sfa/assiah/sinks.py#L430)). La restricción está declarada en el código ([sinks.py:360](../../src/sfa/assiah/sinks.py#L360)) y en `claude.md` («One process per log»). `compact()` relee el fichero antes de reescribir ([sinks.py:449](../../src/sfa/assiah/sinks.py#L449)); `execute` no.
- **Daño:** camino abierto: la garantía «como mucho una vez» vale para una instancia viva por fichero. Quien abra dos, en el mismo proceso o en dos, la pierde sin ningún aviso.
- **Sesgo:** optimista: `execute` devuelve `True` y el efecto ya había corrido.
- **Falsación:** que dos instancias sobre el mismo fichero, también en dos procesos, ejecuten una misma acción una sola vez.
- **Remedio (código):** que la decisión se tome sobre el fichero y no sobre la memoria, con la comprobación y el registro `PREPARED` bajo el cerrojo exclusivo del WAL. El coste de releer en cada `execute` y la forma de acotarlo (`head()` como señal de cambio) los decide el challenge.
- **Ampliación:**
  1. **Challenge.** Medido con un prototipo del remedio, escrito sobre subclases dentro de la sonda y sin tocar `src/` ([`sonda_local.out`](04-sondas/sonda_local.out), sección P1; 0 resultados fuera de la predicción):

     | Medición | Hoy | Prototipo |
     | :-- | :-- | :-- |
     | a) Dos instancias en un proceso, una acción | `execute` → `(True, True)`, 2 efectos | `(True, False)`, 1 efecto |
     | b) Dos procesos, las mismas 300 acciones a la vez | 600 efectos, 300 acciones repetidas | 300 efectos, 0 repetidas |
     | c) Una instancia, 2 000 acciones, sin `fsync` | 181,2 µs por `execute` | 180,2 µs |
     | d) Dos instancias que se alternan acción a acción | — | 2 295 µs con 200 acciones, 4 251 µs con 400 |

     El mecanismo es el control de concurrencia optimista que el motor ya usa con su versión, aplicado a la cabeza del WAL: cada escritura del registro se condiciona a la cabeza que la instancia conoce (LSN y hash de cola), comparada bajo el cerrojo exclusivo del fichero. Si otra instancia o proceso escribió entre medias, la escritura no se hace, la instancia relee el log entero y vuelve a decidir. Sin escrituras ajenas cuesta lo mismo que hoy (c). Con escrituras ajenas, cada una obliga a releer el log, y el coste crece con su tamaño (d): es el techo de esta solución, y se anota en el código. Una lectura incremental desde la posición de la cabeza lo quitaría a cambio de más código; se hará cuando un caso real alterne procesos sobre un log grande.

     `head()` como señal de cambio no basta: leer la cabeza y escribir después son dos pasos con el cerrojo soltado en medio, y otro proceso puede escribir en ese hueco. La comparación y la escritura tienen que ir en la misma sección crítica, por eso la hace el propio WAL.
  2. **Verificación.** La cabeza incluye el hash de cola, no solo el LSN: una compactación hecha por otro proceso puede dejar el mismo número de tramas, y el hash la distingue. La relectura se hace con una lectura que devuelve los registros y la cabeza en la misma sección crítica; leer primero y pedir la cabeza después dejaría pasar una escritura ajena sin aplicar. Tras `compact()` la instancia relee por la misma razón. El registro `COMMITTED` también se condiciona: si se escribiera sin condición, la instancia no sabría con qué cabeza queda. `resolve()` decide sobre el estado releído si hubo escrituras ajenas, así que cierra también una acción que dejó en duda otra instancia. El cerrojo de hilos de la instancia se conserva. `WriteAheadLogSink.materialize_batch` no cambia. Sin bloqueos.
  3. **Implementación** (en `src/sfa/assiah/sinks.py`).
     - Una excepción nueva `WalHeadMismatch(RuntimeError)`, junto a `WalIntegrityError` ([sinks.py:31](../../src/sfa/assiah/sinks.py#L31)), exportada en `sfa/__init__.py`.
     - `WriteAheadLogSink`:
       - El cuerpo de `materialize_batch` ([sinks.py:231](../../src/sfa/assiah/sinks.py#L231)) pasa a un método privado `_append_locked(records, do_sync, expected_head)` que devuelve la cabeza nueva. `materialize_batch` lo llama sin cabeza esperada y sigue devolviendo el LSN.
       - `append_if_head(records, expected_head, force_sync=None) -> tuple[int, str]`: bajo el cerrojo exclusivo, relee la cola si el fichero cambió (como hoy), y si la cabeza no es `expected_head` lanza `WalHeadMismatch` sin escribir; si lo es, añade una trama y devuelve la cabeza nueva.
       - `recover_with_head() -> tuple[list[str], tuple[int, str]]`: los registros y la cabeza, leídos en la misma sección crítica.
       - `compact(snapshot_records, chunk_size=256, expected_head=None)` ([sinks.py:286](../../src/sfa/assiah/sinks.py#L286)): con `expected_head`, compara antes de reescribir y lanza `WalHeadMismatch` si no coincide.
     - `IdempotentActionLog` ([sinks.py:352](../../src/sfa/assiah/sinks.py#L352)):
       - `__init__` y un método `_reload()` usan `recover_with_head()` y guardan la cabeza en `self._head`.
       - `_write(action_id, phase, approval, guard) -> bool`: mientras `guard()` sea cierto, intenta `append_if_head` con `self._head`; ante `WalHeadMismatch` llama a `_reload()` y vuelve a evaluar `guard()`. Cuando `guard()` no se cumple, compara `head()` con `self._head`: si coinciden, la memoria está al día y devuelve `False`; si no, relee y vuelve a evaluar. Así una instancia desfasada no decide con su memoria antigua (lo fija `test_p1_stale_instance_resolves_and_compacts_foreign_actions`).
       - `_execute` ([sinks.py:430](../../src/sfa/assiah/sinks.py#L430)): `PREPARED` con la guarda «la acción está `absent`» y `COMMITTED` con una guarda siempre cierta. `resolve` ([sinks.py:442](../../src/sfa/assiah/sinks.py#L442)): guarda «la acción está `prepared`»; si no se cumple, el `ValueError` de hoy. `compact` ([sinks.py:449](../../src/sfa/assiah/sinks.py#L449)): relee, compacta con `expected_head` y repite ante `WalHeadMismatch`; al terminar, relee. `_record` desaparece, sustituido por `_write`.
       - El comentario de [sinks.py:360-361](../../src/sfa/assiah/sinks.py#L360-L361) («ponytail: un proceso por registro…») se sustituye por: «Varias instancias y procesos pueden compartir un log: cada escritura se condiciona a la cabeza del WAL (LSN y hash de cola) bajo su cerrojo exclusivo. ponytail: ante una escritura ajena se relee el log entero, O(n); con procesos que se alternan sobre un log grande, leer desde la posición de la cabeza.» El commit lo declara.
  4. **Tests.** Nuevos, en `tests/test_plan_04.py`:
     - `test_p1_two_instances_execute_an_action_once`: dos instancias sobre el mismo fichero; la segunda `execute` devuelve `False` y el efecto corre una vez.
     - `test_p1_two_processes_execute_each_action_once`: dos procesos hijos (`subprocess`, con `PYTHONPATH` a `src`) abren el log, esperan a un fichero de arranque y ejecutan las mismas 100 acciones; cada efecto escribe una línea en un fichero común. Hay 100 líneas distintas y, al reabrir, las 100 acciones constan como `committed`.
     - `test_p1_stale_instance_resolves_and_compacts_foreign_actions`: la instancia A abre; la B ejecuta `x` y deja `y` en duda; A cierra `y` con `resolve` y su `compact()` conserva `x` e `y`.
     - `test_p1_append_if_head_rejects_a_foreign_head`: con una cabeza antigua, `append_if_head` lanza `WalHeadMismatch` y el fichero no cambia; con la cabeza vigente, añade y devuelve la nueva, igual a `head()`.
     - Ningún test existente cambia: `test_p10_concurrent_calls_with_one_action_id_run_the_effect_once` ([test_plan_01.py:1165](../../tests/test_plan_01.py#L1165)) sigue fijando la exclusión entre hilos.
     - Arnés de reversiones: mutaciones que quitan la comparación de cabeza en `append_if_head` y que hacen que `_write` no relea ante `WalHeadMismatch`.
     - **Aceptación:** `pytest tests/test_plan_04.py -k p1_` pasa en Linux y, tras implementar, en Windows (P5); la suite completa no cambia de resultado.
  5. **Documentación.**
     - `claude.md` ([claude.md:17](../../claude.md#L17)): «One process per log; calls from several threads are serialized.» pasa a «Several instances and processes may share one log: every write is conditioned on the WAL head (LSN and chain hash) under its exclusive lock, and a foreign write makes the instance re-read the whole log before deciding, at a cost that grows with the log. Calls from several threads of one instance are serialized.»
     - README ([README.md:21](../../README.md#L21)), tras «an action left `prepared` is reported instead of repeated.»: «Several instances and processes may share one log: every write is conditioned on the WAL head under its exclusive lock.» Y a continuación: «`WriteAheadLogSink.append_if_head()` appends only when the log head is the expected one and raises `WalHeadMismatch` otherwise; `recover_with_head()` returns the records and the head read together.»
     - Whitepaper: en el párrafo de los efectos idempotentes, «One process per log.» pasa a «Several instances and processes may share one log: every write is conditioned on the WAL head under its exclusive lock.» Se edita con el mismo procedimiento del recorrido del 2026-12-24 (sustitución exacta en `word/document.xml`, reempaquetado y validación).
     - Plan 03: la línea del sello «Un proceso por registro.» se sustituye por «Varias instancias y procesos pueden compartir un log (plan 04, P1).», porque el sello lista restricciones vigentes.
  - **Cierre.** Verificado contra `sinks.py:231`, `:286` y `:352-461`, y con el prototipo en la sonda. Se cayó la propuesta del esqueleto de usar `head()` como señal: no es atómica con la escritura. No queda nada abierto.
- **Estado:** AUDITADO

#### P2. El README remite a un canal de vulnerabilidades que no está activado
- **Evidencia:** el README dice «Report vulnerabilities through GitHub's private vulnerability reporting» ([README.md:189](../../README.md#L189)). Medido el 2026-12-24 con `gh api repos/<repositorio>/private-vulnerability-reporting`: HTTP 404, con el repositorio en privado. El mismo día, `security_and_analysis` es `null`: ni la detección de secretos ni la protección de *push* están activas.
- **Daño:** camino abierto que pasa a ser daño al publicar: quien encuentre un fallo no tendría un canal privado y lo que le queda es una incidencia pública.
- **Sesgo:** optimista: el README promete un canal.
- **Falsación:** que ese punto de la API devuelva `{"enabled": true}` con el repositorio público.
- **Remedio (acción del titular):** al cambiar la visibilidad, activar en la configuración de seguridad el aviso privado de vulnerabilidades, la detección de secretos y la protección de *push*. El punto se cierra con la salida de la API.
- **Ampliación:**
  1. **Challenge.** Activar las tres opciones es del titular y va con el cambio de visibilidad: el aviso privado de vulnerabilidades solo existe en repositorios públicos. Lo que el repositorio sí puede hacer es comprobarlo: el control de publicación, en su modo `--release`, verificará con la API de GitHub que las tres están activas cuando el repositorio es público. Así ninguna versión sale con el README prometiendo un canal que no existe. Mientras el repositorio sea privado, la comprobación pasa y lo dice en su detalle, para no confundir «privado» con «activo».
  2. **Verificación.** El modo `--release` ya necesita red. `gh` está disponible y autenticado (las mediciones del 2026-12-24 lo usan). El dueño y el nombre del repositorio salen de `git remote get-url origin`. Si `gh` falla, la comprobación falla con su mensaje: una respuesta que no se pudo leer no se toma por «activo». El seguimiento de la acción del titular queda en su memoria de recordatorios y en el §2. Sin bloqueos.
  3. **Implementación** (en `docs/plans/02-sondas/control_publicacion.py`, dentro de `if MODE == "--release":`): `import json`; el repositorio, `<dueño>/<nombre>`, sale de la URL de `git remote get-url origin` (lo que sigue a `github.com`, sin `.git`); `gh api repos/<repo>` para `private` y `security_and_analysis`; si `private` es verdadero, la comprobación «seguridad del repositorio publico» da OK con el detalle `privado: se exige al hacerlo publico`; si es falso, `gh api repos/<repo>/private-vulnerability-reporting` y OK solo si `enabled` es verdadero y `secret_scanning.status` y `secret_scanning_push_protection.status` son `enabled`. El detalle nombra lo que falte.
  4. **Tests.** El control es su propia guarda. **Aceptación:** hoy, con el repositorio privado, `--release` muestra la línea en OK con el detalle `privado: …`. Tras el cambio de visibilidad y antes de activar las opciones, la línea falla; con las tres activas, pasa.
  5. **Documentación.** Ninguna en el README, que ya dice el canal. Acción del titular, en GitHub, *Settings* → *Security*: activar *Private vulnerability reporting*, *Secret scanning* y *Push protection*.
  - **Cierre.** Verificado con `gh api` (privado; 404 en el aviso privado; `security_and_analysis` nulo). El punto pasa de ser solo una acción del titular a tener una guarda en el repositorio. Queda la acción del titular, que no bloquea la implementación.
- **Estado:** AUDITADO

#### P3. Ningún test ejecuta los bloques de Python del README
- **Evidencia:** `tests/test_readme_commands.py` extrae y ejecuta solo las líneas `python …` del bloque `bash` de verificación ([test_readme_commands.py:29](../../tests/test_readme_commands.py#L29)). El README tiene además 2 bloques `python`. Medido el 2026-12-24: el del grafo se ejecuta y sus `assert` pasan; el del enjambre se ejecuta entero salvo `execute_goal`, que llama a la red.
- **Daño:** camino abierto: un cambio de firma puede dejar en falso el primer código que copia quien llega al repositorio, sin que falle nada.
- **Sesgo:** neutro hoy: los dos bloques funcionan.
- **Falsación:** que un test falle cuando un bloque `python` del README deja de ejecutarse.
- **Remedio (test):** ejecutar los bloques tal como están escritos, con un transporte falso solo en la llamada de red.
- **Ampliación:**
  1. **Challenge.** Medido ([`sonda_local.out`](04-sondas/sonda_local.out), sección P3): el bloque del grafo se ejecuta y sus `assert` pasan. El del enjambre se ejecuta entero si el transporte HTTP por defecto (`_default_http_post`, [adapters.py:22](../../src/sfa_ai/adapters.py#L22)) se sustituye por uno que devuelve un plan válido: `execute_goal` devuelve `True` con 1 llamada HTTP y el sandbox imprime `6`. El adaptador toma ese transporte al construirse, así que basta sustituir el atributo del módulo antes de ejecutar el bloque. El transporte es una frontera externa: el falso está permitido. La clave llega por `OPENAI_API_KEY` con un valor de prueba.
  2. **Verificación.** El bloque del enjambre construye `SubprocessPythonSandbox`, que exige POSIX: fuera de POSIX ese caso se salta, como hace `conftest.py` con los tests que construyen el sandbox. El test exige que haya exactamente 2 bloques: un bloque nuevo obliga a decidir qué comprueba. Sin bloqueos.
  3. **Implementación** (en `tests/test_readme_commands.py`).
     - `_python_blocks()` extrae los bloques `python` del README con la misma expresión que `_verification_commands()` ([test_readme_commands.py:29](../../tests/test_readme_commands.py#L29)).
     - `test_readme_python_blocks_are_found`: hay exactamente 2.
     - `test_readme_python_block_runs_as_written`, parametrizado por índice: salta si no es POSIX y el bloque necesita POSIX según la regla `needs_posix` de `conftest.py`, obtenida del gestor de plugins como en `test_p27_needs_posix_detects_sandbox_and_resource_tests` (nombrar el constructor en el fuente del test haría que `conftest` saltase también el otro bloque); sustituye con `monkeypatch` `sfa_ai.adapters._default_http_post` por un transporte que devuelve, en formato Responses, el plan `SELECT id FROM orders` y cuenta las llamadas; fija `OPENAI_API_KEY=sk-test`; ejecuta el bloque con `exec(compile(bloque, f"README.md:python-{i}", "exec"), {})`. Para el bloque 2 comprueba además `approved is True`, 1 llamada y `result.stdout == "6"`.
  4. **Tests.** Los dos de arriba. Arnés de reversiones: mutaciones sobre el README que cambian `result.rewinds == 1` por `== 2` en el bloque 1 y `reasoning_effort="medium"` por `effort="medium"` en el bloque 2. **Aceptación:** `pytest tests/test_readme_commands.py -k python_block` da 3 passed en Linux (2 passed y 1 skipped en Windows).
  5. **Documentación.**
     - README ([README.md:275](../../README.md#L275)): «`tests/test_readme_commands.py` executes these commands as written.» pasa a «`tests/test_readme_commands.py` executes these commands and the Python examples above as written; the agentic example reaches the model through a fake transport.»
     - `claude.md` ([claude.md:30](../../claude.md#L30)): «The README verification commands are executed as written by `tests/test_readme_commands.py`» pasa a «The README verification commands and Python examples are executed as written by `tests/test_readme_commands.py`».
  - **Cierre.** Verificado contra `adapters.py:22`, `:77` y `test_readme_commands.py:29`, y ejecutando los dos bloques. No queda nada abierto.
- **Estado:** AUDITADO

#### P4. El whitepaper no tiene fuente editable ni lo vigila el control de publicación
- **Evidencia:** `docs/paper/SFA_English_Whitepaper_v1.3.0.docx` es el único binario del repositorio y se actualiza sustituyendo texto dentro de su XML. El control comprueba la versión en `CITATION.cff`, en el README y en `claude.md` ([control_publicacion.py:83-85](02-sondas/control_publicacion.py#L83-L85)) y del whitepaper solo que sea el único binario ([control_publicacion.py:74](02-sondas/control_publicacion.py#L74)). Medido en este recorrido sobre la edición 1.2.0: no nombraba `lock_dir`, que el código tiene desde el plan 02, ni lo que añadió el plan 03.
- **Daño:** hubo daño, documental: la etiqueta `v1.2.0` salió con un whitepaper que describía menos de lo que el código hacía.
- **Sesgo:** conservador: omitía, no afirmaba nada falso.
- **Falsación:** que el control falle cuando el nombre o el título del whitepaper no llevan la versión de `pyproject.toml`.
- **Remedio (control, y una decisión):** una comprobación de versión en el control. Tener una fuente en texto de la que generar el `.docx` es una **decisión del titular**: quita la edición a mano y añade una herramienta de documentación.
- **Ampliación:**
  1. **Challenge.** Una comprobación de versión garantiza que el whitepaper se toca en cada versión, no que diga lo mismo que el código: esa paridad la sigue dando la revisión de la documentación (`/champliar-docs`). Aun así cubre el fallo que dejó salir la `v1.2.0`, porque obliga a abrir el documento al subir la versión. La fuente en texto sale de este punto y pasa al §2 como propuesta: es una decisión del titular y no hace falta para la comprobación.
  2. **Verificación.** El título del whitepaper es el primer párrafo de `word/document.xml` y lleva `Sephirotic Flow Architecture (SFA) v1.3.0` (comprobado leyendo el XML). `zipfile` es de la biblioteca estándar. La comprobación corre en todos los modos del control, como las otras de versión. Sin bloqueos.
  3. **Implementación** (en `docs/plans/02-sondas/control_publicacion.py`, tras «version en claude.md», [control_publicacion.py:85](02-sondas/control_publicacion.py#L85)): `import zipfile`; `papers = sorted((ROOT / "docs" / "paper").glob("*.docx"))`; la comprobación «version en el whitepaper» da OK si hay exactamente uno, se llama `SFA_English_Whitepaper_v{v}.docx` y su `word/document.xml` contiene `(SFA) v{v}`. El detalle nombra el fichero encontrado.
  4. **Tests.** El control es su propia guarda. **Aceptación:** `python docs/plans/02-sondas/control_publicacion.py --pre-commit` termina con `comprobaciones fallidas: 0` y lista «version en el whitepaper: SFA_English_Whitepaper_v1.3.0.docx» en OK. Canario, tras el commit: con `version = "1.3.1"` en `pyproject.toml`, la comprobación falla.
  5. **Documentación.** Ninguna: el README no describe el control.
  - **Cierre.** Verificado contra `control_publicacion.py:74` y `:83-85` y leyendo el título del whitepaper. La decisión sobre la fuente en texto pasa al §2. No queda nada abierto.
- **Estado:** AUDITADO

### 1.2 Afirmaciones sin verificar que necesitan una medición

#### P5. La `v1.3.0` no está medida en Windows
- **Evidencia:** el gate de Windows del plan 03 se ejecutó sobre `a8d4da2`, anterior a las correcciones de su revisión (P11 y los remedios de P6 y P7), y con el repositorio en el sistema de ficheros de WSL accedido desde Windows ([plan 03, §9](03-evolucion-tras-v1.2.0.md)). El README declara verificados en Windows 11 el WAL y `ZeroGCBuffer`, que no cambian desde su medición en un clon NTFS.
- **Daño:** ninguno conocido: las correcciones posteriores no usan nada propio de una plataforma.
- **Sesgo:** por determinar.
- **Falsación:** el gate completo sobre la etiqueta `v1.3.0`, desde un clon en NTFS, con Python 3.12 y 3.14.
- **Remedio (medición del titular):** repetir el protocolo del plan 03 sobre la etiqueta.
- **Ampliación:**
  1. **Challenge.** Medir la etiqueta `v1.3.0` ahora dejaría sin medir lo que más necesita Windows en este plan: P1 cambia cómo se escribe el log idempotente y su test con dos procesos usa el cerrojo `msvcrt`. Se medirá el commit de implementación de este plan, que contiene la `v1.3.0` más P1, y desde un clon en NTFS, que es la condición de las mediciones del plan 02.
  2. **Verificación.** El protocolo es el del plan 03 (entorno nuevo por versión, mypy, ruff, pytest, ejemplos, avisos de `setuptools`, ficheros que quedan), con dos salidas, una por versión de Python, y el usuario de Windows sustituido por `<user>`. El control de publicación ve ahora también las rutas con barra invertida. Sin bloqueos.
  3. **Implementación.** Del titular, tras el commit de implementación: el prompt de la corrida, que el agente entregará al cerrar `/challenge-implementar`, con el commit, la indicación de clonar en NTFS y las salidas `docs/plans/04-sondas/gate-win11-py312.out` y `docs/plans/04-sondas/gate-win11-py314.out`.
  4. **Tests.** Los de la suite, en Windows. **Aceptación:** las dos salidas con mypy y ruff limpios, 0 tests fallidos, los tests de `test_p1_*` en `passed`, los 8 ejemplos con `exit=0` y `rootdir` en una ruta `C:\…`. `challenge-revision` no sella sin ellas.
  5. **Documentación.** Si pasa, la frase de plataformas del README ([README.md:248](../../README.md#L248)) y `claude.md` ([claude.md:31](../../claude.md#L31)) no cambian; si algo falla, el fallo es un punto nuevo.
  - **Cierre.** Verificado contra el §9 del plan 03 y la frase de plataformas del README. Se cambió el objeto de la medición: el commit de implementación en lugar de la etiqueta. Queda la corrida del titular, después de implementar.
- **Estado:** AUDITADO

#### P6. Los valores `none` y `minimal` de `reasoning_effort` no están medidos
- **Evidencia:** la API los enumera como admitidos en su mensaje de error ([`sonda_reasoning_effort.out`](03-sondas/sonda_reasoning_effort.out)); el tipo admite `low`, `medium`, `high`, `xhigh` y `max`. La sonda prueba cuatro valores ([sonda_reasoning_effort.py:27](02-sondas/sonda_reasoning_effort.py#L27)).
- **Daño:** ninguno: el tipo admite solo lo medido.
- **Sesgo:** conservador.
- **Falsación:** la sonda con los dos valores añadidos y la clave del titular.
- **Remedio (medición del titular):** los valores que la API acepte con un plan entran en el tipo.
- **Ampliación:**
  1. **Challenge.** La medición es la sonda del plan 03 con dos valores más; hace llamadas reales y pequeñas con la clave del titular. El mensaje de error de la API los enumera, pero el plan 03 fijó que solo entra en el tipo lo que devuelve un plan en una llamada, y ese criterio se mantiene. El punto no tiene daño: si nadie va a usar esos valores, medir cuesta más de lo que aporta.
  2. **Verificación.** El fichero de la clave sigue en la máquina (permisos `600`; no se leyó). Ejecutar la sonda con él usa la clave del titular para una medición nueva: necesita su permiso para esta medición, no basta el de la anterior.

     **Decisión del titular (2026-12-24):** medir con su clave. Medido ([`sonda_reasoning_effort.out`](04-sondas/sonda_reasoning_effort.out)): `medium`, `xhigh` y `max` devuelven un plan; `none` y `minimal` se rechazan con HTTP 400 (`unsupported_value`: «'none' is not supported with the 'gpt-6.1-sol' model»), y el valor inventado también. Sin bloqueos.
  3. **Implementación.** Según la tabla, los dos valores rechazados no cambian el código; la sonda conserva `none` y `minimal` en su tupla y el §4 registra el resultado. Tabla de decisión, escrita antes de medir: un valor que devuelve un plan entra en los dos `Literal` de [adapters.py:50](../../src/sfa_ai/adapters.py#L50) y [adapters.py:290](../../src/sfa_ai/adapters.py#L290); uno rechazado no cambia el código y el §4 lo registra; si falla también el control `medium`, la sonda no midió nada y el punto sigue bloqueado.
  4. **Tests.** Por cada valor aceptado, un caso en `tests/test_plan_04.py::test_p6_accepted_efforts_reach_the_payload`, como el `test_p4_accepted_efforts_reach_the_payload` del plan 03. **Aceptación:** `pytest tests/test_plan_04.py -k p6_` pasa y mypy no da errores con esos valores escritos como literales.
  5. **Documentación.** Si entra algún valor, la frase «`reasoning_effort` accepts `low`, `medium`, `high`, `xhigh` and `max`» de `claude.md` ([claude.md:20](../../claude.md#L20)) y del whitepaper nombra también los nuevos.
  - **Cierre.** Verificado contra `adapters.py:50` y `:290` y con seis llamadas reales a la API. El tipo se queda como está. No queda nada abierto.
- **Estado:** AUDITADO

#### P7. El guard SQL no está verificado en motores que pliegan a mayúsculas
- **Evidencia:** la regla de `allowed_tables` (literal, y sin comillas solo en minúsculas) está medida en PostgreSQL 16, MySQL 8.0 y SQLite 3, y el README nombra ese conjunto ([README.md:184](../../README.md#L184)). En un motor que pliega a mayúsculas, `users` sin comillas designa la tabla `USERS`.
- **Daño:** ninguno dentro del conjunto declarado.
- **Sesgo:** por determinar fuera de él.
- **Falsación:** una sonda en un motor de ese tipo, o una frase en el README que declare la restricción.
- **Remedio (documentación o medición):** el challenge decide: declarar la restricción es barato y medir exige un motor que no está en los repositorios de paquetes de la máquina.
- **Ampliación:**
  1. **Challenge.** La afirmación del esqueleto se cae: Firebird 3, que pliega a mayúsculas, sí está en los repositorios (`firebird3.0-server` 3.0.11). Medido con Firebird embebido, sin instalar nada ([`sonda_firebird.out`](04-sondas/sonda_firebird.out); 0 celdas fuera de la predicción), con una tabla `"users"` entrecomillada en minúsculas y otra `USERS` creada sin comillas:
     - Firebird pliega: `FROM users` y `FROM USERS` leen `USERS`; `FROM "users"` lee la tabla en minúsculas.
     - Con `allowed_tables = {"users"}`, el guard acepta `FROM users`, que lee `USERS`: **1 consulta aceptada que lee una tabla no permitida**.
     - Con `allowed_tables = {"USERS"}`, el nombre tal como lo guarda el motor, el guard solo acepta `FROM "USERS"`: **0**. Rechaza `FROM users` y `FROM USERS`, que el motor resolvería a la tabla permitida: falsos positivos, del lado conservador.

     El hueco exige dos tablas que solo difieran en mayúsculas, una creada con comillas. Un parámetro que diga al guard cómo pliega el motor arreglaría también los falsos positivos, pero añade configuración para motores que el proyecto no declara; no se añade hasta que un integrador lo pida. Basta con decir cómo se escribe la lista en esos motores: tal como el motor guarda el nombre, y entrecomillada en las consultas.
  2. **Verificación.** La regla de hoy no cambia. Oracle y Db2 también pliegan a mayúsculas, pero no están medidos: el texto nombra solo Firebird como verificado (§4). Sin bloqueos.
  3. **Implementación.** Solo documentación (apartado 5). La sonda queda en `docs/plans/04-sondas/` con sus instrucciones.
  4. **Tests.** Ninguno en la suite: exige un motor externo, igual que las sondas de PostgreSQL y MySQL. **Aceptación:** la sonda, repetida con las instrucciones de su cabecera, termina con `celdas que no coinciden con la prediccion: 0`; `pytest tests/test_readme_commands.py` pasa y el control de publicación da 0 fallos.
  5. **Documentación.** Tras «The table-allowlist bypass vectors are verified against SQLite 3, PostgreSQL 16 and MySQL 8.0.», en README ([README.md:184](../../README.md#L184)), en `claude.md` ([claude.md:21](../../claude.md#L21), adaptando la puntuación a su lista) y en el whitepaper: «The case rule is also verified against Firebird 3, which folds unquoted names to uppercase: there list each table as the engine stores it (`USERS`) and quote it in queries, because an unquoted `users` reaches `USERS`.» El whitepaper se edita con el procedimiento descrito en P1.
  - **Cierre.** Verificado contra `guardrails.py` (regla de P3 y P11 del plan 03) y con Firebird 3.0.11. Se cayó la premisa del esqueleto: el motor sí está disponible y se midió. No queda nada abierto.
- **Estado:** AUDITADO

### 1.3 Defectos menores

#### P8. `.gitignore` conserva una regla para `data/`, que ningún ejemplo escribe
- **Evidencia:** `data/` sigue en `.gitignore` ([.gitignore:10](../../.gitignore#L10)). `ex04` y `ex06` ejecutan su demostración en un directorio temporal desde el plan 03, y el test del README falla si un comando deja un fichero en el repositorio.
- **Daño:** ninguno: es configuración sin efecto en un clon nuevo. En un árbol que aún tenga la carpeta, la regla la oculta.
- **Sesgo:** neutro.
- **Falsación:** que `git status --porcelain --ignored` no liste `data/` y `.gitignore` no la nombre.
- **Remedio (configuración):** retirar la línea cuando el titular borre su carpeta.
- **Ampliación:**
  1. **Challenge.** Retirar la regla no da nada en un clon nuevo, donde no hay carpeta `data/`, y quita una protección en los árboles que aún la tienen, como el del titular hoy: sin la regla, esa carpeta aparece en `git status` y un `git add` la metería en un commit. El remedio del esqueleto se cae. Lo que sí falta es el porqué: quien lea `.gitignore` no tiene cómo saber que ningún ejemplo escribe ahí, que es lo que abrió este punto. Se conserva la regla y se le pone un comentario.
  2. **Verificación.** `.gitignore` admite comentarios con `#` en su propia línea. La regla sigue activa (`git check-ignore data/x` la nombra). Sin bloqueos.
  3. **Implementación.** En [.gitignore:10](../../.gitignore#L10), encima de `data/`, la línea `# data/: ningun ejemplo la escribe; la regla evita que una copia local entre en un commit.`
  4. **Tests.** Ninguno: es configuración de git. **Aceptación:** `git check-ignore -v data/x` imprime `.gitignore:11:data/	data/x`, y `git status --porcelain` no lista `data/`.
  5. **Documentación.** Ninguna más que el comentario.
  - **Cierre.** Verificado contra `.gitignore:10` y la carpeta del titular, que existe. Se cayó el remedio del esqueleto. No queda nada abierto.
- **Estado:** AUDITADO

---

## 2. Decisiones y mediciones que solo puede dar el titular

| Punto | Qué hace falta | Recomendación |
| :-- | :-- | :-- |
| P2 | Activar el aviso privado de vulnerabilidades, la detección de secretos y la protección de *push* al cambiar la visibilidad | Hacerlo en el mismo momento: el README ya promete el canal, y el control de publicación lo exigirá en `--release` una vez público |
| P5 | Gate de Windows sobre el commit de implementación de este plan, desde un clon en NTFS | Hacerlo antes de la revisión: el sello espera a esas dos salidas |
| P8 | Borrar la carpeta `data/` de su árbol de trabajo | Borrarla cuando quiera: la regla de `.gitignore` se conserva y la mantiene fuera de los commits |
| Versión | Qué versión lleva el código tras este plan | `1.4.0`, en un commit propio tras el sello: P1 añade API pública (`WalHeadMismatch`, `append_if_head`, `recover_with_head` y el argumento `expected_head` de `compact`) |

**Decisiones ya tomadas.** 2026-12-24: el titular autoriza medir P6 con su clave.

**Propuesta que pide una decisión antes de ser punto.** Generar el whitepaper desde una fuente en texto (sale de P4). Recomendación: sí, la próxima vez que cambie su contenido; dos ediciones seguidas han exigido sustituciones sobre el XML, y una fuente en texto se revisa en un *diff*.

Las dos propuestas del plan 03 (un paquete opcional de adaptadores y alias de nomenclatura) siguen en su §2, con la recomendación de no convertirlas en puntos.

---

## 3. Orden propuesto

**P1 → P3 → P4 → P7 → P8 → P2 → P5 → P6**, fijado por el titular.

- P1 va primero: es el único de sesgo optimista dentro del código.
- P3 y P4 son guardas: evitan que la documentación visible vuelva a desfasarse.
- P2 se implementa como comprobación del control; la acción del titular va aparte y no la bloquea.
- P5 es una medición sobre el commit de implementación: se hace después de él.
- P1, P7 y, si entra, P6 tocan el whitepaper: sus sustituciones se aplican en una sola edición del `.docx`.

---

## 4. Registro de afirmaciones sin verificar

- El techo de P1 con procesos que se alternan sobre un log grande: medido hasta 400 acciones (4 251 µs por `execute`); su crecimiento por encima se extrapola.
- La regla de `allowed_tables` en Oracle y Db2, que también pliegan a mayúsculas (P7): medida solo en Firebird 3.
- El arreglo de la revisión en el test de bloques del README, en Windows: comprobado aplicando en Linux la regla de `conftest` (el test no se salta; el bloque del grafo no necesita POSIX), no ejecutado en Windows.
- `none` y `minimal` en otros modelos: medidos y rechazados solo con `gpt-6.1-sol`.
- Los puntos de la API con los que se activan las opciones de seguridad (P2): verificados solo los de lectura.
- Que el aviso privado de vulnerabilidades esté disponible para este repositorio al hacerlo público (P2): la API devuelve 404 en privado, que es también lo que devuelve cuando la función no está activada.
- Que el whitepaper editado se abra igual en Microsoft Word: validado contra el esquema y convertido a PDF con LibreOffice (6 páginas); no se abrió con Word.

Quedaron verificadas en este plan dos afirmaciones: el caso de dos procesos de P1 (medido en la sonda: 300 acciones repetidas hoy, 0 con el prototipo) y una que el plan 03 dejó sin leer: `benchmarks/eval_workflows.py` usa un log nuevo por escenario, en un directorio temporal ([eval_workflows.py:108-115](../../benchmarks/eval_workflows.py#L108-L115)).

---

## 5. Bloqueos abiertos

Ninguno. El de P6 se resolvió el 2026-12-24 con la medición autorizada por el titular.

---

## 6. Afirmaciones que se cayeron o se precisaron al ampliar

- **P1, esqueleto:** proponía `head()` como señal de cambio. Leer la cabeza y escribir son dos secciones críticas distintas, y otro proceso puede escribir entre ellas. *Lección:* comprobar y escribir tienen que ir bajo el mismo cerrojo, así que la comparación la hace el WAL.
- **P7, esqueleto:** «medir exige un motor que no está en los repositorios de paquetes». Firebird 3 sí está, y se midió embebido. *Lección:* buscar el motor antes de declarar que no se puede medir.
- **P8, esqueleto:** retirar la regla de `data/`. Retirarla expondría la carpeta que el titular aún tiene. *Lección:* una regla de `.gitignore` sin efecto en un clon nuevo puede tenerlo en un árbol viejo.
- **P5, esqueleto:** medir la etiqueta `v1.3.0`. Lo que Windows necesita medir en este plan es P1. *Lección:* la medición de plataforma va sobre el commit que cambia lo que depende de la plataforma.
- **Sonda de Firebird, primera versión:** marcaba como hueco una consulta que leía la tabla permitida, porque tomaba «lee el secreto» por «lee una tabla no permitida». Corregida antes de usar el dato. *Lección:* el criterio de hueco depende de qué tabla está permitida en cada escenario.

---

## 7. Informe de implementación (2026-12-24)

Implementado sobre `eb65a60`, en el orden del §3. Línea base: mypy sin errores en 53 ficheros, ruff limpio, `325 passed, 1 skipped`. Al cerrar: mypy sin errores en 54 ficheros, ruff limpio y **`332 passed, 1 skipped`** en Python 3.14 y en 3.12. Arnés de reversiones sobre una copia del índice: **125 mutaciones, 0 sin detectar** ([`reversiones.out`](04-sondas/reversiones.out)).

| Punto | Qué hace ahora | Test o guarda |
| :-- | :-- | :-- |
| P1 | `IdempotentActionLog` condiciona cada escritura a la cabeza del WAL (`append_if_head`, `WalHeadMismatch`); relee ante una cabeza ajena, y una guarda que no se cumple solo es definitiva si `head()` coincide con la cabeza conocida | `test_p1_*` (4), entre ellos dos procesos con 100 acciones: 100 efectos |
| P3 | Los dos bloques de Python del README se ejecutan en la suite; el del agente, con transporte falso | `test_readme_python_block*` (3) |
| P4 | El control comprueba nombre y título del whitepaper con la versión | «version en el whitepaper» |
| P7 | README, `claude.md` y whitepaper dicen cómo escribir la lista en un motor que pliega a mayúsculas | `sonda_firebird.out` |
| P8 | `.gitignore` explica por qué conserva `data/` | `git check-ignore -v data/x` → `.gitignore:11` |
| P2 | El control, en `--release`, exige las tres opciones de seguridad cuando el repositorio es público; hoy responde «privado» | «seguridad del repositorio publico» |
| P5 | Medición del titular sobre este commit, desde un clon en NTFS | `gate-win11-py312.out` y `gate-win11-py314.out` |
| P6 | Medido con la clave del titular: `none` y `minimal` se rechazan para `gpt-6.1-sol`; el tipo no cambia | `sonda_reasoning_effort.out` |

**Precisiones hechas al plan durante la implementación.**

- P1: la primera versión decidía `resolve` con la memoria desfasada y fallaba su test; la guarda pasa a comprobar `head()` antes de dar por definitivo un «no» (O(1)). El punto lo describe así.
- P1: la mutación `P10-lock` (quitar el cerrojo de hilos) deja de detectarse porque la comparación de cabeza ya da la exclusión entre hilos; se retira del arnés con su motivo. Otras cuatro mutaciones de los planes 01 y 03 se ponen al día con el texto nuevo.
- P4: el detalle de la comprobación nombra el fichero, no la versión.

**Comentarios reescritos porque el cambio los dejaba en falso.** `sinks.py`: «ponytail: un proceso por registro…» pasa a describir varias instancias y el techo de la relectura. Plan 03, sello: «Un proceso por registro.» pasa a remitir a este plan.

**Queda abierto.** Nada: la corrida de Windows está en el §8 y la revisión en el §9.

---

## 8. Medición en Windows 11 tras la implementación (2026-12-24)

Ejecutada por el titular sobre `432a991`, desde un clon en NTFS (`rootdir: C:\Users\<user>\code\sfa-gate-04`), con un entorno nuevo por versión (commit `cd7ad43`):

| | Python 3.12.10 | Python 3.14.11 |
| :-- | :-- | :-- |
| mypy | Sin errores en 54 ficheros | Sin errores en 54 ficheros |
| ruff | `All checks passed!` | `All checks passed!` |
| pytest | 314 passed, 19 skipped, 0 failed | 314 passed, 19 skipped, 0 failed |
| `test_p1_*` | 4 PASSED, también el de dos procesos con el cerrojo `msvcrt` | Igual |
| 8 ejemplos | `exit=0` en los 8 | `exit=0` en los 8 |

Salidas: [`gate-win11-py312.out`](04-sondas/gate-win11-py312.out) y [`gate-win11-py314.out`](04-sondas/gate-win11-py314.out). 314 + 19 = 333, la misma suma que en Linux. Dos de los 19 saltados son los dos casos del test de bloques del README: el del grafo no debía saltarse, y la revisión lo corrige (§9). Desde NTFS, mypy no emite el aviso de su caché que salía desde la ruta de WSL.

---

## 9. Revisión zero-trust (challenge-revision, 2026-12-24)

Auditado `432a991` contra el código, sin fiarse del §7. Después de él solo está `cd7ad43`, que añade las dos salidas de Windows.

### 9.1 Hallazgos y remediación

| Severidad | Punto | Hallazgo | Remedio |
| :-- | :-- | :-- | :-- |
| `BLOQUEANTE` | P3 | Fuera de POSIX se saltaban los dos bloques del README, no solo el del sandbox: el fuente del test nombraba `SubprocessPythonSandbox(` y la regla de `conftest.py` salta el test entero (§8). El criterio de aceptación decía «2 passed y 1 skipped en Windows» | El test pregunta a la regla `needs_posix` de `conftest` por cada bloque, sin nombrar el constructor. Comprobado: `function_needs_posix` del test es `False`, y `needs_posix` da `[False, True]` para los dos bloques |

Ningún otro hallazgo. Comprobaciones sin discrepancia:

- **P1.** `_record` no tiene ninguna referencia; `materialize_batch` sigue devolviendo el LSN; `WalHeadMismatch` se exporta en `sfa/__init__.py`. Una acción ya ejecutada responde `False` con una comparación de cabeza, O(1), sin releer. Reversión real del cambio de producción: los tests de P1 fallan y el árbol vuelve a ser idéntico; el comportamiento lo fijan las mutaciones `04-P1-cas`, `04-P1-reload` y `04-P1-stale`.
- **P2 y P4.** El control da «version en el whitepaper» en OK y, en `--release`, «seguridad del repositorio publico: privado: se exige al hacerlo publico».
- **P6, P7 y P8.** Documentación y sondas coinciden con el código; `git check-ignore -v data/x` → `.gitignore:11`.
- **Gate.** mypy sin errores en 54 ficheros, ruff limpio y `332 passed, 1 skipped` en Python 3.14 y 3.12. Arnés: 125 mutaciones, 0 sin detectar.

### 9.2 Afirmaciones que se cayeron en la revisión

- **P3, ampliación e implementación:** «fuera de POSIX ese caso se salta». Se saltaban los dos, porque la regla de `conftest` mira el fuente del test, no el del bloque. *Lección:* una guarda que lee el código fuente reacciona a lo que el test nombra, incluido el nombre que el propio test usa para decidir.

---

## SELLO DE AUDITORÍA (challenge-revision)

- **Estado**: SELLADO Y AUDITADO
- **Alcance verificado**: `P1` a `P8` (100 % conformes)
- **Archivos auditados**: `src/sfa/assiah/sinks.py`, `src/sfa/__init__.py`, `tests/test_plan_04.py`, `tests/test_readme_commands.py`, `README.md`, `claude.md`, `.gitignore`, `docs/paper/SFA_English_Whitepaper_v1.3.0.docx`, `docs/plans/02-sondas/control_publicacion.py`, `docs/plans/02-sondas/sonda_reasoning_effort.py`, `docs/plans/01-sondas/reversiones.py`, `docs/plans/03-evolucion-tras-v1.2.0.md` y `docs/plans/04-sondas/`.
- **Símbolos y conexiones sellados**:
  - `sinks.py::WriteAheadLogSink.append_if_head`, `recover_with_head`, `compact(expected_head=)` y `WalHeadMismatch` -> `IdempotentActionLog`, tests.
  - `sinks.py::IdempotentActionLog._write` -> `_execute` (`execute`, `execute_package`), `resolve`; `compact` relee y compacta con `expected_head`.
  - `test_readme_commands.py::test_readme_python_block_runs_as_written` -> los dos bloques `python` del README; `needs_posix` de `conftest.py`.
  - `control_publicacion.py`: «version en el whitepaper» (todos los modos) y «seguridad del repositorio publico» (`--release`).
- **Verificación técnica**: Tests [OK] (332 passed, 1 skipped en Linux con Python 3.14 y 3.12; Windows 11 medido sobre el commit de implementación) | Linter/Tipos [OK] | Documentación [OK]
- **Restricciones / Invariantes Vigentes**:
  - Varias instancias y procesos pueden compartir un log idempotente: cada escritura se condiciona a la cabeza del WAL bajo su cerrojo exclusivo, y una guarda que no se cumple solo es definitiva si la cabeza conocida es la del fichero.
  - Releer ante una escritura ajena cuesta O(n); el techo está anotado en el código.
  - Los bloques `python` del README se ejecutan en la suite; uno nuevo obliga a cambiar `test_readme_python_blocks_are_found`.
  - El whitepaper se llama `SFA_English_Whitepaper_v<versión>.docx` y su título lleva la versión de `pyproject.toml`.
  - Un repositorio público no pasa el control `--release` sin el aviso privado de vulnerabilidades, la detección de secretos y la protección de *push*.

---

## 10. Después del sello (2026-12-24)

- **Versión `1.4.0`**, aprobada por el titular, en un commit propio que no toca código: `pyproject.toml`, `CITATION.cff` (versión y resumen), la cita BibTeX y el enlace del README, y la primera línea de `claude.md`. P1 añade API pública (§2): es un cambio menor de versión.
- **Whitepaper `v1.4.0`.** `docs/paper/SFA_English_Whitepaper_v1.3.0.docx` pasa con `git mv` a `SFA_English_Whitepaper_v1.4.0.docx`, y su título cambia en dos sitios (`(SFA) v1.3.0` → `(SFA) v1.4.0`); el resto del texto ya describe P1 y P7. Validado con `validate.py` contra el original: 47 párrafos antes y después.
- **Etiqueta `v1.4.0`**, aprobada por el titular: se crea sobre el commit que añade este apartado y se publica. El control de publicación en modo `--release` exige la etiqueta en `HEAD` y construye el paquete.
- **Edición profesional del whitepaper** (2026-12-24, `/champliar-docs` a petición del titular). `SFA_English_Whitepaper_v1.4.0.docx` tiene formato de artículo: cabecera y resumen a una columna, cuerpo a dos columnas en A4, Times 10 pt justificado con guionado, cabecera corrida y número de página. Los títulos llevan `keepNext` y `keepLines`, todos los párrafos llevan `widowControl`, y las filas de tabla `cantSplit` y `keepNext`, de modo que ningún título, línea viuda o huérfana ni tabla queda partida o separada de lo que sigue. Las tres figuras de `docs/diagrams/` van a todo el ancho en marcos flotantes arriba de página, como PNG de unos 335 ppp rasterizados con Chrome desde los SVG (535 KB el documento, por debajo del límite de 1 MiB del control); Word y LibreOffice pintan el SVG distinto que un navegador (halo de Maljut, orden y centrado del hebreo) y una imagen se ve igual en todos. Las secciones nuevas son Introduction, Flow Topology and the Supernal Triad, Security and Threat Model, Verification Methodology, Conclusion y References, con cinco tablas y el apartado 6.1 sobre el log compartido. Los 47 párrafos originales conservan su texto: cambian el formato, el número de los títulos y el «- » de las viñetas, que pasa a ser viñeta real. Cada PNG guarda en un bloque `tEXt` el SHA-256 de su SVG, y `tests/test_diagrams.py::test_whitepaper_figures_come_from_the_current_diagrams` exige que coincida con el SVG versionado.
  - **Sin verificar:** (1) la maquetación se comprobó con LibreOffice, no con Word; Word guiona con otro diccionario y puede mover algún salto de línea. (2) La frase sobre Windows 11 se apoya en la medición del §8, hecha sobre `432a991`, cuyo código de producción coincide con el de `v1.4.0`. (3) Las cifras de la tabla IV salen del README y no se volvieron a medir en esta edición. (4) Los datos bibliográficos de las ocho referencias se citan sin cotejarlos con la fuente.
  - **Fecha de la versión.** `CITATION.cff` lleva `date-released: "2026-12-24"`, la fecha de `1.4.0`.
  - **Generador versionado.** `docs/paper/build_whitepaper.py` construye el `.docx` desde la edición base (`git show 1ad53e5:docs/paper/SFA_English_Whitepaper_v1.4.0.docx`), `docs/diagrams/` y los PNG rasterizados con Chrome; su cabecera da los comandos. Con esas entradas reproduce el `.docx` versionado byte a byte.
  - **Diagramas, Maljut legible fuera del navegador.** El halo negro del texto blanco de Maljut es una copia del texto pintada por detrás (`build_diagrams.py`, `_node`). Con `paint-order="stroke"`, LibreOffice pinta el trazo encima y el texto sale negro sobre los cuartos oscuros; con la copia por detrás, el texto se lee blanco en Chrome, en LibreOffice con el SVG suelto y en LibreOffice dentro del `.docx`. Los otros nueve nodos no cambian.
  - **Hebreo de los diagramas.** Con las figuras en PNG, el hebreo sale centrado y en su orden en Word y en LibreOffice (revisado en el PDF exportado: «מלכות», «כתר», «חכמה»). Con el SVG incrustado, Word lo descentraba y LibreOffice lo invertía; quitar `direction="rtl"` no lo cambiaba.
  - **PDF desde Word** (`docs/paper/SFA_English_Whitepaper_v1.4.0.pdf`, Acrobat PDFMaker 18, 9 páginas, A4). Todas las palabras de los 211 párrafos y celdas del `.docx` están en el PDF; las de tablas y referencias salen intercaladas al extraer el texto, y Word parte `dispatch_async()` con guion en la tabla V. Las cifras derivadas cuadran con su cálculo (22 arcos, 24 evaluaciones, 5.64×, 4.53 y 25.52 µs, 30 posiciones, 4,251 y 2,295 µs), y la fórmula del desplazamiento coincide con `engine.py:210`. En las tres figuras, el hebreo sale centrado y en su orden y Maljut en blanco. PDFMaker guarda las figuras a 150 ppp, dos de ellas en JPEG: se leen, más blandas que en el `.docx`. El control admite como binarios el `.docx` y su PDF con el mismo nombre.
- **Repositorio público** (2026-12-24, por el titular). La API de GitHub da `visibility: public`, `secret_scanning` y `secret_scanning_push_protection` en `enabled`, `private-vulnerability-reporting` con `enabled: true` y 0 alertas de secretos abiertas. El control en modo `--release` da OK en «seguridad del repositorio publico». La comprobación «etiqueta v1.4.0 en HEAD» falla mientras haya commits de documentación después de la etiqueta: pasa en verde en la próxima versión.
