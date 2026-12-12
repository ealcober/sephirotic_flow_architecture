# 01 — Auditoría completa de SFA v1.1.0

- **Fecha:** 2026-11-25
- **Commit auditado:** `069c682` (rama `main`, árbol limpio)
- **Ampliación:** `/challenge-ampliar`, 2026-11-25. Cada punto lleva challenge, verificación, implementación, tests con criterio de aceptación y documentación. Resultado: 19 puntos `AMPLIADO` y 2 `BLOQUEO`, resueltos después por decisión del usuario, más el P22 de la implementación (§4-bis). Implementación, revisión y sello integrados en `main` en un único commit (`/challenge-revision`, 2026-12-12).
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
| Cumple lo que promete | **No en seguridad ni en persistencia** | WAL falsificable y destructivo ante una clave errónea; guard SQL eludible por 7 vías; benchmark que atribuye a `SharedMemory` un efecto que viene de mutar en sitio. |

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

Cada punto lleva además su **Ampliación** (`/challenge-ampliar`, 2026-11-25) con cinco apartados: challenge, verificación, implementación, tests con criterio de aceptación y documentación. Todos los tests nuevos viven en un único fichero, `tests/test_audit_2026_11_25.py`, con un prefijo `test_pNN_` por punto. Los textos previstos para `README.md`, `claude.md` y el whitepaper van en inglés, que es el idioma de esos documentos.

### Mediciones del challenge (tanda única, solo lectura)

Fuentes: [`01-sondas/challenge.out`](01-sondas/challenge.out) y [`01-sondas/proto_vectors.out`](01-sondas/proto_vectors.out). Las predicciones están escritas en cada sonda antes de ejecutarla.

| Id | Pregunta | Resultado |
| :-- | :-- | :-- |
| C1 | ¿`recover_batches` deja la cadena desfasada? | Sí: al reabrir se pierde `a2` → punto 21 |
| C2 | ¿`SELECT 1 --1 FROM secrets` y `SELECT * FROM (secrets)` pasan el guard? | Sí, los dos; SQLite ejecuta el segundo y devuelve `hunter2` |
| C3 | ¿`strftime("%9999Y")` reserva memoria? | No: devuelve `""` (longitud 0) → hipótesis caída (§6) |
| C4 | ¿El sandbox con `strict_rlimits=True` funciona en Linux? | Sí: `(True, '13', 0)` |
| C5 | ¿Cuánto cuesta un `flock` con el descriptor ya abierto? | 1,73 µs, frente a 19,90 µs abriendo el fichero en cada llamada |
| C6 | ¿Tomar `_io_lock` en `abort_unmaterialized_commit` arregla P5? | Sí: el rollback espera y `p1` queda fuera; sin bloqueo mutuo |
| C7 | ¿`track=False` (≥ 3.13) / `unregister("/" + name)` (3.12) protegen el segmento? | Sí en 3.14.5 y 3.12.3: segmento vivo, `buf[0]=42` |
| Proto | Extractor de tablas por máquina de estados y reglas de formato AST, en memoria | 10/10 vectores bloqueados · 7/7 consultas legítimas aceptadas · 8/8 casos AST · suite 50/50 |

### Persistencia (WAL)

#### 1. El WAL con HMAC acepta tramas falsificadas sin la clave
- **Evidencia:** [sinks.py:109-125](../../../src/sfa/assiah/sinks.py#L109-L125) acepta tramas «legado» de 3 campos `LSN|CRC|JSON`, que solo llevan un CRC32 sin clave, y les **calcula** el hash de cadena en lugar de comprobarlo. Sonda P1: se reescribe el log entero con tramas legado y se reabre con la clave correcta → `recover_records()` devuelve `['pay:mallory:1000000', 'pay:mallory:2000000']`.
- **Daño:** **hoy**. La propiedad «tamper-evident HMAC-SHA256» del README §3 y de la tabla de amenazas queda reducida a la de un CRC32, que no protege nada frente a un atacante.
- **Sesgo:** optimista y de seguridad. Es el defecto más grave del informe.
- **Falsación:** que una trama de 3 campos sea rechazada cuando `hmac_key is not None`.
- **Remedio (código):** eliminar la rama de 3 campos. Añadir un test con la forja de P1.
- **Ampliación:**
  1. **Challenge.**
     - La raíz es la rama `len(parts) == 3` de `_parse_frame` ([sinks.py:109-125](../../../src/sfa/assiah/sinks.py#L109-L125)): **calcula** el hash de cadena en lugar de **compararlo**.
     - Ningún escritor actual produce 3 campos: `materialize_batch` ([sinks.py:225](../../../src/sfa/assiah/sinks.py#L225)) y `compact` ([sinks.py:270](../../../src/sfa/assiah/sinks.py#L270)) escriben 4. El único WAL local, `data/ledger.wal`, empieza por `1|9e9b8601|42fd…|`, es decir, 4 campos.
     - Se descarta `allow_legacy`: sería configuración para un formato que nadie produce.
     - Daño hoy; sesgo optimista. Lo falsaría que la forja de P1 se aceptara con la rama ya borrada.
  2. **Verificación.**
     - Con `hmac_key`, forjar una trama exige forjar HMAC-SHA256.
     - Sin `hmac_key`, la cadena SHA-256 la puede recalcular cualquiera. Ese hueco se trata en el punto 4.
     - Sin bloqueos.
  3. **Implementación.**
     - Se borrarán las líneas 109-125 de `sinks.py`.
     - `_parse_frame` aceptará solo tramas de 4 campos.
     - Una línea completa de 3 campos dejará de parsear y, por el punto 2, hará que se lance `WalIntegrityError` sin modificar el fichero.
  4. **Tests.**
     - Nuevo `test_p01_legacy_three_field_frames_are_rejected`: reproduce la forja de P1 y espera `pytest.raises(WalIntegrityError)` al abrir, con el tamaño del fichero intacto.
     - Ningún test existente usa tramas completas de 3 campos. Las de [test_architecture.py:139](../../../tests/test_architecture.py#L139) y [:299](../../../tests/test_architecture.py#L299) no terminan en `\n`: son colas rotas y se siguen truncando.
     - **Aceptación:** `pytest tests/test_audit_2026_11_25.py::test_p01_legacy_three_field_frames_are_rejected` pasa, y `grep -n "len(parts) == 3" src/sfa/assiah/sinks.py` no devuelve nada.
  5. **Documentación.** README (garantía 3 y tabla de amenazas), `claude.md` (Layer 4) y whitepaper (párrafo 26): «Frames have exactly four fields, `LSN|CRC32|CHAIN|JSON`; any other shape fails verification.»
  - **Cierre.** Raíz verificada en `sinks.py`, y confirmado que no existen productores ni datos en formato de 3 campos. Se cayó la opción `allow_legacy` del esqueleto. No queda nada abierto.
- **Estado:** AUDITADO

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
  - Ante un CRC o una cadena inválidos en una línea completa, no tocar el fichero y lanzar `WalIntegrityError`.
- **Ampliación:**
  1. **Challenge.**
     - La raíz está en [sinks.py:59-64](../../../src/sfa/assiah/sinks.py#L59-L64) y en dos bucles duplicados, `_count_valid_prefix` ([sinks.py:175-189](../../../src/sfa/assiah/sinks.py#L175-L189)) y `_scan_valid_prefix` ([sinks.py:191-205](../../../src/sfa/assiah/sinks.py#L191-L205)). Los dos paran en la primera línea inválida sin distinguir la causa.
     - Hay que separar dos casos:
       - (a) **Última línea sin `\n`:** es una escritura interrumpida. Truncarla es lo correcto.
       - (b) **Línea completa inválida:** puede ser corrupción, manipulación o una clave equivocada. No se toca el fichero y se lanza una excepción.
     - Se descarta la cuarentena del esqueleto: añade una política de nombres y de limpieza que el operador decide mejor con la excepción delante.
     - El truncado actual hace `fsync` del directorio pero no del fichero ([sinks.py:63-64](../../../src/sfa/assiah/sinks.py#L63-L64)), así que el nuevo tamaño no es durable. Se añade el `fsync` del fichero.
  2. **Verificación.**
     - `\n` es el último byte de cada trama ([sinks.py:225](../../../src/sfa/assiah/sinks.py#L225)). Por eso un `write` interrumpido deja como mucho una última línea sin `\n`, y bloques de ceros tras el último `\n` también forman una última línea sin `\n`: los dos caen en el caso (a).
     - Sin bloqueos.
  3. **Implementación.**
     - Nueva `class WalIntegrityError(RuntimeError)` en `sinks.py`, exportada en `src/sfa/__init__.py` (`__all__`).
     - `_count_valid_prefix` y `_scan_valid_prefix` se sustituirán por un único `_scan_locked(self, collect: bool) -> tuple[int, int, str, list[list[str]]]`, que devuelve `(count, valid_offset, tail_hash, batches)`:
       - Una línea sin `\n` termina el recorrido.
       - Una línea completa que `_parse_frame` rechace lanzará `WalIntegrityError(f"Invalid WAL frame #{count + 1} at byte {valid_offset}; file left untouched.")`.
     - `__init__`: si `valid_offset < size` (a estas alturas solo puede ser una cola rota), hará `os.truncate`, `fsync` del fichero (`open("r+b")` + `os.fsync`) y `_fsync_directory`.
     - `recover_batches` llamará a `_scan_locked(collect=True)` y fijará `_lsn`, `_last_hash` y `_known_stat` (esto resuelve también el punto 21).
     - El *fallback* de `_read_tail_state` ([sinks.py:172](../../../src/sfa/assiah/sinks.py#L172)) llamará a `_scan_locked(collect=False)`.
  4. **Tests.**
     - Siguen igual [test_architecture.py:133](../../../tests/test_architecture.py#L133) y [:293](../../../tests/test_architecture.py#L293), porque sus colas no tienen `\n`.
     - Nuevo `test_p02_wrong_key_raises_and_preserves_file`: el escenario P2 espera la excepción y el tamaño intacto (249 → 249).
     - Nuevo `test_p02_corrupt_complete_line_raises`: se altera un byte del payload de la trama 2 de 3, la línea sigue completa, y se esperan la excepción y el fichero intacto.
     - **Aceptación:** `pytest tests/test_audit_2026_11_25.py -k p02` pasa, y `pytest` completo pasa.
  5. **Documentación.** README (garantía 3), `claude.md` (Layer 4) y whitepaper (párrafo 28): «On open, the WAL streams every frame verifying CRC32 and the hash chain. An incomplete last line (interrupted write) is truncated and fsynced together with its directory. Any complete invalid line stops the open with `WalIntegrityError` and leaves the file untouched for analysis.»
  - **Cierre.** Raíz verificada en tres bloques de `sinks.py`. Se cayó la cuarentena del esqueleto y apareció el `fsync` del fichero que faltaba. No queda nada abierto.
- **Estado:** AUDITADO

#### 3. Una escritura rota de otro proceso hace perder después una trama ya confirmada con `fsync`
- **Evidencia:** [sinks.py:221-227](../../../src/sfa/assiah/sinks.py#L221-L227) añade la trama nueva al final aunque `_read_tail_state` haya encontrado basura en la cola ([sinks.py:169-173](../../../src/sfa/assiah/sinks.py#L169-L173)): recalcula el LSN pero no trunca. Sonda P3: `materialize_batch(["two-fsynced"])` devuelve LSN 2 y, al reabrir, solo queda `['one']`.
- **Daño:** camino abierto en el escenario multi-escritor que el README anuncia («multi-writer LSN discovery»). Rompe la durabilidad, que es lo único que un WAL debe garantizar.
- **Sesgo:** optimista. Se devuelve un LSN confirmado que luego se pierde.
- **Falsación:** que P3 recupere `two-fsynced`.
- **Remedio (código):** si la cola no termina en `\n`, truncar hasta el último `\n` dentro del lock exclusivo **antes** de escribir.
- **Ampliación:**
  1. **Challenge.**
     - La raíz es el append de [sinks.py:226](../../../src/sfa/assiah/sinks.py#L226) después de un `_read_tail_state` que detecta la basura pero no la quita.
     - Todo escritor de SFA escribe bajo el `flock` exclusivo ([sinks.py:215](../../../src/sfa/assiah/sinks.py#L215)). Por tanto, una cola sin `\n` vista con el lock tomado es siempre la escritura de un proceso muerto, y truncarla es seguro.
     - Se conserva el O(1): el último `\n` se busca con la misma lectura hacia atrás por bloques de 4 KB que ya existe ([sinks.py:154-168](../../../src/sfa/assiah/sinks.py#L154-L168)).
  2. **Verificación.**
     - El truncado con el lock tomado no puede pisar una escritura viva de SFA.
     - Un proceso que escriba sin el lock queda fuera del modelo. Se documenta como restricción.
     - El hash de la última trama se adopta sin recorrer la cadena entera (`expected_prev_hash=None`); la verificación completa ocurre al abrir y en `recover_batches`. También se documenta.
     - Sin bloqueos.
  3. **Implementación.**
     - `_read_tail_state` calculará el offset donde termina la última línea completa. Si `size > fin`, hará `os.truncate(self._path, fin)` y `fsync` del fichero antes de devolver el LSN y el hash.
     - Si la última línea completa no parsea, llamará a `_scan_locked` (punto 2), que lanza `WalIntegrityError`.
     - Si tras truncar el fichero queda vacío, devolverá `(0, GENESIS_HASH)`.
  4. **Tests.**
     - Nuevo `test_p03_foreign_torn_tail_is_truncated_before_append`: el escenario P3 debe recuperar `["one", "two-fsynced"]` al reabrir.
     - Sigue pasando el multi-escritor de [test_final_audit.py:112-120](../../../tests/test_final_audit.py#L112-L120).
     - **Aceptación:** `pytest tests/test_audit_2026_11_25.py::test_p03_foreign_torn_tail_is_truncated_before_append` pasa.
  5. **Documentación.**
     - README (garantía 3): «Under the exclusive lock, an incomplete tail left by an interrupted writer is truncated before the next frame is appended. Every writer of a log file uses `WriteAheadLogSink`; the `.lock` file is cooperative. Appends trust the last frame's digest in O(1); full chain verification runs on open and in `recover_batches()`.»
     - Whitepaper, párrafo 27: el método se llama `_read_tail_state()` y se añade la misma frase.
  - **Cierre.** Raíz verificada en [sinks.py:221-227](../../../src/sfa/assiah/sinks.py#L221-L227) y [:154-173](../../../src/sfa/assiah/sinks.py#L154-L173). El remedio del esqueleto se confirma y se le añade el `fsync` y la confianza O(1) documentada. No queda nada abierto.
- **Estado:** AUDITADO

#### 4. Una truncación de la cola es indetectable (sin ancla)
- **Evidencia:** la cadena empieza en `GENESIS_HASH` ([sinks.py:22](../../../src/sfa/assiah/sinks.py#L22)) y nada guarda el último hash ni el último LSN fuera del propio fichero.
- **Daño:** camino abierto. Quien pueda escribir el fichero puede borrar las últimas *k* tramas sin que nadie lo note.
- **Sesgo:** optimista, por la palabra «tamper-evident».
- **Falsación:** que exista un mecanismo de ancla externa (último hash publicado o guardado en otro sitio).
- **Remedio (código y documentación):** exponer la cabeza del log para anclarla fuera, y documentar qué detecta cada modo.
- **Ampliación:**
  1. **Challenge.**
     - Hay dos huecos con la misma raíz, que es la falta de un secreto o de un ancla fuera del fichero:
       - (a) Sin `hmac_key`, la cadena es SHA-256 sin clave ([sinks.py:69-73](../../../src/sfa/assiah/sinks.py#L69-L73)). Quien pueda escribir el fichero recalcula la cadena entera: detecta corrupción accidental, no manipulación.
       - (b) Con clave, truncar la cola sigue sin detectarse.
     - Solo documentarlo no basta: para anclar la cabeza hoy habría que leer atributos privados. Lo mínimo que hace alcanzable la garantía es un método público `head()`.
  2. **Verificación.**
     - Con HMAC y la cabeza anclada fuera, tanto la manipulación como el truncado se detectan comparando `head()` tras abrir con el valor anclado.
     - Sin bloqueos.
  3. **Implementación.**
     - Nuevo método `def head(self) -> tuple[int, str]`. Con `_exclusive_file_lock` tomado, si `_known_stat` cambió, refresca con `_read_tail_state` (mismo patrón que [sinks.py:221-222](../../../src/sfa/assiah/sinks.py#L221-L222)). Devuelve `(self._lsn, self._last_hash)`.
  4. **Tests.**
     - Nuevo `test_p04_head_detects_tail_truncation`: tres tramas con clave; se ancla `head()`; se quita a mano la última línea completa; al reabrir, `head()` es distinto del anclado.
     - **Aceptación:** ese test pasa.
  5. **Documentación.** README (garantía 3 y tabla de amenazas), `claude.md` (Layer 4) y whitepaper (párrafo 25): «Each frame is chained with SHA-256 (detects accidental corruption) or, with `hmac_key`, HMAC-SHA256 (detects tampering by anyone without the key). Tail truncation is detected by anchoring `head()` outside the file and comparing it after opening.»
  - **Cierre.** Verificado en `sinks.py:69-73`. Se cayó el remedio «solo documentación» del esqueleto, que dejaba la garantía inalcanzable. Se añadió el caso sin clave. No queda nada abierto.
- **Estado:** AUDITADO

#### 5. En Windows, el modo texto convierte cada trama en inválida
- **Evidencia:** [sinks.py:226](../../../src/sfa/assiah/sinks.py#L226) abre el fichero con `open("a", encoding="utf-8")`, sin `newline=""`. En Windows eso escribe `\r\n`, y el `\r` queda dentro del payload y rompe el CRC. Sonda P11 (simulando CRLF en Linux) → **0 registros** recuperados, y por el punto 2 el fichero se trunca entero. Las ramas `win32` llevan `pragma: no cover` y no hay CI en Windows.
- **Daño:** camino abierto. El README anuncia `msvcrt.locking` como soporte multiplataforma.
- **Sesgo:** optimista.
- **Falsación:** ejecutar la suite en Windows con el WAL y obtener los registros.
- **Remedio (código):** escribir en binario. El README dirá en qué plataformas está verificado.
- **Ampliación:**
  1. **Challenge.**
     - Hay tres aperturas en modo texto: [sinks.py:226](../../../src/sfa/assiah/sinks.py#L226) (`materialize_batch`), [:241](../../../src/sfa/assiah/sinks.py#L241) (`flush_sync`) y [:262](../../../src/sfa/assiah/sinks.py#L262) (`os.fdopen(fd, "w", encoding="utf-8")` en `compact`).
     - El modo binario es la forma natural, porque el CRC ya se calcula sobre bytes UTF-8 ([sinks.py:213](../../../src/sfa/assiah/sinks.py#L213)).
     - Se descarta `newline=""`: deja el texto como intermediario sin ganar nada.
  2. **Verificación.**
     - En Linux, el modo texto no traduce `\n`, así que los bytes escritos no cambian y los WAL existentes siguen siendo legibles.
     - El efecto en Windows no se puede ejecutar aquí; queda en el registro §5.
     - Sin bloqueos: el cambio es correcto por la semántica del modo binario de Python, sin depender de la plataforma.
  3. **Implementación.**
     - `materialize_batch`: `open("ab")` + `fh.write(frame.encode("utf-8"))`.
     - `compact`: `os.fdopen(fd, "wb")` + `fh.write(line.encode("utf-8"))`.
     - `flush_sync`: `open("ab")`.
  4. **Tests.**
     - Nuevo `test_p05_wal_survives_windows_newline_translation`. Sustituye `io.open` por `_pyio.open` (la implementación en Python puro de la stdlib, que traduce `\n` a `os.linesep` en modo texto) y fija `os.linesep = "\r\n"`. Con eso emula en Linux la capa de E/S de Windows sin tocar lógica propia: escribe dos tramas, compacta y reabre, y exige recuperar todos los registros.
     - Con el modo texto actual el test falla (CRLF → `WalIntegrityError` o 0 registros); con el modo binario pasa.
     - **Aceptación:** `pytest tests/test_audit_2026_11_25.py -k p05` pasa, y `pytest` completo pasa.
  5. **Documentación.** README (bloque de verificación local) y `claude.md` §3: «The `fcntl` code paths are verified on Linux with Python 3.12 and 3.14. The `msvcrt` branches for Windows ship without test coverage.»
  - **Cierre.** Las tres aperturas se verificaron con `grep`. Se cayó la alternativa `newline=""`. Queda abierto, solo como afirmación sin verificar, el comportamiento en Windows.
- **Estado:** AUDITADO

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
  - Código: hacer `_encode_snapshot` **antes** de la I/O, en `dispatch_outcome`, `undo` y `redo`.
  - Documentación: el contrato pasa a llamarse «write-ahead commit en dos fases», y la compensación de `before_commit` corresponde a quien pasa `external_materialize`.
- **Ampliación:**
  1. **Challenge.** Hay dos raíces.
     - (a) La codificación ROTA, que es cálculo puro, se hace después de la I/O ([engine.py:397](../../../src/sfa/yetzirah/engine.py#L397)). Lo mismo pasa en `redo` ([engine.py:515-521](../../../src/sfa/yetzirah/engine.py#L515-L521)) y en `undo` ([engine.py:493-499](../../../src/sfa/yetzirah/engine.py#L493-L499)).
     - (b) No hay compensación cuando falla `external_materialize` después de `before_commit`.
     - Se descarta el *hook* `on_abort` del esqueleto: quien pasa `external_materialize` ya puede envolverlo y compensar, que es exactamente lo que hace `SwarmOrchestrator._materialize_candidate` ([reconciler.py:144-151](../../../src/sfa_ai/reconciler.py#L144-L151)). Un *hook* en el motor sería otra API para algo que ya se puede expresar.
     - El defecto que queda en (b) es el nombre: «Atomic 2PC» promete atomicidad entre participantes, y aquí no la hay.
  2. **Verificación.**
     - Con (a), un fallo ROTA se lanza antes de cualquier efecto externo.
     - Codificar `self._tiferet_state` antes de la I/O equivale a hacerlo después, porque con `_io_lock` tomado ningún otro mutador cambia el estado: `undo` y `redo` toman `_io_lock` ([engine.py:488](../../../src/sfa/yetzirah/engine.py#L488), [:510](../../../src/sfa/yetzirah/engine.py#L510)), y `abort_unmaterialized_commit` lo hará tras el punto 7.
     - **Dependencia:** el punto 7 se implementa antes que este.
     - Sin bloqueos.
  3. **Implementación.**
     - `dispatch_outcome`: dentro del bloque `with self._lock:` de [engine.py:370-388](../../../src/sfa/yetzirah/engine.py#L370-L388), tras calcular `committed`, se añadirá `snapshot = self._encode_snapshot(self._tiferet_state)`. La línea 397 pasará a ser `self._hod_history.append(snapshot)`.
     - `undo`: en el bloque de [engine.py:489-492](../../../src/sfa/yetzirah/engine.py#L489-L492) se calculará `redo_snapshot = self._encode_snapshot(self._tiferet_state)`, y la línea 499 añadirá ese valor.
     - `redo`: en el bloque de [engine.py:511-514](../../../src/sfa/yetzirah/engine.py#L511-L514) se calculará `hod_snapshot = self._encode_snapshot(self._tiferet_state)`, y la línea 521 añadirá ese valor.
  4. **Tests.**
     - Nuevo `test_p06_rota_violation_raises_before_side_effects`: el escenario P6 espera `ValueError`, `side == []` y `state == 0`.
     - Nuevo `test_p06_failed_materialization_leaves_state_unpublished`: el escenario P4 espera `state == 0`, `version == 0` y `before_commit` llamado una vez (fija el contrato documentado).
     - Siguen pasando [test_architecture.py:175](../../../tests/test_architecture.py#L175), [:189](../../../tests/test_architecture.py#L189) y [:310](../../../tests/test_architecture.py#L310).
     - **Aceptación:** `pytest tests/test_audit_2026_11_25.py -k p06` pasa, y `pytest` completo pasa.
  5. **Documentación.** Se cambia en README (garantía 1 y fila «Concurrency & Async» de la tabla de amenazas), `claude.md` (§1, invariante 4, y §2, Layer 3), el `abstract` de `CITATION.cff` y los párrafos 3, 8, 10 y 16 del whitepaper.
     - Texto: «**Write-ahead commit in two phases.** Phase 1 (under `_io_lock`): `before_commit` and `external_materialize` receive the validated candidate, whose Hod snapshot is already encoded and ROTA-verified. Phase 2 (under `_lock`): the state is published and the version incremented. Readers of `engine.state` only observe states whose Phase 1 completed. When `external_materialize` raises, the state is not published; the caller compensates `before_commit` effects by wrapping `external_materialize` (as `SwarmOrchestrator._materialize_candidate` does).»
     - Las expresiones «Atomic», «2PC» y «Two-Phase Commit» salen de esos textos.
  - **Cierre.** Las tres rutas (`dispatch`, `undo`, `redo`) se verificaron en `engine.py`. Se cayó `on_abort` del esqueleto, y apareció el mismo defecto en `undo` y `redo`. No queda nada abierto; la dependencia es el punto 7.
- **Estado:** AUDITADO

#### 7. `rollback_plan` pierde su efecto si hay un dispatch en curso: el plan revertido resucita
- **Evidencia:** `abort_unmaterialized_commit` modifica el estado solo bajo `_lock`, sin `_io_lock` ([engine.py:457](../../../src/sfa/yetzirah/engine.py#L457)). El dispatch concurrente comprobó la versión en la línea 372 y escribe en la 399 sin volver a comprobarla. Sonda P5: `rollback_plan(p1)` devuelve `True` y emite la compensación, pero `p1` **vuelve a estar** en `approved_plans`.
- **Daño:** **hoy**, cuando hay planes concurrentes con un sink lento (red). Se compensa externamente algo que el estado interno sigue dando por aprobado.
- **Sesgo:** optimista. El docstring dice «sin afectar commits concurrentes».
- **Falsación:** que P5 termine sin `p1`.
- **Remedio (código):** tomar `_io_lock` en `abort_unmaterialized_commit`.
- **Ampliación:**
  1. **Challenge.**
     - La raíz es que `abort_unmaterialized_commit` ([engine.py:451-485](../../../src/sfa/yetzirah/engine.py#L451-L485)) es el único mutador de estado que no toma `_io_lock`; `undo` y `redo` sí lo toman ([engine.py:488](../../../src/sfa/yetzirah/engine.py#L488), [:510](../../../src/sfa/yetzirah/engine.py#L510)).
     - Se descarta la alternativa del esqueleto (volver a comprobar la versión antes de la línea 397): llegaría tarde, con la I/O ya hecha sobre un estado obsoleto.
     - Medición C6: con el lock, el rollback espera a que termine la I/O, y luego `p1` queda fuera y `g2` dentro.
  2. **Verificación (orden de locks).**
     - `rollback_plan`: `_maljut_lock` ([reconciler.py:205](../../../src/sfa_ai/reconciler.py#L205)) → `_io_lock` (nuevo).
     - `dispatch`: `_io_lock` → `external_materialize` → `_materialize_candidate`, que no toma `_maljut_lock` ([reconciler.py:144-151](../../../src/sfa_ai/reconciler.py#L144-L151)).
     - `rollback`: `_maljut_lock` → `undo` (`_io_lock`) → `on_undo` → `_maljut_lock` (es un `RLock` del mismo hilo).
     - No hay ciclos. Sin bloqueos.
  3. **Implementación.**
     - El cuerpo de `abort_unmaterialized_commit` se envolverá en `with self._io_lock:`, por fuera del `with self._lock:` actual.
     - El docstring ([engine.py:456](../../../src/sfa/yetzirah/engine.py#L456)) dirá: «Se serializa con los commits en curso (`_io_lock`).»
  4. **Tests.**
     - Nuevo `test_p07_rollback_plan_during_inflight_commit_stays_rolled_back`: el escenario P5/C6 con `threading.Event` y timeouts de 5 s espera rollback `True`, `p1` ausente y `g2` presente.
     - **Aceptación:** ese test pasa, y también `pytest tests/test_architecture.py::test_swarm_sink_failure_with_compensate_sink_does_not_deadlock_or_corrupt_concurrent_commits`.
  5. **Documentación.** README, fila «Concurrency & Async»: «`rollback_plan(plan_id)` is serialized with in-flight commits and retracts the plan from the state and from Hod history.»
  - **Cierre.** Verificado con C6 en memoria y con el análisis del orden de locks. Se cayó la alternativa de volver a comprobar la versión. No queda nada abierto.
- **Estado:** AUDITADO

#### 8. Guevurá valida el candidato, pero lo que se publica es `on_commit(candidato)`
- **Evidencia:**
  - [engine.py:384-388](../../../src/sfa/yetzirah/engine.py#L384-L388) aplica `on_commit` después de la validación, y su salida no se valida.
  - `abort_unmaterialized_commit(reconcile_concurrent=…)` reescribe el estado y todo el historial sin pasar por Guevurá ([engine.py:468-478](../../../src/sfa/yetzirah/engine.py#L468-L478)).
- **Daño:** camino abierto. En el enjambre, `on_commit` solo añade el plan aprobado, que es inocuo. El enunciado formal «todo estado publicado satisface Guevurá» es falso en general.
- **Sesgo:** optimista, solo en la formulación.
- **Falsación:** un `on_commit` que viole el invariante y quede publicado.
- **Remedio (documentación):** documentar el invariante exacto.
- **Ampliación:**
  1. **Challenge.**
     - Volver a validar tras `on_commit` duplicaría el coste de Guevurá (análisis AST y SQL de cada plan) para vigilar un *hook* que el proyecto solo usa para añadir el plan aprobado (`_record_approved_plan`, [reconciler.py:60-67](../../../src/sfa_ai/reconciler.py#L60-L67)).
     - `reconcile_concurrent` solo lo usa `_retract_plan_by_id`, que únicamente retira planes.
     - El contrato documentado es la solución mínima y exacta. Sesgo optimista, solo en la formulación.
  2. **Verificación.** Los dos usos internos preservan el invariante por construcción. Sin bloqueos.
  3. **Implementación.** El docstring de `SephiroticEngine` ([engine.py:223](../../../src/sfa/yetzirah/engine.py#L223)) ganará la frase del apartado 5.
  4. **Tests.**
     - No hay comportamiento nuevo que probar.
     - **Aceptación:** `grep -n "must preserve the Guevura invariant" README.md claude.md src/sfa/yetzirah/engine.py` devuelve una línea en cada fichero.
  5. **Documentación.** README (garantía 1), `claude.md` (§1) y el docstring: «Guevura validates every candidate against its base state. `on_commit` and `reconcile_concurrent` receive already validated states and must preserve the Guevura invariant; in `SwarmOrchestrator` they only append or retract approved plans.»
  - **Cierre.** Los dos usos se verificaron en `reconciler.py`. Se cayó la opción de volver a validar. No queda nada abierto.
- **Estado:** AUDITADO

#### 9. `max_reconciliation_steps=0` se acepta y rechaza todo intent válido
- **Evidencia:** sin validación en [engine.py:249-252](../../../src/sfa/yetzirah/engine.py#L249-L252); el bucle de [engine.py:347](../../../src/sfa/yetzirah/engine.py#L347) no se ejecuta. Sonda P7 → `rejected`.
- **Daño:** camino abierto, por mala configuración.
- **Sesgo:** conservador (rechaza de más), así que la prioridad es baja.
- **Falsación:** que el constructor lance `ValueError` con 0.
- **Remedio (código):** `if max_reconciliation_steps < 1: raise ValueError`.
- **Ampliación:**
  1. **Challenge.**
     - La validación pertenece al constructor, junto a las otras dos ([engine.py:249-252](../../../src/sfa/yetzirah/engine.py#L249-L252)).
     - `SwarmOrchestrator` pasa `max_reflection_steps` al motor ([reconciler.py:107](../../../src/sfa_ai/reconciler.py#L107)), así que hereda la misma validación sin código propio.
  2. **Verificación.** Ningún test ni ejemplo usa 0. Sin bloqueos.
  3. **Implementación.** Tras [engine.py:252](../../../src/sfa/yetzirah/engine.py#L252): `if max_reconciliation_steps < 1: raise ValueError("max_reconciliation_steps debe ser mayor que cero.")`.
  4. **Tests.**
     - Nuevo `test_p09_zero_reconciliation_steps_is_rejected`: `pytest.raises(ValueError)`.
     - **Aceptación:** ese test pasa.
  5. **Documentación.** Whitepaper, párrafo 15: «… for at most K = max_reconciliation_steps ≥ 1 Guevura evaluations per CAS attempt, which bounds each dispatch to K × max_cas_retries evaluations.» (El acotamiento real es por intento CAS, [engine.py:339-347](../../../src/sfa/yetzirah/engine.py#L339-L347).)
  - **Cierre.** Verificado en `engine.py`. Al revisarlo apareció también que la cota «O(K)» del whitepaper es en realidad por intento CAS, y se corrige en el mismo texto. No queda nada abierto.
- **Estado:** AUDITADO

### Guardrails y sandbox (`sfa_ai`)

#### 10. `SqlReadOnlyGuard` se elude por al menos 7 vías con `allowed_tables={"users"}`
- **Evidencia:** sonda P9; todas las consultas dan **0 violaciones**:

  | Consulta | Dialecto | Por qué pasa |
  | :-- | :-- | :-- |
  | `WITH x AS (TABLE secrets) SELECT * FROM x` | PostgreSQL | `TABLE` no es `FROM`/`JOIN` ([guardrails.py:819-822](../../../src/sfa_ai/guardrails.py#L819-L822)) |
  | `SELECT * FROM (secrets CROSS JOIN users)` | PostgreSQL, **SQLite** | el segmento `FROM` acaba en `(` |
  | `SELECT * FROM users STRAIGHT_JOIN secrets` | MySQL | `\bJOIN` no casa dentro de `STRAIGHT_JOIN` |
  | `SELECT a FROM users #'⏎, secrets -- '` | MySQL | el lexer no trata `#` como comentario y toma `'…'` por un literal |
  | `SELECT * FROM otherschema.users` | todos | solo se compara el último componente ([guardrails.py:1080](../../../src/sfa_ai/guardrails.py#L1080)) |
  | `SELECT 1 --1 FROM secrets` (C2) | MySQL | el lexer trata `--1` como comentario; MySQL exige un espacio tras `--` y lo lee como `- -1` |
  | `SELECT * FROM (secrets)` (C2) | **SQLite** | igual que la segunda fila, sin `JOIN` |

  Control: `SELECT * FROM users, secrets` sí se bloquea. Sonda P9b: SQLite ejecuta la segunda consulta y devuelve `[('hunter2', 1)]`.
- **Daño:** **hoy**, filtración de tablas no autorizadas. El README presenta el guard como *allowlist* de tablas.
- **Sesgo:** optimista y de seguridad.
- **Falsación:** que cada vector produzca `FORBIDDEN_SQL_TABLE`.
- **Remedio:**
  - Código: extraer las tablas con una máquina de estados de la cláusula `FROM`, prohibir `TABLE`, rechazar `#` y el `--` sin espacio, y comparar el nombre cualificado completo.
  - Documentación, obligatoria aunque se arregle el código: es un **filtro léxico heurístico**, no un parser. La garantía de solo lectura la da el rol `READ ONLY` de la base de datos, y la tabla de amenazas debe ponerlo como requisito, no como «adaptador enterprise» opcional.
- **Ampliación:**
  1. **Challenge.**
     - La raíz es la extracción por segmentos de regex: `TABLE_CLAUSE_PATTERN` + `SQL_STOP_WORDS` ([guardrails.py:819-848](../../../src/sfa_ai/guardrails.py#L819-L848)) y `_extract_referenced_tables` ([guardrails.py:989-1004](../../../src/sfa_ai/guardrails.py#L989-L1004)). Solo modela «primer token tras `FROM`/`JOIN`».
     - Cada vía de la tabla es una posición de tabla que la regex no modela: paréntesis, `TABLE`, `X_JOIN` o una coma tras `ON`. A eso se suman dos ambigüedades del lexer (`#` y `--x`) y la comparación por el último componente.
     - Parchear regex por vía sería perseguir síntomas. La solución de raíz es una máquina de estados sobre tokens que sabe en qué posición se espera una tabla.
     - Se descarta tratar `#` como comentario: en PostgreSQL `#` es XOR, y el guard dejaría de ver texto que PG sí ejecuta, lo que invierte el ataque. Rechazarlo es la única opción que falla en cerrado.
     - SQLite ofrece, en la stdlib, una barrera robusta del lado de la ejecución: `sqlite3.Connection.set_authorizer`. Se documenta para quien ejecute en SQLite; no se añade código al paquete (YAGNI).
  2. **Verificación.**
     - Prototipo en memoria ([`01-sondas/proto_guards.py`](01-sondas/proto_guards.py)): bloquea los 10 vectores (los 7 de la tabla, una coma tras `ON`, una subconsulta en `WHERE` y el control), acepta las 7 consultas legítimas (`a, (b + 1)`, `extract(year FROM …)`, `trim(both ' ' FROM …)`, `LEFT JOIN … ON … GROUP BY`, CTE con `JOIN`, un comentario final y `'a#b--c'` dentro de un literal), y la suite sigue en 50/50.
     - Restricción que se documenta: `#` (incluidos los operadores JSON `#>` de PostgreSQL) y `--` sin espacio se rechazan.
     - Un filtro léxico no puede demostrarse completo frente a todos los dialectos. Por eso la garantía de solo lectura se documenta como responsabilidad de la base de datos. No es un bloqueo: es el reparto correcto de responsabilidades, declarado.
  3. **Implementación** (el prototipo es el parche).
     - `ALWAYS_FORBIDDEN_KEYWORDS` ([guardrails.py:802-805](../../../src/sfa_ai/guardrails.py#L802-L805)): se añade `TABLE` a la alternancia.
     - `_scrub_sql` ([guardrails.py:891-987](../../../src/sfa_ai/guardrails.py#L891-L987)), en el bucle principal y fuera de literales e identificadores:
       - `#` → `return None, None, "FORBIDDEN_HASH_TOKEN"`.
       - En la rama `--` ([guardrails.py:958](../../../src/sfa_ai/guardrails.py#L958)), si `i + 2 < n and not raw_query[i + 2].isspace()` → `return None, None, "FORBIDDEN_AMBIGUOUS_LINE_COMMENT"`.
     - `TABLE_CLAUSE_PATTERN` y `SQL_STOP_WORDS` se sustituyen por `TOKEN_PATTERN`, `FROM_MODIFIERS`, `CLAUSE_BREAKERS` y `FROM_ARG_FUNCTIONS`, con los mismos valores que el prototipo.
     - `_extract_referenced_tables` se reescribe en su cuerpo con la función `_extract` del prototipo: una pila de `[in_from, expecting_table, from_allowed]` por nivel de paréntesis.
     - `check_plan` ([guardrails.py:1078-1084](../../../src/sfa_ai/guardrails.py#L1078-L1084)) compara `tbl.lower()` completo contra `_allowed_tables`.
     - El docstring de la clase ([guardrails.py:797](../../../src/sfa_ai/guardrails.py#L797)) añade: «Filtro léxico de defensa en profundidad; la solo-lectura la garantiza la base de datos.»
  4. **Tests.**
     - Nuevo `test_p10_sql_guard_blocks_from_clause_bypasses`: los 10 vectores de `proto_vectors.py` dan `FORBIDDEN_*`.
     - Nuevo `test_p10_sql_guard_keeps_legitimate_queries`: las 7 consultas legítimas dan `[]`.
     - Nuevo `test_p10_sqlite_parenthesized_join_is_blocked`: se ejecuta `SELECT * FROM (secrets)` en SQLite como control de que el vector es real, y el guard lo bloquea.
     - Sigue pasando el resto de tests SQL de [test_architecture.py](../../../tests/test_architecture.py), [test_ai_swarm.py](../../../tests/test_ai_swarm.py) y [test_final_audit.py](../../../tests/test_final_audit.py).
     - **Aceptación:** `pytest tests/test_audit_2026_11_25.py -k p10` pasa, y `pytest` completo pasa.
  5. **Documentación.**
     - README (garantía 5 y fila «Database Boundary» de la tabla de amenazas), `claude.md` (§2, `guardrails.py`) y whitepaper (párrafos 34 y 39): «`SqlReadOnlyGuard` is a lexical defense-in-depth filter: it tracks table positions in `FROM`/`JOIN` clauses (including parenthesized joins and subqueries), compares fully qualified names against `allowed_tables`, and rejects `TABLE`, `#` and `--` without trailing whitespace. Read-only enforcement belongs to the database: a `READ ONLY` role with `statement_timeout` on PostgreSQL/MySQL, or `sqlite3.Connection.set_authorizer` on SQLite.»
     - En la tabla de amenazas, el rol de solo lectura pasa de la columna «Enterprise» a la columna «Standard» como requisito.
  - **Cierre.** Verificado con el prototipo, la suite y SQLite. Aparecieron 2 vías nuevas (C2) y una tercera estructural (coma tras `ON`). Se cayó la opción de tratar `#` como comentario. No queda nada abierto.
- **Estado:** AUDITADO

#### 11. `AstCodeSafetyGuard` deja pasar reservas de memoria arbitrarias vía formato de cadenas
- **Evidencia:** sonda P8: `"%999999999d" % 1` y `f"{1:>999999999}"` pasan con 0 violaciones; el operador `%` (`ast.Mod`) no se inspecciona. P8b: el sandbox reserva y devuelve 100 MB sin error. Además, un paso `python_exec` sin la clave `code` se valida como código vacío ([guardrails.py:239](../../../src/sfa_ai/guardrails.py#L239)).
- **Daño:** camino abierto. La cota real la pone `RLIMIT_AS`, y solo si se pudo aplicar (punto 12). El guard por sí solo no acota recursos.
- **Sesgo:** optimista.
- **Falsación:** que esas tres expresiones produzcan violaciones.
- **Remedio (código):** acotar el ancho y la precisión de formato (`%` y `format_spec`) a `MAX_STRING_LITERAL_LEN`, y rechazar un paso sin `code` de tipo `str`.
- **Ampliación:**
  1. **Challenge.**
     - La raíz es que el guard solo modela la reserva de memoria del operador `*` sobre secuencias ([guardrails.py:630-667](../../../src/sfa_ai/guardrails.py#L630-L667)). El formateo con ancho es otro operador que reserva memoria y no está modelado.
     - C3 descartó `strftime` como vector: con un ancho enorme devuelve `""`.
     - `str(step.arguments.get("code", ""))` ([guardrails.py:239](../../../src/sfa_ai/guardrails.py#L239)) toma la ausencia de `code` como un programa vacío. Es la regla 9: una ausencia leída como valor.
  2. **Verificación.**
     - Prototipo: bloquea `"%999999999d" % 1`, `f"{1:>999999999}"`, `f"{1:>{w}}"` y `fmt % 3` con `fmt` de tipo cadena; acepta `"%.2f" % x`, `f"{x:>10}"`, `10 % 3` y `n % 2`.
     - Suite: 50/50.
     - La cota efectiva de recursos sigue siendo el sandbox (punto 12). El guard rechaza patrones conocidos y se documenta así.
     - Sin bloqueos.
  3. **Implementación.**
     - En el bucle de `_inspect_ast` ([guardrails.py:564](../../../src/sfa_ai/guardrails.py#L564)) se añadirán dos ramas `elif` antes de `ast.Import`, copiadas de `_inspect` en `proto_guards.py`:
       - `BinOp(Mod)` con operando izquierdo de tipo cadena (`_is_sequence_expr`):
         - Si es un literal `str`, cada ancho o precisión de `%…` que sea `*` o mayor que `MAX_STRING_LITERAL_LEN` → `FORBIDDEN_FORMAT_WIDTH`.
         - Si no es literal → `FORBIDDEN_DYNAMIC_FORMAT_STRING`.
       - `FormattedValue` con `format_spec`:
         - Un `FormattedValue` anidado → `FORBIDDEN_DYNAMIC_FORMAT_SPEC`.
         - Un número mayor que la cota → `FORBIDDEN_FORMAT_WIDTH`.
     - `check_plan` ([guardrails.py:234-241](../../../src/sfa_ai/guardrails.py#L234-L241)): `raw = step.arguments.get("code")`; si `not isinstance(raw, str)`, añade `STEP[{idx}] MISSING_OR_NON_STRING_CODE` y pasa al siguiente paso.
  4. **Tests.**
     - Nuevo `test_p11_format_width_allocations_are_rejected`: los 4 casos que deben bloquearse.
     - Nuevo `test_p11_bounded_formatting_is_allowed`: los 4 casos legítimos.
     - Nuevo `test_p11_missing_code_is_rejected`.
     - **Aceptación:** `pytest tests/test_audit_2026_11_25.py -k p11` pasa, y `pytest` completo pasa.
  5. **Documentación.** README (garantía 5), `claude.md` (§2, `AstCodeSafetyGuard`) y whitepaper (párrafo 33): «Formatting widths and precisions (`%` operator and f-string format specs) are bounded by `MAX_STRING_LITERAL_LEN`. The AST guard rejects known allocation patterns; the effective resource bound is the sandbox's RLIMIT set.»
  - **Cierre.** Verificado con el prototipo y la suite. Se cayó el vector `strftime` (C3). Apareció el caso dinámico `fmt % x`. No queda nada abierto.
  - **Implementación (challenge):** la regex del prototipo no contemplaba la clave de mapeo, y `"%(a)999999999d" % {"a": 1}` habría pasado. La regex final es `PERCENT_SPEC_PATTERN = %(?:\([^)]*\))?[-+ #0]*(\*|\d+)?(?:\.(\*|\d+))?`, y el caso forma parte de `test_p11_format_width_allocations_are_rejected`.
- **Estado:** AUDITADO

#### 12. Sandbox: límites que fallan en silencio, una «purga de `sys.modules`» que no existe y un solo límite de memoria
- **Evidencia:**
  - `strict_rlimits=False` por defecto ([sandbox.py:25](../../../src/sfa_ai/sandbox.py#L25)). Sonda P10: con un `RLIMIT_CPU` imposible, el código se ejecuta igual y devuelve `success=True` sin avisar. Con `strict=True` se obtiene el código de salida 125 (P10b), que es lo correcto.
  - `grep sys.modules src/sfa_ai/sandbox.py` → nada. README:138, `claude.md`:21 y el whitepaper afirman «purged `sys.modules`».
  - [sandbox.py:49-52](../../../src/sfa_ai/sandbox.py#L49-L52) aplica **el primero** de `AS`/`DATA`/`RSS` que funciona (`break`), no los tres. `RLIMIT_RSS` no tiene efecto en Linux.
  - No hay red ni sistema de ficheros aislados. Si se elude el guard AST, el proceso hijo puede leer cualquier fichero del usuario.
- **Daño:** **hoy**, en la documentación. Camino abierto en ejecución (macOS, contenedores donde `setrlimit` falla).
- **Sesgo:** optimista y de seguridad.
- **Falsación:** que el código contenga una purga de `sys.modules`, o que P10 devuelva `success=False`.
- **Remedio:** `strict_rlimits=True` por defecto, avisar en `stderr` cuando no es estricto, quitar «purged `sys.modules`» de la documentación y describir con exactitud el límite de memoria.
- **Ampliación:**
  1. **Challenge.**
     - (a) Un límite de seguridad debe fallar en cerrado por defecto. C4 confirma que en Linux, con `strict_rlimits=True`, el test existente sigue dando `13`.
     - (b) Se descarta implementar la purga de `sys.modules`, porque no aporta nada: el código ejecutado recibe unos *builtins* sin otro `__import__` que el filtro de lista blanca (el `sb['__import__'] = si` del runner, [sandbox.py:59-60](../../../src/sfa_ai/sandbox.py#L59-L60)), y `sys` no está en esa lista. El defecto es solo documental.
     - (c) Aplicar el primer límite de memoria que funcione es correcto (`RLIMIT_AS` es el más fuerte en Linux). El defecto es describirlo como si fueran tres.
     - (d) En modo no estricto, el silencio es el defecto (regla 9).
  2. **Verificación.**
     - En plataformas sin `RLIMIT_AS`, como macOS, el modo por defecto devolverá 125. Es la conducta correcta, y quien quiera ejecutar ahí desactiva el modo estricto de forma explícita y documentada.
     - Sin bloqueos.
  3. **Implementación.**
     - [sandbox.py:25](../../../src/sfa_ai/sandbox.py#L25): `strict_rlimits: bool = True`.
     - En el runner, la línea [sandbox.py:53](../../../src/sfa_ai/sandbox.py#L53) se sustituye por:
       `"if errs or not mem_ok:\n    if strict: sys.exit(125)\n    sys.stderr.write('SFA_RLIMIT_NOT_APPLIED: ' + '; '.join(errs or ['memory']) + '\\n')\n"`
  4. **Tests.**
     - [test_final_audit.py:101](../../../tests/test_final_audit.py#L101) sigue pasando (C4).
     - Nuevo `test_p12_unapplicable_rlimit_fails_closed_by_default`: `cpu_seconds=-5` → `returncode == 125`.
     - Nuevo `test_p12_non_strict_reports_unapplied_limits`: con `strict_rlimits=False` → `success is True` y `"SFA_RLIMIT_NOT_APPLIED"` en `stderr`.
     - **Aceptación:** `pytest tests/test_audit_2026_11_25.py -k p12` pasa, y `grep -rn "sys.modules" README.md claude.md` no devuelve nada.
  5. **Documentación.** README (garantía 5 y fila «Execution Sandbox»), `claude.md` (§2, `sandbox.py`) y whitepaper (párrafo 35): «`SubprocessPythonSandbox` runs AST-approved code in `python -I -S` with `env={}`, restricted builtins and an allowlist import hook, `RLIMIT_CPU`, `RLIMIT_FSIZE=0` and one memory limit (`RLIMIT_AS`, or `RLIMIT_DATA` where `AS` is unavailable). With `strict_rlimits=True` (default) any limit that cannot be applied stops execution with exit code 125; with `False` it runs and reports `SFA_RLIMIT_NOT_APPLIED` on stderr. Network and filesystem-read isolation come from the deployment layer (microVM, gVisor or network-isolated container).»
  - **Cierre.** Verificado con C4, P10 y P10b, y con el runner de `sandbox.py`. Se cayó la opción de implementar la purga. No queda nada abierto.
  - **Implementación (ronda 2):** el disparador `cpu_seconds=-5` de los tests solo falla en 3.14; en 3.12, `setrlimit(RLIMIT_CPU, (-5, -5))` no lanza error. Los dos tests `test_p12_*` ejecutan ahora el sandbox real en un subproceso que baja su `RLIMIT_CPU` duro a 100 s y pide 200 s, un caso que falla en cualquier versión. Resultado: 101/101 en 3.14.5 y 3.12.3. El cambio de código de producción del P12 no varía. Lo descubierto abre el P23.
- **Estado:** AUDITADO

#### 13. `execute_with_observation` devuelve `True` aunque agote los turnos sin `FINAL`
- **Evidencia:** [reconciler.py:201](../../../src/sfa_ai/reconciler.py#L201).
- **Daño:** camino abierto. El llamante confunde «se acabó el presupuesto» con «convergió».
- **Sesgo:** optimista.
- **Falsación:** que una ejecución sin `FINAL` devuelva `False`.
- **Remedio (código):** devolver `False` al agotar los turnos.
- **Ampliación:**
  1. **Challenge.**
     - Se descarta el estado de tres valores: cambia el tipo de retorno y obliga a tocar a cada llamante para distinguir algo que la tupla de observaciones ya permite inspeccionar.
     - El único llamante es [test_architecture.py:776](../../../tests/test_architecture.py#L776), que converge con `FINAL` en el turno 2, así que no le afecta.
  2. **Verificación.** Sin bloqueos.
  3. **Implementación.**
     - [reconciler.py:201](../../../src/sfa_ai/reconciler.py#L201): `return False, tuple(observations)`.
     - El docstring ([reconciler.py:176](../../../src/sfa_ai/reconciler.py#L176)) añade: «Devuelve True solo cuando un paso único marca `FINAL`.»
  4. **Tests.**
     - Nuevo `test_p13_exhausted_observation_loop_returns_false`: un planner que nunca marca `FINAL`, con `max_observation_turns=2` → `(False, obs)` con `len(obs) == 2`.
     - **Aceptación:** ese test pasa y [test_architecture.py:743](../../../tests/test_architecture.py#L743) sigue pasando.
  5. **Documentación.** `claude.md` (§2, `reconciler.py`): «bounded ReAct `execute_with_observation()` (returns `True` only when a step converges with `FINAL`)».
  - **Cierre.** Verificado con `grep` que solo hay un llamante. Se cayó la opción de tres valores. No queda nada abierto.
- **Estado:** AUDITADO

### Memoria compartida y rendimiento

#### 14. `ZeroGCBuffer(create=False)` en otro proceso destruye el segmento del creador
- **Evidencia:** sonda de adjunción entre procesos. El consumidor (un subproceso) se adjunta, escribe, hace `close()` y termina. Su `resource_tracker` ejecuta `unlink` del segmento («leaked shared_memory objects… `/psm_…`»), y el creador ya no puede volver a adjuntarse (`False`). En Python ≥ 3.13, `SharedMemory(track=False)` evita el problema; en 3.12 no hay parámetro.
- **Daño:** **hoy**, en todo uso IPC real entre procesos, que es justo la razón de usar `SharedMemory`. El test `test_zerogc_ipc_attach_create_false…` se adjunta **en el mismo proceso**, por lo que no lo detecta.
- **Sesgo:** optimista. «IPC-synchronized», «create=True/False».
- **Falsación:** que, tras terminar el consumidor, el segmento siga adjuntable.
- **Remedio (código):** pasar `track=False` cuando `not create` en ≥ 3.13; en 3.12, `resource_tracker.unregister`. Añadir un test con `subprocess`.
- **Ampliación:**
  1. **Challenge.**
     - La raíz es que CPython registra también la adjunción (`create=False`) en el `resource_tracker` del proceso consumidor, y ese tracker hace `unlink` del segmento al terminar.
     - En ≥ 3.13 la solución nativa es `track=False`. En 3.12 hay que llamar a `resource_tracker.unregister`.
     - Typeshed declara `track` solo bajo `sys.version_info >= (3, 13)` (`mypy/typeshed/stdlib/multiprocessing/shared_memory.pyi`, líneas 13 y 15) y no declara `_name`. Por eso, en 3.12, el nombre se forma como `"/" + name` (la forma registrada en POSIX), que es lo que prueba `ipc_fix.py`.
     - Con `python_version = "3.12"`, mypy considera inalcanzable la rama de 3.13 y no la comprueba.
  2. **Verificación.**
     - C7: segmento vivo y `buf[0]=42`, tanto en 3.14.5 como en 3.12.3.
     - En Windows no hay tracker de memoria compartida, por eso la rama de 3.12 está limitada a `os.name == "posix"`.
     - Sin bloqueos.
  3. **Implementación.** [engine.py:82](../../../src/sfa/yetzirah/engine.py#L82) se sustituye por:
     ```python
     if sys.version_info >= (3, 13):
         self._shm = SharedMemory(create=create, size=byte_size, name=name, track=create)
     else:
         self._shm = SharedMemory(create=create, size=byte_size, name=name)
         if not create and os.name == "posix":
             from multiprocessing import resource_tracker
             resource_tracker.unregister(f"/{self._shm.name}", "shared_memory")
     ```
     Así `import os` ([engine.py:6](../../../src/sfa/yetzirah/engine.py#L6)) pasa a usarse, lo que también resuelve el F401 del punto 19.
  4. **Tests.**
     - Nuevo `test_p14_ipc_consumer_process_does_not_unlink_segment`: el creador escribe; un `subprocess` con `sys.executable` y `PYTHONPATH=src` se adjunta con `ZeroGCBuffer(create=False)`, lee, cierra y termina; el creador vuelve a adjuntarse por nombre.
     - **Aceptación:** `pytest tests/test_audit_2026_11_25.py -k p14` pasa en 3.14, y también con `uv run --no-project --python /usr/bin/python3.12 --with pytest -- python -m pytest tests/test_audit_2026_11_25.py -k p14` (con `PYTHONPATH=src:.`).
  5. **Documentación.** README (garantía 4 y fila «Shared Memory IPC»), `claude.md` (Layer 3) y whitepaper (párrafo 22): «Consumer processes attach with `create=False` without registering the segment in their `resource_tracker`; the segment lifecycle (unlink) belongs to the creator.»
  - **Cierre.** Verificado con C7 en las dos versiones y con el stub de typeshed. El remedio del esqueleto se confirma. No queda nada abierto.
- **Estado:** AUDITADO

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
- **Ampliación:**
  1. **Challenge.**
     - Lo que `ZeroGCBuffer` aporta de verdad es (1) estado numérico compartido entre procesos (una vez hecho el punto 14) y (2) actualizar ese estado en sitio sin crear objetos de estado.
     - No aporta velocidad frente a estructuras mutables en el heap: una `list` es 3,2× más rápida y `array('d')` empata. El benchmark honesto compara con esas líneas base y publica medianas.
     - La raíz del coste de `ipc_lock` es abrir el fichero de lock en cada llamada ([engine.py:101](../../../src/sfa/yetzirah/engine.py#L101)). Con el descriptor abierto una sola vez, el coste pasa de 19,90 a 1,73 µs (C5).
     - El fichero `.lock` que queda en `/tmp` (P13b) se resuelve haciendo que el creador lo borre en `close()`.
  2. **Verificación.**
     - Que el creador borre el lock es seguro: los procesos ya adjuntos siguen bloqueando el mismo inodo a través de su descriptor abierto. Un consumidor nuevo no puede adjuntarse, porque el creador hace `unlink` del segmento en el mismo `close()` ([engine.py:218](../../../src/sfa/yetzirah/engine.py#L218)), y la apertura del lock ocurre después de adjuntarse ([engine.py:82](../../../src/sfa/yetzirah/engine.py#L82) → [:96](../../../src/sfa/yetzirah/engine.py#L96)).
     - Restricción que se documenta: el `close()` del creador cierra el ciclo de vida, y los consumidores terminan antes.
     - Sin bloqueos.
  3. **Implementación.**
     - `ZeroGCBuffer.__init__`: `self._ipc_lock_fh = self._ipc_lock_path.open("a+b")` justo después de [engine.py:96](../../../src/sfa/yetzirah/engine.py#L96).
     - `ipc_lock` usará `self._ipc_lock_fh`, sin abrir el fichero.
     - `close()` cerrará el descriptor y, si `self._owns_segment`, hará `self._ipc_lock_path.unlink(missing_ok=True)`.
     - `_cleanup_shm` recibirá también el descriptor y la ruta, para que el *finalizer* haga lo mismo.
     - Benchmark ([bench_zero_gc.py](../../../benchmarks/bench_zero_gc.py)):
       - Nuevo `_measure_mutable_list(levels, iterations)` con `[[energy, velocity], …]`.
       - `run_benchmark(levels, iterations, repeats=5)` devolverá la mediana de `repeats` ejecuciones para cada *throughput*.
       - `BenchmarkReport` gana `list_ticks_per_sec` y `repeats`, y `main()` los imprime.
  4. **Tests.**
     - [test_benchmarks.py](../../../tests/test_benchmarks.py) añade `assert report.list_ticks_per_sec > 0` y `assert report.repeats >= 1`.
     - Nuevo `test_p15_owner_close_removes_ipc_lock_file`.
     - No se añaden aserciones de rendimiento (serían inestables).
     - **Aceptación:** `pytest tests/test_benchmarks.py tests/test_audit_2026_11_25.py -k "benchmark or p15"` pasa, y `python benchmarks/bench_zero_gc.py` imprime la mediana de N=5 para las tres variantes.
  5. **Documentación.**
     - El *badge* del README pasa a «Memory: Zero-Alloc Hot Loop», sin la cifra de speedup.
     - README (garantía 4 y sección «Benchmarks») y whitepaper (párrafo 23), con las cifras que imprima el benchmark nuevo: «`ZeroGCBuffer` keeps numeric state in one contiguous `SharedMemory` segment shared across processes and updates it in place: `tracemalloc` measures 0 net bytes in the hot loop. Against immutable snapshots (frozen dataclasses rebuilt every tick) it runs ≈N× faster (median of 5 runs); within a single process a heap `array('d')` performs the same and a mutable `list` is faster, so the buffer's value is zero-copy sharing across processes. `ipc_lock()` adds ≈2 µs per critical section.»
  - **Cierre.** Verificado con `bench_fair.out` (las tres líneas base) y C5. Apareció la optimización del descriptor cacheado junto con la limpieza del lock. Las cifras finales del README las fijará la ejecución del benchmark nuevo durante la implementación. No queda nada abierto.
  - **Implementación (challenge):**
    - Con un descriptor compartido, `flock` deja de excluir hilos del mismo proceso, porque el bloqueo es por descripción de fichero abierta. Se añadió un `threading.Lock` por buffer, fijado por `test_p15_ipc_lock_serializes_threads_sharing_a_buffer`.
    - Coste medido con el código final: 3,9 µs por sección crítica, frente a los ≈2 µs previstos (por el *context manager* y el lock de hilos). La documentación usa la cifra medida.
    - Benchmark (mediana de 5): `SharedMemory` 220 901, dataclasses inmutables 39 184 (5,64×) y `list` 746 721 ticks/s.
- **Estado:** AUDITADO

### Fundamento formal (topología y ROTA)

#### 16. La topología de «22 canales» no tiene semántica en ejecución
- **Evidencia:**
  - `CANONICAL_ROTA_PAIRS` solo se lee en `validate_topology_axioms` ([axioms.py:38-59](../../../src/sfa/atziluth/axioms.py#L38-L59)).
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
- **Ampliación:**
  1. **Challenge.** Se midió, sobre el fuente, qué flujos de datos ejecuta realmente el motor:
     - Keter → Jojmá → Biná: [engine.py:315-317](../../../src/sfa/yetzirah/engine.py#L315-L317).
     - Biná → Jésed (el intent) y **Tiféret → Jésed** (el `base_state`): [engine.py:341-344](../../../src/sfa/yetzirah/engine.py#L341-L344).
     - Jésed → Guevurá y Tiféret → Guevurá: [engine.py:348](../../../src/sfa/yetzirah/engine.py#L348).
     - Guevurá → Tiféret: [:399](../../../src/sfa/yetzirah/engine.py#L399).
     - Tiféret → Nétsaj: [:321](../../../src/sfa/yetzirah/engine.py#L321).
     - Tiféret → Yesod: [:323](../../../src/sfa/yetzirah/engine.py#L323).
     - Tiféret ↔ Hod: [:397](../../../src/sfa/yetzirah/engine.py#L397), [:492-500](../../../src/sfa/yetzirah/engine.py#L492-L500).
     - Hod → Yesod en `undo`: [:502-506](../../../src/sfa/yetzirah/engine.py#L502-L506).
     - Yesod → Maljut: [:328](../../../src/sfa/yetzirah/engine.py#L328).

     Comparado con `CANONICAL_ROTA_PAIRS`: el flujo **Tiféret → Jésed** no es un par canónico, y el par 4 (**Biná–Guevurá**) no tiene ningún flujo. El grafo y el motor coinciden en 10 de 11 aristas, pero no son el mismo objeto.
  2. **Verificación.**
     - La opción (b) exige cambiar el grafo canónico: sustituir Biná–Guevurá por Tiféret–Jésed. Esa decisión toca el canon del modelo y es del usuario.
     - La comprobación de aristas distintas es independiente de esa decisión y se hace en cualquier caso.
     - `BLOQUEO:` elegir entre (a) **documentar la topología como mapa conceptual** y (b) **convertirla en contrato verificado**: sustituir el par 4 por Tiféret–Jésed y añadir un test que instrumente las 9 etapas del motor y compare los flujos observados con `CANONICAL_ROTA_PAIRS`. Recomendación: **(a)**, porque conserva el canon y cuenta exactamente lo que el código hace. Se resuelve con la decisión del usuario.
  3. **Implementación.**
     - En cualquier caso: en `validate_topology_axioms` ([axioms.py:38-59](../../../src/sfa/atziluth/axioms.py#L38-L59)), tras el bucle, se añadirá `if len({frozenset((o, d)) for _, o, d in CANONICAL_ROTA_PAIRS}) != ROTA_INVERSE_PAIRS: return False`.
     - Si (a): solo cambios de documentación (apartado 5).
     - Si (b): se reemplaza `(4, BINA, GUEVURA)` por `(4, TIFERET, JESED)`, y se crea `test_p16_engine_dataflow_matches_canonical_pairs`, que registra con *hooks* el orden de llamadas de un `dispatch` + `undo` y compara el conjunto de flujos observados con el de pares canónicos.
  4. **Tests.**
     - Nuevo `test_p16_duplicate_edge_fails_topology_validation` (sonda P12, con `monkeypatch` de `CANONICAL_ROTA_PAIRS`) → `False`.
     - **Aceptación:** ese test pasa. Si se elige (b), también `test_p16_engine_dataflow_matches_canonical_pairs`.
  5. **Documentación** (opción a). README (sección «Flow Topology» y garantía 2), `claude.md` (§1, invariante 2) y whitepaper (párrafos 3 y 6): «The 10 nodes name the stages of `SephiroticEngine`'s pipeline. The 11 canonical pairs (11 undirected edges, i.e. 22 directed arcs) form the conceptual flow map, validated structurally by `validate_topology_axioms()`: contiguous indices 0..9, distinct edges and BFS connectivity. The engine runs a fixed pipeline of optional stage hooks; the topology documents that flow without constraining execution.»
  - **Cierre.** Los flujos se verificaron sobre `engine.py` línea a línea. Apareció la discrepancia concreta (Tiféret→Jésed frente a Biná–Guevurá) que da contenido a la decisión.
  - **Decisión del usuario (2026-11-25):** opción **(a)**. Requisito añadido: la documentación describe el flujo con el mismo recorrido que el Tzimtzum del Árbol, **en los dos sentidos**:
    - Descendente (*Or Yashar*): 0 → 9.
    - Ascendente (*Or Chozer*): los canales de retorno.
  - **Challenge del requisito** (sonda [`01-sondas/flujo.py`](01-sondas/flujo.py) → [`flujo.out`](01-sondas/flujo.out)):
    - Descenso medido: `KETER(0) → JOJMA(1) → BINA(2) → JESED(3) → GUEVURA(4) → TIFERET(5) → HOD(7) → NETSAJ(6) → YESOD(8) → MALJUT(9)`. Hod se registra antes que Nétsaj, en contra del orden de índices de `SephirotNode` ([axioms.py:17-18](../../../src/sfa/atziluth/axioms.py#L17-L18)).
    - Ascenso medido:
      - Guevurá → Daát/Shin → Jésed en cada rechazo (`RECHAZO+SHIN`).
      - Hod → Tiféret y Hod → Yesod en `undo` (`state = 2`, `yesod = 2`).
      - Maljut → Keter en `execute_with_observation`: las observaciones vuelven como intent nuevo, [reconciler.py:180-184](../../../src/sfa_ai/reconciler.py#L180-L184).
    - El descenso solo se puede documentar como 0 → 9 si el motor registra Hod después de Nétsaj. Eso abre el **P22**, que lo resuelve en esta misma ejecución y del que depende este punto.
  - **Implementación (a):** la comprobación de aristas distintas y los textos del apartado 5, ampliados con los dos sentidos:
    - «**Descending flow (Or Yashar).** Every dispatch walks the tree from 0 to 9: Keter (0) dispatches the intent, Jojma (1) ingests it and Bina (2) parses it, inside the Daat bus; Jesed (3) proposes the candidate and Guevura (4) validates it; Tiferet (5) prepares the ROTA-verified Hod snapshot, materializes and publishes the state; then Netsaj (6) runs the post-commit hook, Hod (7) records the previous state in the audit history, Yesod (8) projects the view and Maljut (9) delivers it.»
    - «**Ascending flow (Or Chozer).** Returns travel back along canonical pairs: Guevura (4) returns its errors through Daat/Shin to Jesed (3) until the candidate is valid or the K budget ends; on `undo()` Hod (7) restores Tiferet (5) and re-projects Yesod (8). Maljut (9) closes the circle back to Keter (0) when `execute_with_observation()` feeds tool observations into the next intent, and compensation sinks undo the external effects of a plan.»
    - **Corrección en la implementación:** la redacción prevista decía que *todo* retorno recorre un par canónico, pero Maljut–Keter no está en `CANONICAL_ROTA_PAIRS`. El texto final distingue los retornos por pares canónicos (4→3, 7→5, 7→8, comprobados contra los datos en `test_p16_ascending_flow_returns_along_canonical_pairs`) del cierre del círculo 9→0.
  - **Tests (a):** además de `test_p16_duplicate_edge_fails_topology_validation`:
    - `test_p16_descending_flow_follows_tree_order`: instrumenta los 9 *hooks* y el historial; el orden observado de etapas es `0,1,2,3,4,5,6,7,8,9`. Hod cuenta en el momento en que crece `_hod_history`.
    - `test_p16_ascending_flow_returns_along_canonical_pairs`: Shin entre dos evaluaciones de Guevurá, y `undo` que restaura Tiféret y Yesod.
    - **Aceptación:** `pytest tests/test_audit_2026_11_25.py -k p16` pasa.
- **Estado:** AUDITADO

#### 17. «Left-inverse and idempotency» sobre muestras no es una prueba, y lo que se llama idempotencia no lo es
- **Evidencia:** `verify_rota_roundtrip` comprueba `b(f(x)) = x` y `f(b(f(x))) = f(x)` ([contracts.py:23-26](../../../src/sfa/briah/contracts.py#L23-L26)).
  - La segunda condición se deduce de la primera si `f` es una función determinista; no es idempotencia. Idempotencia sería `f∘f = f`, y ni siquiera tiene tipo, porque `f: I → O`.
  - Comprobar sobre una lista de muestras no demuestra ∀x.
  - `verify_rota_laws` no tiene ningún test.
- **Daño:** **hoy**, en la terminología. La garantía real (punto 3 de «Lo que sí está probado»: cada snapshot guardado se decodifica exactamente) sí es sólida.
- **Sesgo:** optimista, solo en la redacción.
- **Falsación:** —
- **Remedio (documentación):** escribir «inverso por la izquierda verificado en tiempo de ejecución para cada snapshot almacenado, y por muestreo con `verify_rota_laws`». Quitar «idempotency». Añadir un test de `verify_rota_laws` con un codec que falle.
- **Ampliación:**
  1. **Challenge.**
     - La segunda conjunción, `f(b(f(x))) == f(x)`, no es redundante en la práctica: detecta un `forward` no determinista en la muestra (por ejemplo, uno que incluya un contador o una marca de tiempo).
     - Su nombre correcto es «estabilidad de `forward`». El código se queda como está; cambian el nombre y la documentación.
  2. **Verificación.** Sin bloqueos.
  3. **Implementación.** Docstring de `verify_rota_roundtrip` ([contracts.py:23](../../../src/sfa/briah/contracts.py#L23)): «Checks `backward(forward(x)) == x` (left inverse) and `forward(backward(forward(x))) == forward(x)` (forward stability) for one sample.»
  4. **Tests.**
     - Nuevo `test_p17_verify_rota_laws_detects_broken_and_unstable_codecs`: un codec con `backward` desplazado en uno → `False`; un codec cuyo `forward` añade un contador → `False`; un codec correcto → `True`.
     - **Aceptación:** ese test pasa.
  5. **Documentación.** README (garantía 2), `claude.md` (Layer 2) y whitepaper (párrafo 7): «… algebraic verifiers `verify_rota_roundtrip` / `verify_rota_laws` (left inverse and forward stability over sample sets). At runtime (`verify_rota=True`) every Hod snapshot is checked to decode back to the exact state before any side effect runs.» La palabra «idempotency» sale de los tres documentos.
  - **Cierre.** Verificado en `contracts.py:23-26`. Se matizó el esqueleto: la segunda conjunción tiene valor y se conserva. No queda nada abierto.
- **Estado:** AUDITADO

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
- **Remedio (documentación):** corregir los dos `\n`, escapar los `\|`, retirar los recuentos volátiles (LOC, ficheros, tests) y describir el gate por su comando.
- **Ampliación:**
  1. **Challenge.**
     - La raíz de los bloques rotos es que un `\n` escapado se convirtió en un salto de línea real. El `PKG-INFO` generado a partir de una versión anterior del README conserva `JSON_PAYLOAD\n` intacto (`src/sephirotic_flow_architecture.egg-info/PKG-INFO:35`).
     - Actualizar los recuentos (LOC, ficheros, tests) solo los vuelve a dejar desfasados en el siguiente cambio. La documentación los sustituye por el comando que verifica.
     - El whitepaper tiene 41 párrafos y cada uno es un único `<w:t>` (medido), así que se puede editar quirúrgicamente sustituyendo el texto exacto de cada párrafo en `word/document.xml`.
     - Durante el challenge apareció otra discrepancia del whitepaper: el párrafo 27 nombra `_read_last_lsn_from_tail()`, que no existe; el método es `_read_tail_state()` ([sinks.py:148](../../../src/sfa/assiah/sinks.py#L148)).
  2. **Verificación.**
     - Reescribir el ZIP copiando byte a byte todas las demás entradas preserva estilos y metadatos.
     - Sin bloqueos.
  3. **Implementación.**
     - README:
       - Línea 21: `` `LSN|CRC32|CHAIN_HASH|JSON_PAYLOAD\n` `` en una sola línea.
       - Líneas 124-125: `"import math\nprint(math.gcd(48, 18))"`.
       - Línea 140: `` `LSN\|CRC32\|SHA256_CHAIN\|JSON` ``.
       - Línea 9: se retira «(~2,650 LOC across `src/` on the Python standard library)».
       - Árbol de estructura: `tests/ # Test & red-team audit suite` y nueva línea `docs/audits/ # Dated audit reports and reproducible probes`.
       - Bloque de verificación: «Strict static type checking, lint and full test suite» con el comando del punto 19.
     - Whitepaper: un script de un solo uso (que no se commitea) abre el `.docx` con `zipfile`, sustituye en `word/document.xml` el texto exacto de los párrafos que indican los puntos 1-6, 9-12, 14-17 y este mismo, y copia el resto de entradas sin cambios.
     - Párrafo 5: «Compliance is enforced by the test suite via AST import inspection (`tests/test_architecture.py`).»
     - Párrafo 27: `_read_tail_state()`.
  4. **Tests.**
     - **Aceptación:**
       - `python -c "import re,ast;[ast.parse(b) for b in re.findall(r'\`\`\`python\n(.*?)\`\`\`', open('README.md').read(), re.S)]"` termina sin error.
       - `grep -cE "37 files|2,650 LOC" README.md` → `0`.
       - Al extraer el texto del `.docx`, no contiene `enforced automatically in CI`, `_read_last_lsn_from_tail`, `purged sys.modules`, `2PC` ni `idempotency`.
  5. **Documentación.** Es el propio punto. Los textos de cada párrafo del whitepaper son los de los puntos 1-6, 9-12 y 14-17. El texto del párrafo 23 lo fija la ejecución del benchmark del punto 15.
  - **Cierre.** Verificado con `ast.parse`, el `PKG-INFO` y el volcado de los 41 párrafos del `.docx`. Se cayó la idea de actualizar las cifras (se retiran). Apareció `_read_last_lsn_from_tail`. Para el párrafo 23 queda pendiente la cifra que mida el punto 15 (dependencia, no bloqueo).
- **Estado:** AUDITADO

#### 19. Ruff está declarado como dependencia de desarrollo, pero el código no lo pasa
- **Evidencia:** `pyproject.toml` incluye `ruff>=0.5` y no tiene `[tool.ruff]`. `ruff check .` da 46 errores y `--isolated` da 39: 20 `I001` de orden de imports, `UP046/047` y dos `S110`/`BLE001` (`except Exception: pass` en [engine.py:48-54](../../../src/sfa/yetzirah/engine.py#L48-L54)). `claude.md` §3.4 no incluye ruff en el gate.
- **Daño:** solo un camino abierto, y de higiene.
- **Sesgo:** neutro.
- **Falsación:** `ruff check .` limpio.
- **Remedio:** fijar en `pyproject.toml` el conjunto de reglas de errores reales y añadir ruff al gate.
- **Ampliación:**
  1. **Challenge.**
     - Con el conjunto por defecto de ruff 0.17 salen 39 avisos, 24 de ellos de orden de imports (`I001`): es estilo.
     - Con las reglas de errores (`E4`, `E7`, `E9`, `F`), `src` solo da 3: `F401` (`os` sin usar, [engine.py:6](../../../src/sfa/yetzirah/engine.py#L6), que deja de serlo con el punto 14) y `E741` en los `TypeVar` `I`/`O` ([contracts.py:8-9](../../../src/sfa/briah/contracts.py#L8-L9), [engine.py:30](../../../src/sfa/yetzirah/engine.py#L30)). Son nombres genéricos convencionales, y renombrarlos tocaría tipos públicos.
     - Se descarta tanto quitar ruff (perder `F` es perder detección real) como adoptar el conjunto por defecto (cambiar todos los ficheros por estilo).
     - Las sondas de `docs/audits` son evidencia literal y quedan excluidas.
  2. **Verificación.** Sin bloqueos. **Dependencia:** se implementa después del punto 14.
  3. **Implementación.** En `pyproject.toml`:
     ```toml
     [tool.ruff]
     extend-exclude = ["docs"]

     [tool.ruff.lint]
     select = ["E4", "E7", "E9", "F"]
     ignore = ["E741"]
     ```
     El gate de `claude.md` (§3.4) y el README pasan a: `mypy src tests examples benchmarks && ruff check . && pytest -v`.
  4. **Tests.**
     - **Aceptación:** `ruff check .` → `All checks passed!` (después del punto 14).
  5. **Documentación.** `claude.md` §3.4 y el bloque de verificación del README, con el comando del apartado 3.
  - **Cierre.** Verificado con `ruff check --isolated --select E4,E7,E9,F`. Se cayeron las dos alternativas del esqueleto. No queda nada abierto.
- **Estado:** AUDITADO

#### 20. Los 37 commits están firmados con un email distinto al de la regla 7
- **Evidencia:** `git log --format='%ae %ce'` → 37 × `ealcober@ealcober.com`. La configuración local actual ya es la correcta.
- **Daño:** solo un camino abierto: la verificación de GitHub y los despliegues dependientes. No hay Vercel en este repositorio.
- **Sesgo:** neutro.
- **Falsación:** —
- **Remedio:** ninguno por cuenta propia, porque reescribir historial publicado está vetado (regla 16).
- **Ampliación:**
  1. **Challenge.** No afecta al comportamiento del código. Los commits nuevos ya salen con el email correcto (`git config user.email` → `ealcober85@gmail.com`, y el último commit muestra `%ae %ce` correctos).
  2. **Verificación.** `BLOQUEO:` reescribir 37 commits publicados es irreversible para quien ya los tenga clonados. Se resuelve con la decisión del usuario: dejarlos como están (recomendado, porque no hay Vercel en este repositorio) o reescribirlos con `git filter-repo` y un push forzado hecho por el propio usuario.
  3. **Implementación.** Ninguna sin decisión.
  4. **Tests.** **Aceptación** (para los commits del plan): `git log -1 --format='%ae %ce'` → `ealcober85@gmail.com ealcober85@gmail.com`.
  5. **Documentación.** Ninguna.
  - **Cierre.** Verificado con `git log`.
  - **Decisión del usuario (2026-11-25):** no se reescribe el historial publicado. El punto se cierra sin cambios de código. La identidad de los commits del plan se comprueba en cada commit con la aceptación del apartado 4.
  - **Implementación:** el commit de integración en `main` lleva `ealcober85@gmail.com` como autor y como committer (`git log -1 --format='%ae %ce'`).
- **Estado:** AUDITADO

### Puntos abiertos durante el challenge

#### 21. `recover_batches` deja desfasado el hash de cola y el siguiente append rompe la cadena
- **Evidencia:** [sinks.py:284-289](../../../src/sfa/assiah/sinks.py#L284-L289) actualiza `_lsn` y `_known_stat`, pero no `_last_hash`. Sonda C1: A escribe `a1`, B escribe `b1`, A hace `recover_batches()` y luego `materialize_batch(["a2"])`; al reabrir, el resultado es `['a1', 'b1']`, y `a2` se ha perdido (truncado por el punto 2).
- **Daño:** **hoy**, en el escenario multi-escritor anunciado.
- **Sesgo:** optimista: se pierde un LSN ya devuelto.
- **Falsación:** que C1 recupere `a2`.
- **Remedio (código):** `recover_batches` fija `_last_hash` desde el recorrido completo.
- **Ampliación:**
  1. **Challenge.**
     - La raíz es la duplicación de recorridos que el punto 2 elimina: `_scan_valid_prefix` no devuelve el hash de cola y `recover_batches` no puede fijarlo.
     - Con `_scan_locked` devolviendo `tail_hash`, el arreglo es una sola asignación.
  2. **Verificación.** Sin bloqueos. **Dependencia:** forma parte de la implementación del punto 2.
  3. **Implementación.** `recover_batches` hará `count, _, tail_hash, batches = self._scan_locked(collect=True)` y asignará `self._lsn = count`, `self._last_hash = tail_hash` y `self._refresh_stat_locked()`.
  4. **Tests.**
     - Nuevo `test_p21_recover_batches_keeps_chain_for_next_append`: el escenario C1 → `["a1", "b1", "a2"]`.
     - **Aceptación:** ese test pasa.
  5. **Documentación.** Ninguna: el README no menciona el detalle, y el comportamiento pasa a coincidir con lo documentado («multi-writer»).
  - **Cierre.** Verificado con C1 y con [sinks.py:284-289](../../../src/sfa/assiah/sinks.py#L284-L289). No queda nada abierto.
- **Estado:** AUDITADO

#### 22. El motor registra Hod antes que Nétsaj, y el descenso no sigue el orden 0 → 9 del Árbol
- **Evidencia:** sonda [`01-sondas/flujo.out`](01-sondas/flujo.out): `… TIFERET(5) → HOD(7) → NETSAJ(6) → YESOD(8) …`. El *append* a `_hod_history` ocurre en el bloque de publicación ([engine.py:396-401](../../../src/sfa/yetzirah/engine.py#L396-L401)); Nétsaj, Yesod y Maljut corren después, en `_emit_post_commit_projections` ([engine.py:319-328](../../../src/sfa/yetzirah/engine.py#L319-L328)). En `redo` pasa lo mismo ([engine.py:521-524](../../../src/sfa/yetzirah/engine.py#L521-L524)).
- **Daño:** **hoy**, frente al requisito del usuario para el punto 16: la documentación tiene que seguir el flujo del Tzimtzum y debe describir lo que hace el código.
- **Sesgo:** neutro en datos. Optimista en la documentación si se describe 0 → 9 sin el cambio.
- **Falsación:** que `test_p16_descending_flow_follows_tree_order`, que observa el crecimiento de `_hod_history`, vea `NETSAJ(6) → HOD(7)`. La sonda `flujo.py` instrumenta `codec.forward`, es decir, la codificación ROTA que Tiféret hace antes de la I/O (punto 6), y por diseño la sigue mostrando antes de Nétsaj: mide la preparación del snapshot, no su registro.
- **Remedio (código):** publicar en Tiféret, ejecutar Nétsaj y registrar después Hod, antes de Yesod.
- **Ampliación:**
  1. **Challenge.**
     - Hay que distinguir dos acciones:
       - La **preparación y verificación** del snapshot (codificación ROTA). Es responsabilidad de Tiféret y, por el punto 6, ocurre antes de cualquier efecto externo.
       - El **registro** en el historial de auditoría. Es lo que significa Hod y es lo que se mueve.
     - Mover el registro a después de Nétsaj no expone ningún estado intermedio: entre la publicación y el registro, el hilo sigue teniendo `_io_lock` ([engine.py:369](../../../src/sfa/yetzirah/engine.py#L369) y [:510](../../../src/sfa/yetzirah/engine.py#L510)). `undo`, `redo` y `abort_unmaterialized_commit` (tras el punto 7) esperan a ese lock, y los lectores públicos (`state`, `version`, `yesod_view`) no leen el historial.
     - Si el *hook* de Nétsaj lanza una excepción, Hod se registra igual (`try/finally`), para que la transición publicada siga siendo reversible con `undo`.
  2. **Verificación.**
     - Dependencias: los puntos 6 y 7 (codificación antes de la I/O y `_io_lock` en `abort`).
     - Siguen siendo válidos [test_architecture.py:175](../../../tests/test_architecture.py#L175) (undo/redo) y [:189](../../../tests/test_architecture.py#L189) (orden causal).
     - Sin bloqueos.
  3. **Implementación.**
     - `_emit_post_commit_projections(self, committed, hod_snapshot)` ejecutará `netsaj` dentro de `try`; en el `finally`, con `self._lock` tomado, `self._hod_history.append(hod_snapshot)`; después, Yesod y Maljut.
     - `dispatch_outcome` y `redo` quitarán el *append* de su bloque de publicación y pasarán el snapshot ya codificado.
  4. **Tests.**
     - Lo fija `test_p16_descending_flow_follows_tree_order`.
     - Nuevo `test_p22_hod_is_recorded_even_if_netsaj_fails`: Nétsaj lanza una excepción, el estado queda publicado y `undo()` vuelve al estado anterior.
     - **Aceptación:** `pytest tests/test_audit_2026_11_25.py -k "p16 or p22"` pasa, y `pytest` completo pasa.
  5. **Documentación.** La del punto 16 (*Or Yashar*), y en `claude.md` §1, invariante 4: «Hod records the previous state after Netsaj and before Yesod, still under `_io_lock`.»
  - **Cierre.** Abierto con la válvula de escape del algoritmo: sin él no se puede cerrar el punto 16 tal como lo pide el usuario. Verificado con `flujo.out` y con el análisis de `_io_lock`.
- **Estado:** AUDITADO

#### 23. `SubprocessPythonSandbox` acepta límites no positivos sin validarlos
- **Evidencia:** el constructor ([sandbox.py:19-31](../../../src/sfa_ai/sandbox.py#L19-L31)) no valida `cpu_seconds`, `max_memory_mb` ni `timeout_seconds`. En Python 3.12, `cpu_seconds=-5` pasa `setrlimit` sin error (medido en la ronda 2 del P12): el valor negativo se aplica tal cual al límite de CPU y el sandbox informa de éxito.
- **Daño:** camino abierto, por una mala configuración del llamante.
- **Sesgo:** optimista: un límite que se cree aplicado puede no acotar nada.
- **Falsación:** que `SubprocessPythonSandbox(cpu_seconds=-5)` lance `ValueError`.
- **Remedio (código):** `ValueError` en el constructor si `cpu_seconds < 1`, `max_memory_mb < 1` o `timeout_seconds <= 0`, con un test `test_p23_non_positive_limits_are_rejected`.
- **Ampliación e implementación (revisión):** remediado en la fase 6 de `/challenge-revision`. El constructor lanza `ValueError` si `cpu_seconds < 1`, `max_memory_mb < 1` o `timeout_seconds <= 0` ([sandbox.py:27-29](../../../src/sfa_ai/sandbox.py#L27-L29)). `test_p23_non_positive_limits_are_rejected` (4 casos) falla sin la validación y pasa con ella. README y `claude.md` documentan la restricción.
- **Estado:** AUDITADO

---

## 3. Matriz promesa → realidad

| Promesa (README / claude.md) | Realidad medida | Punto |
| :-- | :-- | :-- |
| Atomic 2PC, zero read-uncommitted | Atomicidad interna sí; efectos externos sin abort | 6 |
| Surgical `rollback_plan` sin afectar concurrentes | Se pierde con un dispatch en curso | 7 |
| Canonical 22-channel ROTA topology | Constante sin efecto en ejecución; acepta aristas duplicadas | 16 |
| Runtime left-inverse en Hod | **Sí** (comprobado antes del append); pero se hace tras la I/O | 6, 17 |
| Tamper-evident HMAC WAL | Forjable sin clave; truncación indetectable | 1, 4 |
| O(1)-RAM recovery + truncation of torn tail | Trunca también lo válido; pierde frames de otro escritor; `recover_batches` rompe la cadena | 2, 3, 21 |
| Cross-platform (`msvcrt`) | CRLF invalida el log; sin pruebas en Windows | 5 |
| IPC `SharedMemory` `create=False` | El consumidor destruye el segmento | 14 |
| 5.47x–7.10x por Zero-GC | Efecto de mutar en sitio; una `list` es 3,2× más rápida | 15 |
| SQL table allowlist | 7 vías de evasión, dos ejecutadas en SQLite | 10 |
| AST allowlist acota DoS | Formateo con `%` y anchos no acotados | 11 |
| Sandbox: purged `sys.modules`, RLIMIT AS/DATA/RSS | No hay purga; un solo límite de memoria; fallo silencioso | 12 |
| Dependency Rule (capas hacia dentro) | **Cumple** (test AST) | — |
| Zero dependencies | **Cumple** (`dependencies = []`, solo stdlib) | — |
| `mypy --strict`, 50 tests | **Cumple** en 3.12 y 3.14 | — |
| Daát aislado por hilo y corrutina | **Cumple** | — |

---

## 4. Orden de remediación recomendado

1. **Seguridad e integridad (código):** puntos 1, 2 + 21 (mismo recorrido `_scan_locked`), 3, 10 y 14. Son los que tienen daño hoy y sesgo optimista sobre datos o seguridad.
2. **Atomicidad (código, con el test de P4/P5/P6 como regresión):** punto 7 y después el 6, que depende de que `abort_unmaterialized_commit` tome `_io_lock`.
3. **Documentación que hoy miente:** puntos 12, 15, 17 y 18. El 18 cierra al final, porque recoge los textos de todos los demás y la cifra del benchmark del 15.
4. **Decisión de diseño:** punto 16 (topología como contrato o como metáfora). Sin esa decisión, «patrón matemáticamente irrefutable» no puede afirmarse.
5. **Resto:** puntos 4, 5, 8, 9, 11 y 13, y el 19 después del 14.

Orden de implementación sin conflictos (el test del P1 usa la `WalIntegrityError` del P2): **2/21 → 1 → 3 → 4 → 5 → 7 → 6 → 22 → 8 → 9 → 10 → 11 → 12 → 13 → 14 → 15 → 17 → 19 → 16 → 18 → 20**.

Cada sonda de `01-sondas/probes.py` es el test de regresión natural de su punto: al arreglarlo, la `OBS` debe invertirse.

---

## 4-bis. Bloqueos abiertos tras la ampliación

Los dos bloqueos de la ampliación quedaron resueltos por decisión del usuario el 2026-11-25:

| Punto | Decisión |
| :-- | :-- |
| 16 | Opción (a), con la documentación siguiendo el flujo del Tzimtzum en los dos sentidos (depende del P22) |
| 20 | No se reescribe el historial publicado |

---

## 5. Registro de afirmaciones sin verificar

- Que el modelo `gpt-6.1-sol` y el parámetro `reasoning.effort` con los valores `xhigh`/`max` existan en la Responses API de OpenAI. No se llamó a la API, y los tests usan un `http_post` simulado.
- El comportamiento real en Windows de `msvcrt.locking` y del modo texto: solo se simuló CRLF (P11).
- Que PostgreSQL acepte literalmente `WITH x AS (TABLE secrets)`, y que MySQL procese `#…⏎` como en P9 y `--1` como `- -1` como en C2. Solo se ejecutaron las vías de SQLite (P9b y C2b); las demás se basan en la gramática documentada de cada motor.
- Que el modo binario del punto 5 resuelva el CRLF en Windows. Es correcto por la semántica de Python, pero no se ha ejecutado en Windows.
- El whitepaper (999 palabras, 41 párrafos) se volcó entero. Se cotejaron las garantías y los nombres que citan los puntos 1-18; las referencias bibliográficas no se cotejaron, porque el documento no tiene.

## 6. Afirmaciones que se cayeron durante la auditoría

- **«La recursión por alias (`h = f; def f(): h()`) elude el grafo de llamadas del guard AST».** Falsa: cualquier llamada a un nombre que no sea un builtin, un símbolo importado o una función definida da `FORBIDDEN_CALL` ([guardrails.py:745-752](../../../src/sfa_ai/guardrails.py#L745-L752)). Lección: antes de buscar huecos en un análisis derivado, revisar la lista blanca de llamadas, que actúa antes.
- **«La suite podría fallar en 3.12, porque solo había evidencia en 3.14».** Falsa: 50/50 en 3.12. Lección: había un intérprete local disponible; se mide en vez de suponer.
- **Cuatro referencias `fichero:línea` del esqueleto** (`axioms.py:42-58`, `reconciler.py:347`, `sandbox.py:104` y `sandbox.py:128-131`) se tomaron de un `cat -n` de varios ficheros concatenados, así que la numeración era acumulada. Se corrigieron a 38-59, 201, 25 y 49-52. Lección: cada referencia sale de una lectura o un `grep -n` del fichero suelto.
- **«`strftime` con un ancho enorme reserva memoria»** (hipótesis del challenge del punto 11). Falsa: C3 devuelve `""`. Lección: un vector de DoS se mide en el intérprete antes de añadir una regla.
- **Remedios del esqueleto que el challenge sustituyó por otros más simples:** cuarentena del WAL (punto 2) → excepción; `allow_legacy` (1) → borrar la rama; *hook* `on_abort` (6) → compensación en el envoltorio de `external_materialize`; implementar la purga de `sys.modules` (12) → retirar la afirmación; estado de tres valores (13) → `False`; volver a validar tras `on_commit` (8) → contrato documentado; quitar ruff o adoptar sus reglas por defecto (19) → reglas de errores. Lección: el primer remedio que cierra un defecto rara vez es el mínimo; se busca la raíz antes de añadir API.
- **Pérdida de ficheros de evidencia.** El scratchpad de la sesión se vació entre turnos y se perdieron `challenge.py`, `ipc_fix.py` y su salida. Se rehicieron en `01-sondas/` y se volvieron a ejecutar; los resultados reproducen las observaciones (C5 da 1,73 µs, frente a 1,67 en la primera ejecución). No se afirma que los ficheros sean idénticos a los perdidos. `ipc_fix.py` prueba ahora `"/" + s.name`, que es la forma exacta que se implementará. Lección: la evidencia va al repositorio en el momento de generarse.
- **«El P12 está verde»** (primera implementación del punto). Falso en 3.12: sus dos tests usaban `cpu_seconds=-5`, que solo falla en 3.14, y la aceptación se ejecutó solo en 3.14. La comprobación final en 3.12 lo detectó y la ronda 2 lo corrigió. Lección: la aceptación de cada punto se ejecuta en todas las versiones soportadas (3.12 y 3.14), no solo en la del entorno virtual.
- **«`test_p12_unapplicable_rlimit_fails_closed_by_default` fija el valor por defecto»**. Falso: con `strict_rlimits=False` restaurado como valor por defecto seguía en verde, porque el helper pasaba `strict_rlimits=True` de forma explícita (reversión real de la revisión, `P12-estricto`). El helper acepta ahora `strict=None`, que construye el sandbox sin el argumento, y el test falla con el valor por defecto revertido. Lección: un test de «valor por defecto» no pasa nunca ese valor; solo la reversión real lo distingue.

---

## 7. Informe de implementación (`/challenge-implementar`, 2026-11-25)

El plan está integrado en `main` en un único commit. Gate final: `mypy src tests examples benchmarks` → *Success, 38 source files*; `ruff check .` → *All checks passed!*; `pytest` → **105 passed** en Python 3.14.5 y en 3.12.3. Los 6 ejemplos terminan con `exit=0`. Línea base: 50 tests, 4 avisos de lint con las reglas básicas.

| Punto | Qué hace ahora | Cifra medida | Ficheros | Test que lo fija |
| :-- | :-- | :-- | :-- | :-- |
| 1 | El WAL solo acepta tramas de 4 campos encadenadas | Forja P1 → `WalIntegrityError`, fichero intacto | `sinks.py` | `test_p01_*` |
| 2 | Trunca solo la cola interrumpida (con fsync); una línea completa inválida lanza `WalIntegrityError` | Clave errónea: 249 → 249 bytes | `sinks.py`, `sfa/__init__.py` | `test_p02_*` (2) |
| 3 | Trunca la cola rota de otro escritor antes del append | `["one", "two-fsynced"]` recuperado | `sinks.py` | `test_p03_*` (2) |
| 4 | `head()` para anclar fuera del fichero | Truncado de cola detectado | `sinks.py` | `test_p04_*` |
| 5 | Escritura del WAL en binario | Emulación CRLF (`_pyio`): falla con modo texto, pasa con binario | `sinks.py` | `test_p05_*` |
| 6 | Snapshot de Hod codificado y verificado antes de cualquier efecto | Violación ROTA: `side == []` | `engine.py`, docs, `CITATION.cff` | `test_p06_*` (2) |
| 7 | `abort_unmaterialized_commit` toma `_io_lock` | `g1` deja de resucitar | `engine.py` | `test_p07_*` |
| 8 | Contrato documentado de `on_commit` y `reconcile_concurrent` | 1 línea por fichero | `engine.py`, docs | aceptación por `grep` de documentación |
| 9 | `max_reconciliation_steps < 1` → `ValueError` | — | `engine.py` | `test_p09_*` |
| 10 | Máquina de estados de la cláusula `FROM`, nombres cualificados; rechaza `TABLE`, `#` y `--x` | 10/10 vectores bloqueados, 7/7 legítimas | `guardrails.py` | `test_p10_*` (18) |
| 11 | Ancho y precisión de formato acotados; `code` obligatorio de tipo `str` | 5/5 bloqueados, 4/4 permitidos | `guardrails.py` | `test_p11_*` (10) |
| 12 | Sandbox estricto por defecto (125); aviso `SFA_RLIMIT_NOT_APPLIED` en modo no estricto | Portable 3.12/3.14 | `sandbox.py` | `test_p12_*` (2) |
| 13 | `False` al agotar los turnos sin `FINAL` | — | `reconciler.py` | `test_p13_*` |
| 14 | El consumidor IPC no registra el segmento en su `resource_tracker` | Segmento vivo en 3.12 y 3.14 | `engine.py` | `test_p14_*` |
| 15 | `ipc_lock` con descriptor cacheado y `threading.Lock`; el creador borra el lock; benchmark con medianas | 19,9 → 3,9 µs; 220 901 / 39 184 / 746 721 ticks/s | `engine.py`, `bench_zero_gc.py` | `test_p15_*` (2) + canario (4 hilos dentro sin el lock) |
| 16 | Aristas distintas obligatorias; documentación con *Or Yashar* (0→9) y *Or Chozer* | Descenso observado 0,1,…,9 | `axioms.py`, docs | `test_p16_*` (3) |
| 17 | Verificadores ROTA descritos como inverso por la izquierda y estabilidad de `forward` | — | `contracts.py`, docs | `test_p17_*` |
| 18 | README sin bloques rotos ni recuentos volátiles; whitepaper con 19 párrafos al día | 3 tablas coherentes; 0 expresiones retiradas | `README.md`, `.docx` | aceptación por `ast.parse` y volcado del `.docx` |
| 19 | Ruff con las reglas de errores, dentro del gate | *All checks passed!* | `pyproject.toml`, docs | gate |
| 20 | Historial publicado intacto (decisión del usuario) | Commits del plan con el email de la regla 7 | — | `git log` |
| 21 | `recover_batches` fija el hash de cola | `["a1", "b1", "a2"]` | `sinks.py` | `test_p21_*` |
| 22 | Descenso Nétsaj → Hod → Yesod → Maljut; Hod se registra aunque Nétsaj falle | Orden 0→9 observado | `engine.py` | `test_p16_descending_*`, `test_p22_*` |

| 23 | Límites no positivos del sandbox → `ValueError` en el constructor | 4/4 casos rechazados | `sandbox.py`, docs | `test_p23_*` (4) |

No queda ningún punto abierto ni ningún `BLOQUEO`.

---

## 8. Revisión zero-trust (`/challenge-revision`, 2026-12-12)

Auditoría del diff completo frente a `main` (19 ficheros), sin fiarse de los informes de la implementación.

- **Reversión real por punto:** 31 mutaciones que deshacen exactamente el cambio de producción de cada punto (P1–P7, P9–P16, P21, P22; 8 en el P10 y 4 en el P11). Antes de mutar, cada selección de tests pasa (`base_rc=0`); con el código revertido, **30 de 31 fallan** (`revertido_rc=1`), y tras cada mutación se restaura el fichero y se comprueba el árbol limpio. P19: sin `[tool.ruff]`, `ruff check .` sale con código 1. Los puntos de documentación (8, 17, 18 y 20) se verifican con su criterio de aceptación: una línea por fichero (P8); bloque Python parseable, 0 recuentos volátiles y 0 expresiones retiradas en el `.docx` (P18); autor y committer correctos (P20).
- **Hallazgos y remediación:**
  - **BLOQUEANTE — test falso del P12:** `P12-estricto` seguía en verde con `strict_rlimits=False` como valor por defecto. El helper `_sandbox_under_low_hard_cpu_limit(strict=None)` construye ahora el sandbox sin el argumento; con el valor por defecto revertido, el test falla. Ronda 1 de 3.
  - **BLOQUEANTE — P23 sin implementar** (requisito anotado): validación de límites no positivos en el constructor, con `test_p23_*` (4 casos), que fallan antes del cambio y pasan después. Ronda 1 de 3.
  - **MENOR — referencias que el cierre deja colgando:** la cabecera, la conclusión del P20 y el §7 citaban la rama del plan, y el §6 un commit que no está en `main`. Reformuladas.
- **Verificación técnica final:** `mypy src tests examples benchmarks` → *Success, 38 source files*; `ruff check .` → *All checks passed!*; `pytest` → **105 passed** en 3.14.5 y en 3.12.3; lint `--isolated` con 3 avisos E741 (línea base: 4).

---
## SELLO DE AUDITORÍA (challenge-revision)
- **Estado**: SELLADO Y AUDITADO
- **Alcance verificado**: `P1` a `P23` (100 % conformes)
- **Archivos auditados**: `src/sfa/__init__.py`, `src/sfa/assiah/sinks.py`, `src/sfa/atziluth/axioms.py`, `src/sfa/briah/contracts.py`, `src/sfa/yetzirah/engine.py`, `src/sfa_ai/guardrails.py`, `src/sfa_ai/reconciler.py`, `src/sfa_ai/sandbox.py`, `benchmarks/bench_zero_gc.py`, `pyproject.toml`, `tests/test_audit_2026_11_25.py`, `tests/test_benchmarks.py`, `README.md`, `claude.md`, `CITATION.cff`, `docs/paper/SFA_English_Whitepaper_v1.1.0.docx`, `docs/audits/2026-11-25/01-auditoria-completa-sfa-v1.1.0.md`, `docs/audits/2026-11-25/01-sondas/flujo.py`, `docs/audits/2026-11-25/01-sondas/flujo.out`
- **Símbolos y conexiones sellados**:
  - `sinks.py::WriteAheadLogSink._scan_locked` -> `__init__`, `_read_tail_state`, `recover_batches`
  - `sinks.py::WriteAheadLogSink._read_tail_state` -> `materialize_batch`, `head`
  - `sinks.py::_truncate_durably` -> `__init__` (cola interrumpida), `_read_tail_state` (cola ajena)
  - `sinks.py::WalIntegrityError` -> `_scan_locked`; exportado en `sfa/__init__.py`; `test_p01`, `test_p02`, `test_p05`
  - `sinks.py::WriteAheadLogSink.head` -> `test_p04`
  - `engine.py::SephiroticEngine._emit_post_commit_projections` -> `dispatch_outcome`, `redo` (los dos con `_io_lock`)
  - `engine.py::SephiroticEngine.abort_unmaterialized_commit` -> `SwarmOrchestrator.rollback_plan`
  - `engine.py::SephiroticEngine._encode_snapshot` -> `dispatch_outcome` (antes de la I/O), `undo`, `redo`, `abort_unmaterialized_commit`
  - `engine.py::_cleanup_shm` -> `ZeroGCBuffer.close`, `weakref.finalize`
  - `engine.py::ZeroGCBuffer.ipc_lock` -> `test_p15` (sin llamantes de producción)
  - `guardrails.py::SqlReadOnlyGuard._extract_referenced_tables` -> `SqlReadOnlyGuard.check_plan`
  - `guardrails.py::AstCodeSafetyGuard.PERCENT_SPEC_PATTERN` -> `AstCodeSafetyGuard._inspect_ast`
  - `axioms.py::validate_topology_axioms` -> `SephiroticEngine.__init__`, `test_p16`
  - `reconciler.py::SwarmOrchestrator.execute_with_observation` -> `test_architecture.py`, `test_p13`, `test_p16`
  - `sandbox.py::SubprocessPythonSandbox.__init__` -> `test_final_audit.py`, `test_p12`, `test_p23`
  - `bench_zero_gc.py::run_benchmark` -> `main`, `test_benchmarks.py`
- **Verificación técnica**: Tests [OK] | Linter/Tipos [OK] | Documentación [OK]
- **Restricciones / Invariantes Vigentes**:
  - El WAL solo trunca una última línea sin `\n`; una línea completa inválida lanza `WalIntegrityError` y deja el fichero intacto. Tramas de 4 campos, escritas en binario.
  - Todos los escritores de un WAL usan `WriteAheadLogSink` (el `.lock` es cooperativo); la detección de truncado exige anclar `head()` fuera del fichero.
  - El snapshot de Hod se codifica y verifica (ROTA) antes de cualquier efecto externo; tras publicar, el motor desciende Nétsaj (6) → Hod (7) → Yesod (8) → Maljut (9) con `_io_lock` tomado, y Hod se registra aunque Nétsaj falle.
  - Todo mutador de estado (`dispatch_outcome`, `undo`, `redo`, `abort_unmaterialized_commit`) toma `_io_lock`.
  - `SqlReadOnlyGuard` es defensa en profundidad: la solo-lectura la garantiza el rol de la base de datos o `sqlite3.set_authorizer`.
  - El sandbox es estricto por defecto (sale con 125 si no puede aplicar un límite) y rechaza límites no positivos.
  - Un consumidor de `ZeroGCBuffer` no registra el segmento en su `resource_tracker`; el creador es dueño del `unlink` y del fichero de lock.
  - `validate_topology_axioms()` exige 11 aristas distintas; la topología documenta el flujo en los dos sentidos sin restringir la ejecución.
  - Gate: `mypy src tests examples benchmarks && ruff check . && pytest -v`, verde en Python 3.12 y 3.14.
---
