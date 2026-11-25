# 01 — Auditoría completa de SFA v1.1.0

- **Fecha:** 2026-11-25
- **Commit auditado:** `069c682` (rama `main`, árbol limpio)
- **Alcance:** `src/sfa`, `src/sfa_ai`, `examples/`, `benchmarks/`, `tests/`, `README.md`, `claude.md`, `CITATION.cff`, `pyproject.toml` y el texto del whitepaper `docs/paper/SFA_English_Whitepaper_v1.1.0.docx`.
- **Pregunta:** ¿es SFA un patrón **matemáticamente irrefutable**, **consistente**, **multipropósito** y que **cumple lo que promete**? Donde no lo cumple: ¿se arregla el código o se corrige la documentación?
- **Reproducibilidad:** todas las sondas y sus salidas están en [`01-sondas/`](01-sondas/). Para ejecutarlas: `PYTHONPATH=src:. python docs/audits/2026-11-25/01-sondas/probes.py` y `.../bench_fair.py`.

---

## 0. Veredicto

| Eje | Veredicto | Motivo principal |
| :-- | :-- | :-- |
| Matemáticamente irrefutable | **No** | Tres propiedades anunciadas como garantías tienen contraejemplos ejecutables: integridad del WAL (P1), atomicidad del 2PC (P4, P6) y aislamiento de `rollback_plan` (P5). La topología de 22 canales no interviene en ninguna ejecución (punto 16). |
| Consistente | **Parcial** | Código y tipos son coherentes (`mypy --strict` limpio, 50/50 tests). La documentación afirma cosas que el código no hace: purga de `sys.modules`, IPC entre procesos, autoría del speedup, CI y la cuenta de ficheros. |
| Multipropósito | **Sí en el motor; no en la topología** | `SephiroticEngine[S, I]` es genérico y sirve en 6 dominios distintos (ejemplos 01–06). Los «10 nodos» son 9 *hooks* opcionales de un pipeline lineal; el grafo no restringe nada. |
| Cumple lo que promete | **No en seguridad ni en persistencia** | WAL falsificable y destructivo ante una clave errónea; guard SQL eludible por 5 vías; benchmark que atribuye a `SharedMemory` un efecto que viene de mutar en sitio. |

**Lo que sí está probado y aguanta:**

1. El grafo es conexo, con |V| = 10, |E| = 11 y número ciclomático 2 (ciclos Biná–Jésed–Guevurá y Tiféret–Hod–Yesod).
2. En la ruta `dispatch_outcome`, los commits se serializan (`_io_lock`, [engine.py:369](../../../src/sfa/yetzirah/engine.py#L369)) y se validan con OCC por versión ([engine.py:372](../../../src/sfa/yetzirah/engine.py#L372)).
3. Con `verify_rota=True`, cada snapshot guardado en Hod se decodifica exactamente al estado que representa ([engine.py:287](../../../src/sfa/yetzirah/engine.py#L287)).
4. `DAAT_ABYSS_BUS` queda aislado por hilo y corrutina y se restaura en el `finally` ([engine.py:418-419](../../../src/sfa/yetzirah/engine.py#L418-L419)).

---

## 1. Mediciones base (tanda única, antes de cualquier conclusión)

| Medición | Resultado | Fuente |
| :-- | :-- | :-- |
| `mypy src tests examples benchmarks` | `Success: no issues found in 37 source files` | Python 3.14.5, mypy 2.4.1 |
| `pytest -v` | **50 passed** (3.14.5) · **50 passed** (3.12, `uv --python /usr/bin/python3.12`) | |
| `ruff check .` | **46 errores** (39 con `--isolated`); el proyecto no tiene `[tool.ruff]` | |
| Ejemplos 01–06 | los 6 terminan con `exit=0` | |
| `bench_zero_gc.py` (1 ejecución) | 217 435 vs 39 796 ticks/s → **5,46×** | |
| Speedup en 10 ejecuciones | min **5,29** · mediana **5,96** · max **6,45** | `01-sondas/bench_fair.out` |
| Base justa (mediana de 7) | `SharedMemory` 234 406 · `array('d')`+memoryview en heap 246 766 · `list` mutable **760 267** ticks/s | `01-sondas/bench_fair.out` |
| `ipc_lock()` por actualización | **19,90 µs**, frente a 4,6 µs por tick sin lock | `probes.out` P13 |
| Líneas en `src/` | 2 754 físicas · 2 494 no vacías (el README dice «~2,650») | `wc -l` |

### Predicciones escritas antes de ejecutar las sondas (regla 5)

Cada sonda imprime su `PRED` junto a la `OBS` en `01-sondas/probes.out`. Se confirmaron **las 13 predicciones**. Antes de medir, quedó escrito qué significaba cada resultado posible:

- Si P1–P3 no se reproducían, los puntos 1–3 se cerraban como «camino teórico» y bajaban de prioridad.
- Si P9b fallaba en SQLite, el punto 6 quedaba limitado a PostgreSQL y MySQL.
- Si una `list` mutable no superaba a `SharedMemory`, el punto 10 se reducía a una cuestión de redacción.

---

## 2. Puntos

Formato de cada punto: **Evidencia** · **Daño** (hoy o camino abierto) · **Sesgo** (hacia dónde se equivoca) · **Falsación** (qué lo desmentiría) · **Remedio** (código o documentación) · **Estado**. El orden lo deciden la dirección y la magnitud del error.

### Persistencia (WAL)

#### 1. El WAL con HMAC acepta tramas falsificadas sin la clave
- **Evidencia:** [sinks.py:109-125](../../../src/sfa/assiah/sinks.py#L109-L125) acepta tramas «legado» de 3 campos `LSN|CRC|JSON`, que solo llevan un CRC32 sin clave, y les **calcula** el hash de cadena en lugar de comprobarlo. Sonda P1: se reescribe el log entero con tramas legado y se reabre con la clave correcta → `recover_records()` devuelve `['pay:mallory:1000000', 'pay:mallory:2000000']`.
- **Daño:** **hoy**. La propiedad «tamper-evident HMAC-SHA256» del README §3 y de la tabla de amenazas queda reducida a la de un CRC32, que no protege nada frente a un atacante.
- **Sesgo:** optimista y de seguridad. Es el defecto más grave del informe.
- **Falsación:** que una trama de 3 campos sea rechazada cuando `hmac_key is not None`.
- **Remedio (código):** eliminar la rama de 3 campos, o aceptarla solo detrás de un `allow_legacy=True` explícito que nunca conviva con `hmac_key`. Añadir un test con la forja de P1.
- **Estado:** PENDIENTE

#### 2. Una trama inválida no deja evidencia: borra el log a partir de ella
- **Evidencia:** [sinks.py:59-64](../../../src/sfa/assiah/sinks.py#L59-L64) aplica `os.truncate` hasta el último prefijo válido. Sonda P2: abrir un log de 249 bytes con otra clave lo deja en **0 bytes**.
- **Daño:** **hoy**.
  - Con una clave mal configurada, al arrancar se borra todo el historial.
  - Con una manipulación, al arrancar se borra la prueba de la manipulación y todo lo válido que venía detrás.
  - El test `test_wal_truncates_corrupt_tail_so_subsequent_writes_recover` presenta este comportamiento como correcto.
- **Sesgo:** destructivo. Un dato ilegible se trata como «cola rota» (regla 9): se lee una ausencia como si fuera un valor.
- **Falsación:** que, tras abrir con una clave errónea, el fichero conserve su tamaño.
- **Remedio (código):**
  - Truncar **solo** una última línea sin `\n` (escritura rota de verdad).
  - Ante un CRC o una cadena inválidos en una línea completa, no tocar el fichero: lanzar una excepción o mover el fichero a cuarentena (`.corrupt-<ts>`).
- **Estado:** PENDIENTE

#### 3. Una escritura rota de otro proceso hace perder después una trama ya confirmada con `fsync`
- **Evidencia:** [sinks.py:221-227](../../../src/sfa/assiah/sinks.py#L221-L227) añade la trama nueva al final aunque `_read_tail_state` haya encontrado basura en la cola ([sinks.py:169-173](../../../src/sfa/assiah/sinks.py#L169-L173)): recalcula el LSN pero no trunca. Sonda P3: `materialize_batch(["two-fsynced"])` devuelve LSN 2 y, al reabrir, solo queda `['one']`.
- **Daño:** camino abierto en el escenario multi-escritor que el README anuncia («multi-writer LSN discovery»). Rompe la durabilidad, que es lo único que un WAL debe garantizar.
- **Sesgo:** optimista. Se devuelve un LSN confirmado que luego se pierde.
- **Falsación:** que P3 recupere `two-fsynced`.
- **Remedio (código):** si la cola no termina en `\n`, truncar hasta el último `\n` dentro del lock exclusivo **antes** de escribir.
- **Estado:** PENDIENTE

#### 4. Una truncación de la cola es indetectable (sin ancla)
- **Evidencia:** la cadena empieza en `GENESIS_HASH` ([sinks.py:22](../../../src/sfa/assiah/sinks.py#L22)) y nada guarda el último hash ni el último LSN fuera del propio fichero.
- **Daño:** camino abierto. Quien pueda escribir el fichero puede borrar las últimas *k* tramas sin que nadie lo note.
- **Sesgo:** optimista, por la palabra «tamper-evident».
- **Falsación:** que exista un mecanismo de ancla externa (último hash publicado o guardado en otro sitio).
- **Remedio (documentación):** decir en el README que la cadena detecta modificación e inserción, pero no truncación de la cola, salvo que se ancle el último hash fuera del fichero.
- **Estado:** PENDIENTE

#### 5. En Windows, el modo texto convierte cada trama en inválida
- **Evidencia:** [sinks.py:226](../../../src/sfa/assiah/sinks.py#L226) abre el fichero con `open("a", encoding="utf-8")`, sin `newline=""`. En Windows eso escribe `\r\n`, y el `\r` queda dentro del payload y rompe el CRC. Sonda P11 (simulando CRLF en Linux) → **0 registros** recuperados, y por el punto 2 el fichero se trunca entero. Las ramas `win32` llevan `pragma: no cover` y no hay CI en Windows.
- **Daño:** camino abierto. El README anuncia `msvcrt.locking` como soporte multiplataforma.
- **Sesgo:** optimista.
- **Falsación:** ejecutar la suite en Windows con el WAL y obtener los registros.
- **Remedio (código):** abrir en binario (`"ab"`) o con `newline=""`. Mientras no haya CI en Windows, el README debe decir «probado solo en POSIX».
- **Estado:** PENDIENTE

### Motor (Yetzirah)

#### 6. El «2PC atómico» no es atómico: los efectos externos sobreviven a un commit fallido
- **Evidencia:**
  - [engine.py:391-394](../../../src/sfa/yetzirah/engine.py#L391-L394) ejecuta `before_commit` y luego `external_materialize`, sin fase de *abort*.
  - Sonda P4: `before_commit` persiste `5`, `external_materialize` lanza una excepción y el resultado es `wal=[5]`, `state=0`.
  - Sonda P6: la comprobación ROTA se hace **después** de la I/O ([engine.py:397](../../../src/sfa/yetzirah/engine.py#L397)); el `ValueError` deja `side=[1]`, `state=0`.
- **Daño:** **hoy**, en cualquier uso que combine WAL y materialización (ejemplos 04 y 06). Al rehidratar, el WAL reproduce un estado que nunca se comprometió. Los lectores de `engine.state` no ven estados sin confirmar, pero el sistema externo sí: es un *read uncommitted* hacia fuera.
- **Sesgo:** optimista. El README dice «Atomic Two-Phase Commits».
- **Falsación:** que P4 o P6 terminen con el WAL vacío, o con el estado comprometido.
- **Remedio:**
  - Código: hacer `_encode_snapshot` **antes** de la I/O y añadir un `on_abort(committed)` que compense `before_commit` si falla `external_materialize`.
  - Documentación, como alternativa: llamarlo «commit write-ahead con compensación a cargo del llamante», no 2PC.
- **Estado:** PENDIENTE

#### 7. `rollback_plan` pierde su efecto si hay un dispatch en curso: el plan revertido resucita
- **Evidencia:** `abort_unmaterialized_commit` modifica el estado solo bajo `_lock`, sin `_io_lock` ([engine.py:457](../../../src/sfa/yetzirah/engine.py#L457)). El dispatch concurrente comprobó la versión en la línea 372 y escribe en la 399 sin volver a comprobarla. Sonda P5: `rollback_plan(p1)` devuelve `True` y emite la compensación, pero `p1` **vuelve a estar** en `approved_plans`.
- **Daño:** **hoy**, cuando hay planes concurrentes con un sink lento (red). Se compensa externamente algo que el estado interno sigue dando por aprobado.
- **Sesgo:** optimista. El docstring dice «sin afectar commits concurrentes».
- **Falsación:** que P5 termine sin `p1`.
- **Remedio (código):** tomar `_io_lock` en `abort_unmaterialized_commit`, o volver a comprobar `self._version == expected_version` justo antes de la línea 397.
- **Estado:** PENDIENTE

#### 8. Guevurá valida el candidato, pero lo que se publica es `on_commit(candidato)`
- **Evidencia:**
  - [engine.py:384-388](../../../src/sfa/yetzirah/engine.py#L384-L388) aplica `on_commit` después de la validación, y su salida no se valida.
  - `abort_unmaterialized_commit(reconcile_concurrent=…)` reescribe el estado y todo el historial sin pasar por Guevurá ([engine.py:468-478](../../../src/sfa/yetzirah/engine.py#L468-L478)).
- **Daño:** camino abierto. En el enjambre, `on_commit` solo añade el plan aprobado, que es inocuo. El enunciado formal «todo estado publicado satisface Guevurá» es falso en general.
- **Sesgo:** optimista, solo en la formulación.
- **Falsación:** un `on_commit` que viole el invariante y quede publicado.
- **Remedio:** documentar el invariante exacto («Guevurá valida el candidato previo a `on_commit`; `on_commit` debe preservar el invariante»), o volver a validar tras `on_commit`.
- **Estado:** PENDIENTE

#### 9. `max_reconciliation_steps=0` se acepta y rechaza todo intent válido
- **Evidencia:** sin validación en [engine.py:249-252](../../../src/sfa/yetzirah/engine.py#L249-L252); el bucle de [engine.py:347](../../../src/sfa/yetzirah/engine.py#L347) no se ejecuta. Sonda P7 → `rejected`.
- **Daño:** camino abierto, por mala configuración.
- **Sesgo:** conservador (rechaza de más), así que la prioridad es baja.
- **Falsación:** que el constructor lance `ValueError` con 0.
- **Remedio (código):** `if max_reconciliation_steps < 1: raise ValueError`.
- **Estado:** PENDIENTE

### Guardrails y sandbox (`sfa_ai`)

#### 10. `SqlReadOnlyGuard` se elude por al menos 5 vías con `allowed_tables={"users"}`
- **Evidencia:** sonda P9; todas las consultas dan **0 violaciones**:

  | Consulta | Dialecto | Por qué pasa |
  | :-- | :-- | :-- |
  | `WITH x AS (TABLE secrets) SELECT * FROM x` | PostgreSQL | `TABLE` no es `FROM`/`JOIN` ([guardrails.py:819-822](../../../src/sfa_ai/guardrails.py#L819-L822)) |
  | `SELECT * FROM (secrets CROSS JOIN users)` | PostgreSQL, **SQLite** | el segmento `FROM` acaba en `(` |
  | `SELECT * FROM users STRAIGHT_JOIN secrets` | MySQL | `\bJOIN` no casa dentro de `STRAIGHT_JOIN` |
  | `SELECT a FROM users #'⏎, secrets -- '` | MySQL | el lexer no trata `#` como comentario y toma `'…'` por un literal |
  | `SELECT * FROM otherschema.users` | todos | solo se compara el último componente ([guardrails.py:1080](../../../src/sfa_ai/guardrails.py#L1080)) |

  Control: `SELECT * FROM users, secrets` sí se bloquea. Sonda P9b: SQLite ejecuta la segunda consulta y devuelve `[('hunter2', 1)]`.
- **Daño:** **hoy**, filtración de tablas no autorizadas. El README presenta el guard como *allowlist* de tablas.
- **Sesgo:** optimista y de seguridad.
- **Falsación:** que cada vector produzca `FORBIDDEN_SQL_TABLE`.
- **Remedio:**
  - Código: añadir `TABLE` a las palabras prohibidas, tratar `(` tras `FROM`/`JOIN` como un nuevo inicio de lista de tablas, usar `\w*JOIN`, tratar `#` como comentario o rechazarlo, y comparar el nombre cualificado completo.
  - Documentación, obligatoria aunque se arregle el código: es un **filtro léxico heurístico**, no un parser. La garantía de solo lectura la da el rol `READ ONLY` de la base de datos, y la tabla de amenazas debe ponerlo como requisito, no como «adaptador enterprise» opcional.
- **Estado:** PENDIENTE

#### 11. `AstCodeSafetyGuard` deja pasar reservas de memoria arbitrarias vía formato de cadenas
- **Evidencia:** sonda P8: `"%999999999d" % 1` y `f"{1:>999999999}"` pasan con 0 violaciones; el operador `%` (`ast.Mod`) no se inspecciona. P8b: el sandbox reserva y devuelve 100 MB sin error. Además, un paso `python_exec` sin la clave `code` se valida como código vacío ([guardrails.py:239](../../../src/sfa_ai/guardrails.py#L239)).
- **Daño:** camino abierto. La cota real la pone `RLIMIT_AS`, y solo si se pudo aplicar (punto 12). El guard por sí solo no acota recursos.
- **Sesgo:** optimista.
- **Falsación:** que esas tres expresiones produzcan violaciones.
- **Remedio (código):** rechazar `BinOp(Mod)` con un literal `str` a la izquierda, y anchos o precisiones mayores que `MAX_STRING_LITERAL_LEN` en `format_spec`. Rechazar un paso sin `code`.
- **Estado:** PENDIENTE

#### 12. Sandbox: límites que fallan en silencio, una «purga de `sys.modules`» que no existe y un solo límite de memoria
- **Evidencia:**
  - `strict_rlimits=False` por defecto ([sandbox.py:104](../../../src/sfa_ai/sandbox.py#L104)). Sonda P10: con un `RLIMIT_CPU` imposible, el código se ejecuta igual y devuelve `success=True` sin avisar. Con `strict=True` se obtiene el código de salida 125 (P10b), que es lo correcto.
  - `grep sys.modules src/sfa_ai/sandbox.py` → nada. README:138, `claude.md`:21 y el whitepaper afirman «purged `sys.modules`».
  - [sandbox.py:128-131](../../../src/sfa_ai/sandbox.py#L128-L131) aplica **el primero** de `AS`/`DATA`/`RSS` que funciona (`break`), no los tres. `RLIMIT_RSS` no tiene efecto en Linux.
  - No hay red ni sistema de ficheros aislados. Si se elude el guard AST, el proceso hijo puede leer cualquier fichero del usuario.
- **Daño:** **hoy**, en la documentación. Camino abierto en ejecución (macOS, contenedores donde `setrlimit` falla).
- **Sesgo:** optimista y de seguridad.
- **Falsación:** que el código contenga una purga de `sys.modules`, o que P10 devuelva `success=False`.
- **Remedio:** `strict_rlimits=True` por defecto, o al menos devolver los límites no aplicados en `stderr`. Quitar «purged `sys.modules`» de README, `claude.md` y whitepaper, o implementarla. Redactarlo como «`RLIMIT_AS` (o `DATA` si `AS` falla)».
- **Estado:** PENDIENTE

#### 13. `execute_with_observation` devuelve `True` aunque agote los turnos sin `FINAL`
- **Evidencia:** [reconciler.py:347](../../../src/sfa_ai/reconciler.py#L347).
- **Daño:** camino abierto. El llamante confunde «se acabó el presupuesto» con «convergió».
- **Sesgo:** optimista.
- **Falsación:** que una ejecución sin `FINAL` devuelva `False`.
- **Remedio (código):** devolver `False` o un estado tri-valor (`converged` / `exhausted` / `rejected`).
- **Estado:** PENDIENTE

### Memoria compartida y rendimiento

#### 14. `ZeroGCBuffer(create=False)` en otro proceso destruye el segmento del creador
- **Evidencia:** sonda de adjunción entre procesos. El consumidor (un subproceso) se adjunta, escribe, hace `close()` y termina. Su `resource_tracker` ejecuta `unlink` del segmento («leaked shared_memory objects… `/psm_…`»), y el creador ya no puede volver a adjuntarse (`False`). En Python ≥ 3.13, `SharedMemory(track=False)` evita el problema; en 3.12 no hay parámetro.
- **Daño:** **hoy**, en todo uso IPC real entre procesos, que es justo la razón de usar `SharedMemory`. El test `test_zerogc_ipc_attach_create_false…` se adjunta **en el mismo proceso**, por lo que no lo detecta.
- **Sesgo:** optimista. «IPC-synchronized», «create=True/False».
- **Falsación:** que, tras terminar el consumidor, el segmento siga adjuntable.
- **Remedio (código):** pasar `track=False` cuando `not create` en ≥ 3.13; en 3.12, `resource_tracker.unregister`. Añadir un test con `subprocess`.
- **Estado:** PENDIENTE

#### 15. El speedup «5.47x–7.10x» no viene de `SharedMemory` y se obtuvo como máximo y mínimo de varias ejecuciones
- **Evidencia:**
  - Con la misma carga, una `list` mutable hace **760 267** ticks/s, frente a **234 406** de `SharedMemory`: la lista es 3,2× **más rápida**. `array('d')` en el heap empata con `SharedMemory` (246 766). Fuente: `bench_fair.out`.
  - La comparación del README enfrenta «mutar en sitio» con «reasignar 30 dataclasses inmutables por tick» ([bench_zero_gc.py:99-103](../../../benchmarks/bench_zero_gc.py#L99-L103)).
  - En 10 ejecuciones: min 5,29 · mediana 5,96 · max 6,45. El rango publicado no indica cuántas ejecuciones hubo ni qué estadístico es (regla 10).
  - La ruta sincronizada nunca se mide: `ipc_lock()` cuesta **19,9 µs** por actualización (P13), unas 4 veces el tick entero. Además deja ficheros `.lock` en `/tmp` (P13b).
  - «0 bytes» lo mide `tracemalloc`; los `float` intermedios salen de la *freelist*, que `tracemalloc` no ve.
- **Daño:** **hoy**, en la documentación y el whitepaper.
- **Sesgo:** optimista. Atribuye la mejora a la tecnología equivocada.
- **Falsación:** que `SharedMemory` supere de forma reproducible a `array('d')` y a `list` en la misma carga.
- **Remedio (documentación y benchmark):**
  - Publicar la mediana con N y las tres líneas base.
  - Atribuir la mejora a «actualización en sitio frente a reasignación inmutable».
  - Justificar `SharedMemory` solo por la compartición entre procesos (una vez arreglado el punto 14).
  - Medir aparte el coste de `ipc_lock`.
- **Estado:** PENDIENTE

### Fundamento formal (topología y ROTA)

#### 16. La topología de «22 canales» no tiene semántica en ejecución
- **Evidencia:**
  - `CANONICAL_ROTA_PAIRS` solo se lee en `validate_topology_axioms` ([axioms.py:42-58](../../../src/sfa/atziluth/axioms.py#L42-L58)).
  - El motor nunca lee `path_id`, `origin` ni `target` de `RotaPath`: `grep` sobre `src` y `examples` no encuentra usos.
  - Los «nodos» son 9 *callbacks* opcionales encadenados en orden fijo ([engine.py:314-328](../../../src/sfa/yetzirah/engine.py#L314-L328)); Jésed y Guevurá son obligatorios.
  - La validación comprueba constantes contra otras constantes.
  - La sonda P12 sustituye la arista 10 por un duplicado de la 8 (Tiféret–Hod) y la validación **sigue devolviendo `True`**: no comprueba que las aristas sean distintas.
  - «22 bidirectional channels» mezcla dos cosas: son 11 aristas no dirigidas, es decir, 22 arcos **dirigidos**.
- **Daño:** **hoy**, en la pretensión de «patrón matemático». El grafo no restringe ninguna ejecución: cualquier otro grafo conexo de 11 aristas produce exactamente el mismo comportamiento.
- **Sesgo:** optimista. Presenta como invariante algo decorativo.
- **Falsación:** una ejecución cuyo resultado cambie al cambiar `CANONICAL_ROTA_PAIRS`.
- **Remedio (elegir uno; decisión del usuario):**
  - **(a) Documentación:** presentar la topología como **vocabulario y mapa conceptual**, y el motor como un pipeline lineal de 9 etapas con OCC.
  - **(b) Código:** que cada `RotaPath` registrado se compruebe contra `CANONICAL_ROTA_PAIRS` (origen y destino existentes como arista) y que las etapas solo puedan conectarse por aristas declaradas. Añadir la comprobación de aristas distintas (`len({frozenset((a, b)) for _, a, b in pairs}) == 11`).
- **Estado:** BLOQUEO: la elección entre (a) y (b) es del usuario. Lo resuelve decidir si la topología es contrato de ejecución o metáfora.

#### 17. «Left-inverse and idempotency» sobre muestras no es una prueba, y lo que se llama idempotencia no lo es
- **Evidencia:** `verify_rota_roundtrip` comprueba `b(f(x)) = x` y `f(b(f(x))) = f(x)` ([contracts.py:23-26](../../../src/sfa/briah/contracts.py#L23-L26)).
  - La segunda condición se deduce de la primera si `f` es una función determinista; no es idempotencia. Idempotencia sería `f∘f = f`, y ni siquiera tiene tipo, porque `f: I → O`.
  - Comprobar sobre una lista de muestras no demuestra ∀x.
  - `verify_rota_laws` no tiene ningún test.
- **Daño:** **hoy**, en la terminología. La garantía real (punto 3 de «Lo que sí está probado»: cada snapshot guardado se decodifica exactamente) sí es sólida.
- **Sesgo:** optimista, solo en la redacción.
- **Falsación:** —
- **Remedio (documentación):** escribir «inverso por la izquierda verificado en tiempo de ejecución para cada snapshot almacenado, y por muestreo con `verify_rota_laws`». Quitar «idempotency». Añadir un test de `verify_rota_laws` con un codec que falle.
- **Estado:** PENDIENTE

### Documentación y entorno

#### 18. README y whitepaper: bloques rotos y cifras que no cuadran
- **Evidencia:**
  - El bloque Quick Start no es Python válido: `SyntaxError: unterminated string literal` en la línea 29 del bloque (README:124-125). Un `\n` se convirtió en un salto de línea real; lo mismo pasa en README:21 (`JSON_PAYLOAD⏎`).
  - README:140: los `|` sin escapar dentro de un *code span* parten la celda en GFM, y la fila de la tabla de amenazas se descuadra.
  - README «tests/ (37 files, 50 tests)»: hay **7** ficheros de test. 37 es lo que cuenta mypy en `src tests examples benchmarks`.
  - README «~2,650 LOC»: se miden 2 754 líneas físicas y 2 494 no vacías.
  - El whitepaper dice «enforced automatically in CI»: el CI se eliminó en `069c682`.
  - «Python 3.12+»: verificado ahora en 3.12 y 3.14 (50/50 en ambas). Ese punto cuadra.
- **Daño:** **hoy**. El primer ejemplo que copia un lector falla.
- **Sesgo:** optimista.
- **Falsación:** `ast.parse` del bloque sin error.
- **Remedio (documentación):** corregir los dos `\n`, escapar los `\|`, poner «7 test files, 50 tests» y la cifra de LOC medida, y quitar «in CI» del whitepaper (o restaurar un CI local o un hook pre-commit).
- **Estado:** PENDIENTE

#### 19. Ruff está declarado como dependencia de desarrollo, pero el código no lo pasa
- **Evidencia:** `pyproject.toml` incluye `ruff>=0.5` y no tiene `[tool.ruff]`. `ruff check .` da 46 errores y `--isolated` da 39: 20 `I001` de orden de imports, `UP046/047` y dos `S110`/`BLE001` (`except Exception: pass` en [engine.py:48-54](../../../src/sfa/yetzirah/engine.py#L48-L54)). `claude.md` §3.4 no incluye ruff en el gate.
- **Daño:** solo un camino abierto, y de higiene.
- **Sesgo:** neutro.
- **Falsación:** `ruff check .` limpio.
- **Remedio:** o se añade ruff al gate y se corrige (28 se arreglan con `--fix`), o se quita de `dev`.
- **Estado:** PENDIENTE

#### 20. Los 37 commits están firmados con un email distinto al de la regla 7
- **Evidencia:** `git log --format='%ae %ce'` → 37 × `ealcober@ealcober.com`. La configuración local actual ya es la correcta.
- **Daño:** solo un camino abierto: la verificación de GitHub y los despliegues dependientes. No hay Vercel en este repositorio.
- **Sesgo:** neutro.
- **Falsación:** —
- **Remedio:** ninguno por cuenta propia, porque reescribir historial publicado está vetado (regla 16).
- **Estado:** BLOQUEO: decisión del usuario entre dejar el historial como está o reescribirlo.

---

## 3. Matriz promesa → realidad

| Promesa (README / claude.md) | Realidad medida | Punto |
| :-- | :-- | :-- |
| Atomic 2PC, zero read-uncommitted | Atomicidad interna sí; efectos externos sin abort | 6 |
| Surgical `rollback_plan` sin afectar concurrentes | Se pierde con un dispatch en curso | 7 |
| Canonical 22-channel ROTA topology | Constante sin efecto en ejecución; acepta aristas duplicadas | 16 |
| Runtime left-inverse en Hod | **Sí** (comprobado antes del append); pero se hace tras la I/O | 6, 17 |
| Tamper-evident HMAC WAL | Forjable sin clave; truncación indetectable | 1, 4 |
| O(1)-RAM recovery + truncation of torn tail | Trunca también lo válido; pierde frames de otro escritor | 2, 3 |
| Cross-platform (`msvcrt`) | CRLF invalida el log; sin pruebas en Windows | 5 |
| IPC `SharedMemory` `create=False` | El consumidor destruye el segmento | 14 |
| 5.47x–7.10x por Zero-GC | Efecto de mutar en sitio; una `list` es 3,2× más rápida | 15 |
| SQL table allowlist | 5 vías de evasión, una ejecutada en SQLite | 10 |
| AST allowlist acota DoS | Formateo con `%` y anchos no acotados | 11 |
| Sandbox: purged `sys.modules`, RLIMIT AS/DATA/RSS | No hay purga; un solo límite de memoria; fallo silencioso | 12 |
| Dependency Rule (capas hacia dentro) | **Cumple** (test AST) | — |
| Zero dependencies | **Cumple** (`dependencies = []`, solo stdlib) | — |
| `mypy --strict`, 50 tests | **Cumple** en 3.12 y 3.14 | — |
| Daát aislado por hilo y corrutina | **Cumple** | — |

---

## 4. Orden de remediación recomendado

1. **Seguridad e integridad (código):** puntos 1, 2, 3, 10 y 14. Son los que tienen daño hoy y sesgo optimista sobre datos o seguridad.
2. **Atomicidad (código, con el test de P4/P5/P6 como regresión):** puntos 6 y 7.
3. **Documentación que hoy miente:** puntos 12, 15, 17 y 18. Es barato, y deja de detener investigaciones.
4. **Decisión de diseño:** punto 16 (topología como contrato o como metáfora). Sin esa decisión, «patrón matemáticamente irrefutable» no puede afirmarse.
5. **Resto:** puntos 4, 5, 8, 9, 11, 13 y 19.

Cada sonda de `01-sondas/probes.py` es el test de regresión natural de su punto: al arreglarlo, la `OBS` debe invertirse.

---

## 5. Registro de afirmaciones sin verificar

- Que el modelo `gpt-6.1-sol` y el parámetro `reasoning.effort` con los valores `xhigh`/`max` existan en la Responses API de OpenAI. No se llamó a la API, y los tests usan un `http_post` simulado.
- El comportamiento real en Windows de `msvcrt.locking` y del modo texto: solo se simuló CRLF (P11).
- Que PostgreSQL acepte literalmente `WITH x AS (TABLE secrets)` y que MySQL procese `#…⏎` como en P9. Se verificó solo la vía SQLite (P9b); las otras se basan en la gramática documentada de cada motor.
- El contenido completo del whitepaper (999 palabras): solo se cotejaron las cifras y garantías citadas en el punto 18.

## 6. Afirmaciones que se cayeron durante la auditoría

- **«La recursión por alias (`h = f; def f(): h()`) elude el grafo de llamadas del guard AST».** Falsa: cualquier llamada a un nombre que no sea un builtin, un símbolo importado o una función definida da `FORBIDDEN_CALL` ([guardrails.py:745-752](../../../src/sfa_ai/guardrails.py#L745-L752)). Lección: antes de buscar huecos en un análisis derivado, revisar la lista blanca de llamadas, que actúa antes.
- **«La suite podría fallar en 3.12, porque solo había evidencia en 3.14».** Falsa: 50/50 en 3.12. Lección: había un intérprete local disponible; se mide en vez de suponer.
