# 03 — Evolución tras la v1.2.0

- **Fecha:** 2026-12-23
- **Origen:** decisión del titular al cerrar el [plan 02](02-arreglos-y-pendientes-del-plan-01.md): lo que aquel dejó como defecto con fecha, como afirmación sin verificar o como mejora pasa a este plan.
- **Estado del documento:** ampliado con `/challenge-ampliar` e implementado con `/challenge-implementar` (2026-12-23). Los nueve puntos están en `IMPLEMENTADO`; no queda ningún bloqueo (§6). El informe de implementación es el §8. La evidencia del esqueleto se verificó contra el código sobre `71d78ea` (etiqueta `v1.2.0`).
- **Evidencia medida:** las sondas de [`03-sondas/`](03-sondas/) son de solo lectura y miden `94b5881`, que tiene el mismo código que la etiqueta: [`sonda_local.py`](03-sondas/sonda_local.py) trabaja sobre copias exportadas y [`sonda_tabla_mayusculas.py`](03-sondas/sonda_tabla_mayusculas.py) sobre PostgreSQL 16.16 y MySQL 8.0.46 reales. Cada una lleva su predicción escrita en la cabecera. Describen el estado anterior a la implementación.
- **Reglas:** las del proyecto (`claude.md`, sección 1) y el invariante rector: Kéter, Jojmá y Biná actúan como una sola unidad y el flujo conserva la dirección del Tzimtzum.

---

## 1. Puntos

### 1.1 Defectos

#### P1. `pyproject.toml` declara la licencia de una forma que `setuptools` deja de admitir el 2027-02-18
- **Evidencia:** `license = { text = "MIT" }` ([pyproject.toml:11](../../pyproject.toml#L11)) con `requires = ["setuptools>=68.0"]` ([pyproject.toml:2](../../pyproject.toml#L2)). Medido el 2026-12-23 con `pip wheel . --no-deps` sobre una copia exportada: `SetuptoolsDeprecationWarning: project.license as a TOML table is deprecated … By 2027-Feb-18, you need to update your project and remove deprecated calls or your builds will no longer be supported`. El aviso pide una cadena SPDX y dice que está disponible desde `setuptools>=77.0.0`. Apareció primero al instalar en Windows 11 con Python 3.14.
- **Daño:** camino abierto con fecha: a partir del 2027-02-18, `pip install -e ".[dev]"`, que es el primer comando del README, dejará de funcionar con el `setuptools` vigente.
- **Sesgo:** optimista: hoy instala y el aviso no sale en el gate.
- **Falsación:** que la construcción del paquete no emita ese aviso y que el paquete se instale y pase el gate en Linux y en Windows.
- **Remedio (empaquetado):** `license = "MIT"` y la versión mínima de `setuptools` que lo admite. Cambia cómo se construye el paquete: se verifica instalando en un entorno nuevo en las dos plataformas.
- **Ampliación:**
  1. **Challenge.** Tres variantes construidas sobre copias exportadas ([`sonda_local.out`](03-sondas/sonda_local.out), sección P1):
     - (a) `HEAD`: construye con `setuptools` 84.2.1 y emite el aviso; METADATA lleva `License: MIT`.
     - (b) `license = "MIT"` con `setuptools>=77.0`: construye sin aviso; METADATA lleva `License-Expression: MIT` y `License-File: LICENSE`.
     - (c) `license = "MIT"` con `setuptools<77`: la construcción falla (``configuration error: `project.license` must be valid exactly by one definition``). Por eso el mínimo sube en el mismo cambio que la cadena.

     Se hará (b). Fijar un `setuptools` antiguo solo aplaza la fecha. `license-files` no hace falta: `setuptools` localiza `LICENSE` solo, como muestra el METADATA de (b). `pyproject.toml` no declara `classifiers`, así que no hay clasificador de licencia que choque con la expresión SPDX.

     El gate no construye el paquete, y por eso un aviso de construcción nunca aparece en él. El control de publicación lo construirá en su modo `--release` y fallará ante cualquier aviso de obsolescencia: el siguiente aviso con fecha se verá al preparar una versión.
  2. **Verificación.** Con (b) instalado en un entorno nuevo mediante `pip install -e ".[dev]"`: instala sin aviso y la suite da `300 passed, 1 skipped` en Python 3.14 y en 3.12, igual que en el repositorio (misma sonda). Windows lo mide el titular sobre el commit de implementación (§3); `challenge-revision` no sella este punto sin esa salida. Sin bloqueos.
  3. **Implementación.**
     - [pyproject.toml:2](../../pyproject.toml#L2): `requires = ["setuptools>=77.0"]`.
     - [pyproject.toml:11](../../pyproject.toml#L11): `license = "MIT"`.
     - `docs/plans/02-sondas/control_publicacion.py`, dentro del bloque `if MODE == "--release":`: una comprobación «el paquete se construye sin avisos de obsolescencia». Exportará `HEAD` con `git archive` a un `tempfile.TemporaryDirectory()`, ejecutará `python -m pip wheel <copia> --no-deps -w <temporal> -v` y dará OK si el código de salida es 0 y la salida no contiene `DeprecationWarning`. La cabecera del script dirá que el modo `--release` necesita red.
  4. **Tests.** Ningún test de la suite cambia ni se añade: construir el paquete descarga `setuptools`, y la suite corre sin red. La guarda es la comprobación nueva del control de publicación. **Aceptación:** desde la raíz,
     `T=$(mktemp -d) && git ls-files -z | xargs -0 cp --parents -t "$T" && python -m pip wheel "$T" --no-deps -w "$T/out" -v 2>&1 | grep -c SetuptoolsDeprecationWarning; unzip -p "$T"/out/*.whl '*/METADATA' | grep '^License'`
     imprime `0`, `License-Expression: MIT` y `License-File: LICENSE`.
  5. **Documentación.** README y `claude.md` no nombran `setuptools` ni el formato de la licencia en el empaquetado (`grep -n setuptools README.md claude.md`: 0 líneas): no cambian. `CITATION.cff:9` ya dice `license: MIT`.
  - **Cierre.** Verificado contra `pyproject.toml:2` y `:11` y con la sonda (tres construcciones y dos entornos nuevos). No se cayó ninguna afirmación del esqueleto. Queda abierta la medición de Windows, del titular, tras implementar.
- **Estado:** IMPLEMENTADO

#### P2. El test de los comandos del README escribe en el repositorio
- **Evidencia:** `tests/test_readme_commands.py` lanza cada comando con `cwd` en la raíz. `ex04` y `ex06` escriben en `data/ledger.wal` y `data/ai_ledger.wal` ([ex04 main.py:159](../../examples/ex04_wal_resilient_ledger/main.py#L159), [ex06 main.py:206](../../examples/ex06_hybrid_ledger_ai_pipeline/main.py#L206)), y cada ejecución añade registros al mismo fichero. `data/` está en `.gitignore`. Medido el 2026-12-23: los dos ficheros pesan 11 568 y 18 810 bytes tras las corridas de esta fecha.
- **Daño:** camino abierto: el test depende de un estado que arrastra de corridas anteriores, y esos ficheros crecen sin límite.
- **Sesgo:** los dos ejemplos terminan con `exit=0` sobre un log ya existente, pero la salida de `ex04` cambia con cada ejecución (apartado 1).
- **Falsación:** que ejecutar la suite dos veces deje el árbol del repositorio igual que estaba, también en lo ignorado por git.
- **Remedio (test o ejemplos):** a decidir en el challenge: que los ejemplos escriban en un directorio temporal cuando se lanzan sin argumentos, o que el test los ejecute en una copia.
- **Ampliación:**
  1. **Challenge.** Medido sobre una copia exportada ([`sonda_local.out`](03-sondas/sonda_local.out), sección P2): los 10 comandos del README terminan con código 0 y los únicos ficheros nuevos son `data/ledger.wal`, `data/ai_ledger.wal` y sus `.lock`. En la segunda pasada crecen (226 → 452 y 368 → 736 bytes), y `ex04` imprime «2 asientos» la primera vez y «4 asientos» la segunda: lo que el README enseña depende de cuántas veces se haya ejecutado.

     La causa está en los ejemplos, no en el test: `Path("data/…")` es relativa al directorio desde el que se lanza, así que quien sigue el README acumula una carpeta `data/` allí donde esté. Ejecutar el test en una copia dejaría ese comportamiento intacto. `ex07` y `ex08` ya ejecutan su demostración sobre `tempfile.TemporaryDirectory()` ([ex07 main.py:188-189](../../examples/ex07_research_graph_pipeline/main.py#L188-L189), [ex08 main.py:95-96](../../examples/ex08_harness_tool_gate/main.py#L95-L96)): `ex04` y `ex06` harán lo mismo. Ninguno de los dos usa el log de una corrida anterior: `ex04` rehidrata dentro de la misma ejecución ([ex04 main.py:148](../../examples/ex04_wal_resilient_ledger/main.py#L148)).
  2. **Verificación.** El patrón ya corre en Windows: los 8 ejemplos terminan con `exit=0` en [`gate-win11-py312.out`](02-sondas/gate-win11-py312.out) y [`gate-win11-py314.out`](02-sondas/gate-win11-py314.out), `ex07` y `ex08` incluidos. `tests/test_examples.py` llama a `run_demo` y a `run_hybrid_pipeline` con `tmp_path`: no cambia. La carpeta `data/` que ya existe en un árbol de trabajo se queda como está, y `.gitignore:10` se conserva para esos árboles. Sin bloqueos.
  3. **Implementación.**
     - [ex04 main.py:158-159](../../examples/ex04_wal_resilient_ledger/main.py#L158-L159): `import tempfile` y `with tempfile.TemporaryDirectory() as tmp: run_demo(Path(tmp) / "ledger.wal")`.
     - [ex06 main.py:206](../../examples/ex06_hybrid_ledger_ai_pipeline/main.py#L206): `import tempfile` y `with tempfile.TemporaryDirectory() as tmp: run_hybrid_pipeline(Path(tmp) / "ai_ledger.wal", mode=selected_mode)`.
  4. **Tests.** Cambia `tests/test_readme_commands.py::test_readme_command_runs_as_written`: antes y después de cada comando tomará una instantánea del repositorio (`os.walk` desde `ROOT`, ruta relativa → tamaño, sin entrar en `.git`, `.venv`, `__pycache__`, `.pytest_cache`, `.mypy_cache` ni `.ruff_cache`) y exigirá que sean iguales. El subproceso llevará `PYTHONDONTWRITEBYTECODE=1`. La instantánea incluye lo que git ignora, y no depende de git: funciona también en una copia exportada. **Aceptación:** `pytest tests/test_readme_commands.py -q` pasa dos veces seguidas y `ls -l data/` muestra los mismos tamaños antes y después (hoy, 11 568 y 18 810 bytes).
  5. **Documentación.** README y `claude.md` no nombran `data/` (`grep -n "data/" README.md claude.md`: 0 líneas): no cambian.
  - **Cierre.** Verificado contra `ex04 main.py:159`, `ex06 main.py:206` y la sonda (dos pasadas de los 10 comandos). Se resolvió la decisión que el esqueleto dejaba al challenge: se corrigen los ejemplos. No queda nada abierto.
- **Estado:** IMPLEMENTADO

### 1.2 Afirmaciones sin verificar que necesitan una medición

#### P3. En MySQL sobre Linux, una tabla que solo difiera en mayúsculas de una permitida pasaría el guard
- **Evidencia:** el guard compara en minúsculas el nombre de una tabla no entrecomillada ([guardrails.py:1195](../../src/sfa_ai/guardrails.py#L1195)). La revisión del plan 02 midió que MySQL 8.0.46 distingue mayúsculas en los nombres de CTE; que también las distingue en los nombres de tabla y de base de datos lo mide la ampliación (apartado 1).
- **Daño:** camino abierto, y exige que exista una tabla así (`USERS` junto a `users`) con datos que no deban leerse.
- **Sesgo:** optimista.
- **Falsación:** una sonda en MySQL real con las dos tablas: o el motor las trata como la misma, y el punto se cae, o las distingue y el guard tiene que rechazar la que no está en la lista.
- **Remedio (medición, y código si se confirma):** repetir `sonda_sql_motores.py` con ese vector. Comparar siempre la grafía exacta rechazaría consultas legítimas en PostgreSQL, que pliega a minúsculas: el challenge decide.
- **Ampliación:**
  1. **Challenge.** Medido en PostgreSQL 16.16 y MySQL 8.0.46 reales ([`sonda_tabla_mayusculas.out`](03-sondas/sonda_tabla_mayusculas.out); 0 celdas fuera de la predicción):
     - MySQL arranca con `lower_case_table_names = 0` y crea `USERS` junto a `users` como dos tablas.
     - Con `allowed_tables = {"users", "app.users"}`, `SELECT * FROM USERS` y `SELECT * FROM APP.users` devuelven el secreto en MySQL y el guard las acepta: **2 huecos**. El defecto alcanza también al nombre de la base de datos.
     - Las variantes entrecomilladas (`"USERS"`, `` `USERS` ``, `"APP".users`, `` `APP`.users ``) leen el secreto en su motor y el guard las bloquea.

     Hay tres semánticas: PostgreSQL pliega a minúsculas lo que va sin comillas, SQLite no distingue mayúsculas (medido en 3.45.1: `USERS` y `"USERS"` leen `users`; [`sonda_local.out`](03-sondas/sonda_local.out), sección P3) y MySQL en Linux las distingue siempre. El guard no sabe a qué motor va la consulta.

     Dos remedios. Un parámetro que active la comparación exacta deja el hueco abierto para quien no lo active. El elegido no necesita saber el motor: **la lista se guarda literal, y una tabla se acepta si su grafía exacta está en la lista y cada parte sin comillas va en minúsculas.** Un nombre sin comillas y en minúsculas designa la misma tabla en las tres semánticas; uno entrecomillado se compara tal cual. Medido sobre los mismos vectores: 0 huecos, y los dos controles se siguen aceptando.

     Coste, medido sobre una copia con la regla aplicada (`sonda_local.out`, sección P3): falla 1 test de 300, el que afirmaba el plegado (`tests/test_plan_02.py:83`). Una consulta que escriba `FROM Users` se rechaza con un mensaje que dice cómo corregirla. El sesgo pasa de optimista a conservador. No se añade un parámetro para volver a plegar: se añadirá cuando un integrador lo pida.
  2. **Verificación.** Cambia el comportamiento público en dos cosas: un nombre sin comillas con mayúsculas se rechaza, y un nombre con mayúsculas en `allowed_tables` solo se alcanza entrecomillado. Las marcas de comillas llegan por partes al comparador (`app."Users"` → `app` sin marca y `Users` con ella; medido con `_extract_referenced_tables`), así que la regla se aplica a cada parte de un nombre cualificado. Los motores que pliegan a mayúsculas quedan fuera del conjunto verificado (§5). Sin bloqueos.
  3. **Implementación** (en `src/sfa_ai/guardrails.py`).
     - [guardrails.py:915](../../src/sfa_ai/guardrails.py#L915): `frozenset(allowed_tables)`, sin pasar a minúsculas.
     - [guardrails.py:1193-1199](../../src/sfa_ai/guardrails.py#L1193-L1199): se sustituye la comparación por
       ```python
       table = tbl.replace(self.QUOTED_MARK, "")
       # La lista se compara literal. Una parte sin comillas solo vale en minusculas: es la
       # grafia que nombra la misma tabla en PostgreSQL (pliega), SQLite (no distingue) y
       # MySQL en Linux (distingue).
       lowercase = all(p.startswith(self.QUOTED_MARK) or p == p.lower() for p in tbl.split("."))
       if not lowercase:
           errors.append(f"STEP[{idx}] FORBIDDEN_SQL_TABLE: '{table}' (unquoted names must be lowercase)")
       elif table not in self._allowed_tables:
           errors.append(f"STEP[{idx}] FORBIDDEN_SQL_TABLE: '{table}'")
       ```
       El comentario «Un nombre entrecomillado distingue mayusculas: se compara tal cual» se sustituye por el de arriba, y el commit lo declara.
  4. **Tests.**
     - Cambia `tests/test_plan_02.py::test_p16_quoted_table_with_other_case_is_rejected`, línea 83: `_sql_errors("SELECT id FROM Users")` devolverá `["STEP[0] FORBIDDEN_SQL_TABLE: 'Users' (unquoted names must be lowercase)"]`, y su comentario pasará a «sin comillas y con mayusculas: PostgreSQL la plegaria y MySQL en Linux leeria otra tabla». El commit lo declara.
     - Nuevos, en `tests/test_plan_03.py`: `test_p3_unquoted_table_with_capitals_is_rejected` (con `{"users", "app.users"}`: `FROM USERS`, `FROM Users` y `FROM APP.users` se rechazan con el mensaje; `FROM users` y `FROM app.users` se aceptan) y `test_p3_allowed_tables_are_compared_verbatim` (con `{"Users", "app.Users"}`: `FROM "Users"`, `` FROM `Users` `` y `FROM app."Users"` se aceptan; `FROM users` y `FROM App."Users"` se rechazan).
     - Arnés de reversiones: la mutación `02-P16-case` ([reversiones.py:110](01-sondas/reversiones.py#L110)) se pone al día con el texto nuevo, y se añade una que retira la condición `not lowercase`.
     - **Aceptación:** `pytest tests/test_plan_03.py tests/test_plan_02.py -k "p3_ or p16"` pasa, y `sonda_tabla_mayusculas.py`, repetida sobre los motores reales, termina con `hoy 0` en la línea de vectores que un motor lee y el guard acepta. `sonda_sql_motores.py` sigue dando 0.
  5. **Documentación.** En README (fila «Database Boundary», [README.md:184](../../README.md#L184)) y en `claude.md` ([claude.md:21](../../claude.md#L21)), la frase «a quoted table name is compared exactly against `allowed_tables`» pasa a: «table names are compared verbatim against `allowed_tables`: a quoted name must match exactly, and an unquoted name is accepted only in lowercase, the spelling that names the same table whether the engine folds case (PostgreSQL), ignores it (SQLite) or preserves it (MySQL on Linux)».
  - **Cierre.** Verificado contra `guardrails.py:915` y `:1195`, con dos motores reales y SQLite. La afirmación sin verificar del §5 queda medida y confirmada. No queda nada abierto.
- **Estado:** IMPLEMENTADO

#### P4. Los valores `xhigh` y `max` de `reasoning_effort` se retiraron sin medirlos
- **Evidencia:** el plan 02 (P10) los retiró del tipo porque no había clave para medirlos. `docs/plans/02-sondas/sonda_reasoning_effort.py` hace cuatro llamadas reales y pequeñas: un control con `medium`, una por cada valor en duda y un control negativo con un valor inventado.
- **Daño:** ninguno: el tipo admite hoy solo lo verificado. Si la API los acepta, se está ofreciendo menos de lo posible.
- **Sesgo:** conservador.
- **Falsación:** la salida de la sonda con la clave del titular.
- **Remedio (medición del titular):** ejecutar la sonda; los valores que la API acepte vuelven al tipo.
- **Ampliación:**
  1. **Challenge.** El tipo admite hoy `low`, `medium` y `high` ([adapters.py:50](../../src/sfa_ai/adapters.py#L50) y [adapters.py:290](../../src/sfa_ai/adapters.py#L290)), y el valor viaja tal cual en `reasoning.effort` ([adapters.py:133](../../src/sfa_ai/adapters.py#L133)). Medido con la clave del titular el 2026-12-23 ([`sonda_reasoning_effort.out`](03-sondas/sonda_reasoning_effort.out)): `medium`, `xhigh` y `max` devuelven un plan de un paso con `gpt-6.1-sol`, y el valor inventado `sfa-no-existe` se rechaza con HTTP 400. El control negativo es lo que da valor a los «aceptado»: la API valida el campo. Su mensaje de error enumera los valores admitidos: `none`, `minimal`, `low`, `medium`, `high`, `xhigh` y `max`.
  2. **Verificación.** El bloqueo de la ampliación (faltaba la salida de la sonda) queda resuelto con la medición del apartado 1. `none` y `minimal` solo constan en el mensaje de error de la API: no se han probado con una llamada y no entran en el tipo (§5). Sin bloqueos.
  3. **Implementación** (en `src/sfa_ai/adapters.py`). La tabla de decisión, escrita antes de medir, decía: un valor en duda que devuelve un plan se añade al tipo; uno rechazado deja el código como está. Los dos devuelven un plan: `xhigh` y `max` se añaden a los dos `Literal`, en [adapters.py:50](../../src/sfa_ai/adapters.py#L50) y [adapters.py:290](../../src/sfa_ai/adapters.py#L290), que pasan a `Literal["low", "medium", "high", "xhigh", "max"]`.
  4. **Tests.** Nuevo `tests/test_plan_03.py::test_p4_accepted_efforts_reach_the_payload`, con un caso para `xhigh` y otro para `max`: `build_gpt61_sol_planner(reasoning_effort=<valor>, api_key="sk-test").build_request_payload(...)` devuelve un cuerpo con `{"reasoning": {"effort": <valor>}}`, como hace `tests/test_ai_adapters.py:19-25` con `high`. **Aceptación:** `pytest tests/test_plan_03.py -k p4_` pasa y `mypy src tests` no da errores con esos valores escritos como literales.
  5. **Documentación.** En `claude.md` ([claude.md:20](../../claude.md#L20)), la frase «`reasoning_effort` accepts `low`, `medium` and `high`» pasa a «`reasoning_effort` accepts `low`, `medium`, `high`, `xhigh` and `max`».
  - **Cierre.** Verificado contra `adapters.py:50`, `:133` y `:290` y con cuatro llamadas reales a la API. La medición cierra lo que el plan 02 dejó sin verificar: la API acepta los dos valores. No queda nada abierto.
- **Estado:** IMPLEMENTADO

### 1.3 Mejoras

No son defectos: el sistema hace lo que su documentación dice.

#### P5. `ToolSpec` no admite argumentos opcionales
- **Evidencia:** `HarnessPolicyGate.invoke` exige que el conjunto de argumentos sea exactamente el declarado ([harness.py:71](../../src/sfa_ai/harness.py#L71)).
- **Daño:** una herramienta con un parámetro opcional hay que declararla dos veces o hacerlo obligatorio.
- **Sesgo:** conservador: es una interfaz estrecha a propósito.
- **Falsación:** que una herramienta declare argumentos opcionales y la puerta siga rechazando cualquier argumento no declarado.
- **Remedio (código):** un campo de argumentos opcionales en `ToolSpec`.
- **Ampliación:**
  1. **Challenge.** Medido ([`sonda_local.out`](03-sondas/sonda_local.out), sección P5): una llamada con un argumento de más devuelve `INVALID_ARGUMENTS … sobran ['limit']`, que es recuperable y gasta un turno de reparación. La puerta compara el conjunto dado con el esperado por igualdad ([harness.py:69-76](../../src/sfa_ai/harness.py#L69-L76)). El remedio mínimo es un conjunto `optional_args`: los obligatorios tienen que estar todos y no puede venir nada que no esté declarado. Un esquema de tipos por herramienta sería un validador nuevo: queda fuera. La interfaz sigue siendo estrecha: un argumento no declarado se rechaza igual que hoy.
  2. **Verificación.** El campo nuevo va el último de `ToolSpec`: las cinco construcciones que existen (`grep -rn "ToolSpec(" src tests examples benchmarks`) pasan sus argumentos por posición hasta `source_arg` y no cambian. `source_arg` sigue siendo obligatorio siempre. Sin bloqueos.
  3. **Implementación** (en `src/sfa_ai/harness.py`).
     - `ToolSpec` gana `optional_args: frozenset[str] = frozenset()` como último campo. Su docstring pasa de «argumentos exactos» a «argumentos declarados, obligatorios y opcionales»; el commit lo declara.
     - En `invoke`, las líneas 69-76 pasan a:
       ```python
       required = spec.required_args | ({spec.source_arg} if spec.source_arg else frozenset())
       given = frozenset(call.arguments)
       missing, extra = required - given, given - required - spec.optional_args
       if missing or extra:
           return ToolFailure("INVALID_ARGUMENTS", f"faltan {sorted(missing)}, sobran {sorted(extra)}.", True)
       ```
  4. **Tests.** Nuevo `tests/test_plan_03.py::test_p5_optional_argument_is_accepted_and_unknown_is_rejected`: con `required_args={"query"}` y `optional_args={"limit"}`, la llamada con `query` sola y la llamada con `query` y `limit` llegan al `handler` con sus argumentos; con `query` y `offset` devuelve `INVALID_ARGUMENTS` con `sobran ['offset']`; con `limit` sola, `faltan ['query']`. Los tests `p06` del plan 01 no cambian. Arnés de reversiones: la mutación `P6-args` ([reversiones.py:68](01-sondas/reversiones.py#L68)) se pone al día con la línea `if missing or extra:`, y se añade una que ignora `optional_args`. **Aceptación:** `pytest tests/test_plan_03.py tests/test_plan_01.py -k "p5_ or p06"` pasa.
  5. **Documentación.** En `claude.md` ([claude.md:22](../../claude.md#L22)) y en README, en sus dos apariciones ([README.md:23](../../README.md#L23) y [README.md:183](../../README.md#L183)), «argument shape» pasa a «argument shape (required and declared optional arguments)».
  - **Cierre.** Verificado contra `harness.py:34-41` y `:69-76` y con la sonda. No se cayó ninguna afirmación. No queda nada abierto.
- **Estado:** IMPLEMENTADO

#### P6. `IdempotentActionLog` no se puede compactar
- **Evidencia:** `WriteAheadLogSink` tiene `compact` ([sinks.py:283](../../src/sfa/assiah/sinks.py#L283)); `IdempotentActionLog` ([sinks.py:342](../../src/sfa/assiah/sinks.py#L342)) no lo usa: cada acción deja dos registros para siempre y el registro se relee entero al abrir.
- **Daño:** un servicio de larga vida abre cada vez más despacio.
- **Sesgo:** neutro.
- **Falsación:** que, tras compactar, las acciones resueltas ocupen un registro cada una y las que siguen en duda conserven su estado.
- **Remedio (código):** una operación de compactación que conserve el estado de cada acción.
- **Ampliación:**
  1. **Challenge.** Medido ([`sonda_local.out`](03-sondas/sonda_local.out), sección P6): abrir el registro es lineal en el número de acciones (70,7 ms con 2 000 y 847,0 ms con 20 000, a dos registros por acción). Con un registro por acción, escrito con `WriteAheadLogSink.compact`, el mismo registro de 20 000 acciones pasa de 5 346 674 a 1 055 122 bytes y abre en 89,9 ms: 9,4 veces menos. La mejora supera el factor 2 de los registros porque `compact` agrupa 256 registros por trama y cada trama se verifica una vez.

     Compactar no acota el crecimiento: una acción ejecutada tiene que constar para siempre, o podría repetirse. Olvidar acciones antiguas cambiaría la garantía «como mucho una vez» y queda fuera.

     La operación es pequeña: el estado de cada acción ya está en memoria (`_states`, [sinks.py:354](../../src/sfa/assiah/sinks.py#L354)) y `WriteAheadLogSink.compact` ya reescribe el fichero de forma atómica ([sinks.py:283](../../src/sfa/assiah/sinks.py#L283)).
  2. **Verificación.** Una acción `committed` deja un registro `COMMITTED` y una en duda deja un `PREPARED`; `_apply` reconstruye el mismo estado desde un registro solo ([sinks.py:358-373](../../src/sfa/assiah/sinks.py#L358-L373)). Una acción abortada no consta y no se escribe. La compactación corre bajo el cerrojo de hilos del registro: un `execute` cuyo efecto está en curso figura como `PREPARED`, y su `COMMITTED` se añade después sobre el log compactado. La restricción de un proceso por registro ([sinks.py:349-350](../../src/sfa/assiah/sinks.py#L349-L350)) sigue vigente. Compactar reescribe la cadena de hashes desde el origen: un `head()` anclado fuera del fichero se vuelve a anclar después. Sin bloqueos.
  3. **Implementación** (en `src/sfa/assiah/sinks.py`, clase `IdempotentActionLog`).
     ```python
     def compact(self) -> int:
         """Reescribe el log con un registro por accion que consta. Devuelve cuantas conserva."""
         with self._lock:
             records = [
                 json.dumps({"action": action_id, "phase": "COMMITTED" if state == "committed" else "PREPARED"}, sort_keys=True)
                 for action_id, state in self._states.items()
             ]
             self._wal.compact(records)
             return len(records)
     ```
  4. **Tests.** Nuevos, en `tests/test_plan_03.py`:
     - `test_p6_compact_keeps_one_record_per_action`: tres acciones ejecutadas, una que queda en duda porque su efecto lanza y una abortada con `resolve(..., committed=False)`. `compact()` devuelve 4, `recover_records()` tiene 4 registros y, al reabrir el fichero, las tres siguen `committed` y no se repiten, la que estaba en duda sigue `prepared` y la abortada está `absent` y se puede ejecutar.
     - `test_p6_log_keeps_working_after_compact`: tras compactar, una acción nueva se ejecuta y consta al reabrir; un registro vacío compacta a 0 y se reabre.
     - Arnés de reversiones: una mutación que escribe `PREPARED` para todas las acciones.
     - **Aceptación:** `pytest tests/test_plan_03.py -k p6_` pasa.
  5. **Documentación.** En README ([README.md:21](../../README.md#L21)) y en `claude.md` ([claude.md:17](../../claude.md#L17)), tras la frase de `IdempotentActionLog`: «`compact()` rewrites the log with one record per recorded action (committed or in doubt); re-anchor `head()` after compacting.»
  - **Cierre.** Verificado contra `sinks.py:283` y `:342-401` y con la sonda. La mejora medida (9,4 veces) es mayor que el factor 2 que sugiere el esqueleto. No queda nada abierto.
- **Estado:** IMPLEMENTADO

#### P7. La aprobación humana solo la hace cumplir el ejemplo
- **Evidencia:** la librería copia `require_human_approval` al paquete ([graph.py:329](../../src/sfa/yetzirah/graph.py#L329)) y quien la aplica es `ex07.publish` ([ex07 main.py:172](../../examples/ex07_research_graph_pipeline/main.py#L172)). La documentación lo dice así.
- **Daño:** cada integrador tiene que escribir su propia puerta.
- **Sesgo:** neutro.
- **Falsación:** que la librería ofrezca una forma de ejecutar un efecto que se niegue sin una aprobación registrada.
- **Remedio (código):** exige decidir cómo se representa una aprobación (quién, cuándo, sobre qué paquete): **decisión del titular** antes de ampliar.
- **Ampliación:**
  1. **Challenge.** El README asigna hoy esta parte al integrador («*Yours:* who approves and how», [README.md:37](../../README.md#L37)), y la puerta de `ex07` acepta cualquier cadena no vacía como aprobador, sin atarla al paquete ni dejar constancia ([ex07 main.py:172-174](../../examples/ex07_research_graph_pipeline/main.py#L172-L174)). Lo que la librería puede ofrecer sin decidir quién aprueba ni cómo se consigue la aprobación es la parte mecánica: negarse sin una aprobación, exigir que nombre el contenido aprobado y dejarla escrita junto a la acción.

     **Diseño recomendado:**
     - **Qué es una aprobación** (Briah): `Approval(approver: str, approved_at: str, content_hash: str)`. Quién, cuándo y sobre qué. `content_hash` es el del artefacto que el revisor vio; `approved_at` lo pone quien llama, porque el reloj es una frontera externa. Un `approver` vacío lanza `ValueError`.
     - **Quién la hace cumplir** (Assiah): `IdempotentActionLog.execute_package(package, effect, approval=None)`. Si el paquete exige aprobación humana y no hay ninguna, lanza `PermissionError` (`APPROVAL_REQUIRED`). Si la aprobación nombra otro `content_hash`, lanza `PermissionError` (`APPROVAL_MISMATCH`), lo exija el paquete o no. En otro caso ejecuta el efecto como mucho una vez.
     - **Dónde consta**: en el registro `PREPARED` de la acción, dentro del WAL, antes de que corra el efecto. Con `hmac_key`, la constancia de quién aprobó queda protegida por la misma cadena que el resto del log. `approval_of(action_id)` la devuelve tras reabrir.

     Alternativa más pequeña: solo la puerta, sin constancia en el WAL. Deja sin cubrir el «quién aprobó» de una acción irreversible, que es lo que una auditoría pide primero.
  2. **Verificación.** Assiah puede importar Briah: la regla de capas solo le prohíbe Yetzirah y `sfa_ai` ([test_architecture.py:30](../../tests/test_architecture.py#L30)). El formato del log sigue siendo legible por el código actual: `_apply` lee `action` y `phase` e ignora las claves de más. El punto depende de P6 (la compactación tiene que conservar la aprobación) y de P9 (el identificador del paquete incluye su contenido). El invariante rector se conserva: la aprobación no toca el `RunContract` sellado, que sigue diciendo si hace falta; se comprueba y se registra abajo, en Assiah, justo antes del efecto.

     **Decisión del titular (2026-12-23):** se adopta el diseño recomendado: `Approval` con aprobador, fecha y hash del contenido, puerta en `IdempotentActionLog.execute_package` y constancia en el WAL. Sin bloqueos.
  3. **Implementación.**
     - `src/sfa/briah/contracts.py`: la clase `Approval`, congelada y con `slots`, exportada en `sfa/__init__.py` (`contracts.py` no tiene `__all__`).
     - `src/sfa/assiah/sinks.py`:
       - `package_action_id(package)`: la fórmula que P9 deja en `ex07`, movida a la librería y exportada.
       - `IdempotentActionLog` guarda `_approvals: dict[str, Approval]`. `_apply` la rellena cuando el registro trae la clave `approval` y la retira con `ABORTED`. `_record` acepta una aprobación opcional y la escribe como `"approval": {"approver": …, "approved_at": …, "content_hash": …}`.
       - `execute_package`, con las reglas del apartado 1, y `approval_of(action_id) -> Approval | None`.
       - `compact()` (P6) escribe la clave `approval` de cada acción que la tenga.
     - `examples/ex07_research_graph_pipeline/main.py`: `publish` y `publication_id` se retiran; `run_demo` llama a `log.execute_package(package, published.append, Approval("revisor de guardia", <fecha fija de la demostración>, package.artifact.content_hash))`.
     - `benchmarks/eval_workflows.py` (líneas 18 y 82-91): usa `package_action_id` y `execute_package`.
  4. **Tests.**
     - Cambian `tests/test_examples.py:157` y `:169-171`: usan `package_action_id` y `execute_package`; el caso sin aprobación sigue esperando `PermissionError`.
     - Nuevos, en `tests/test_plan_03.py`: `test_p7_package_requiring_approval_is_refused_without_one`, `test_p7_approval_for_other_content_is_refused`, `test_p7_approval_is_recorded_and_survives_reopen_and_compact`, `test_p7_aborted_action_forgets_its_approval_and_bad_approval_is_an_integrity_error` y `test_p7_package_without_requirement_runs_without_approval`.
     - Arnés de reversiones: la mutación `02-P20` ([reversiones.py:125](01-sondas/reversiones.py#L125)) pasa a apuntar a la condición de `execute_package`.
     - **Aceptación:** `pytest tests/test_plan_03.py tests/test_examples.py -k "p7_ or ex07"` pasa y `python -m benchmarks.eval_workflows` termina con código 0.
  5. **Documentación.**
     - [README.md:37](../../README.md#L37): «*Example:* `ex07`, which publishes through `IdempotentActionLog.execute_package()`. *Yours:* who approves and how the approval is obtained.»
     - [README.md:93](../../README.md#L93), última frase: «`requires_human_approval` travels in the package and `IdempotentActionLog.execute_package()` enforces it: the effect runs only with an `Approval` that names the artifact's content hash, and the approval is recorded with the action in the WAL.»
     - `claude.md` ([claude.md:17](../../claude.md#L17)): la misma frase, tras la de `derive_action_id()`. `Approval` se añade a la lista de contratos de Briah en README ([README.md:58](../../README.md#L58)). En `claude.md`, la frase de `requires_human_approval` está en la línea 15 y la de `derive_action_id()` en la 17: las dos se ponen al día.
  - **Cierre.** Verificado contra `graph.py:329`, `ex07 main.py:157-174`, `test_architecture.py:27-30` y `sinks.py:358-373`. Con la decisión del titular no queda nada abierto.
- **Estado:** IMPLEMENTADO

#### P8. `redo()` no vuelve a ejecutar el efecto externo de un despacho
- **Evidencia:** `redo()` llama a `before_commit` y no a `external_materialize` ([engine.py:643-651](../../src/sfa/yetzirah/engine.py#L643-L651)), que es un argumento de cada despacho y no un *hook* del motor. La consecuencia para quien combina `undo()` con compensación y después `redo()` no está medida.
- **Daño:** camino abierto, medido en la ampliación (apartado 1): tras `undo()` con compensación y `redo()`, el estado afirma un efecto que el mundo exterior no tiene.
- **Sesgo:** optimista.
- **Falsación:** una sonda que haga despacho con efecto externo, `undo()` con compensación y `redo()`, y compare el estado publicado con el efecto.
- **Remedio (medición primero):** la sonda decide si es un defecto, una restricción que documentar o nada.
- **Ampliación:**
  1. **Challenge.** Medido ([`sonda_local.out`](03-sondas/sonda_local.out), sección P8), con un despacho, un `undo()` cuya compensación retira el efecto y un `redo()`:
     - Efecto en `external_materialize`: el estado dice 5 y el mundo exterior está vacío. **Divergen.**
     - Efecto en `before_commit` o en `maljut_sink`: coinciden, porque `redo()` los vuelve a ejecutar ([engine.py:650-658](../../src/sfa/yetzirah/engine.py#L650-L658)).

     **Daño:** camino abierto. En el repositorio nadie llega a él: `SwarmOrchestrator` pasa `external_materialize` y compensa en `on_undo`, pero expone `rollback()` y no `redo()` ([reconciler.py:260-262](../../src/sfa_ai/reconciler.py#L260-L262)). Lo recorre quien use el motor directamente con las tres piezas. **Sesgo:** optimista: el estado afirma un efecto que no existe.

     Documentar la restricción no basta: quien quiera repetir su efecto en un `redo()` solo puede hacerlo antes o después de la llamada, fuera de `_io_lock`. Después, los lectores ven un estado sin materializar, que es lo que el commit en dos fases prohíbe; antes, si `redo()` devuelve `False`, queda un efecto huérfano. El remedio simétrico con el despacho es que `redo()` reciba el mismo argumento: `redo(external_materialize=…)` lo ejecuta en la fase 1, bajo `_io_lock` y antes de publicar. Guardar en el historial la función de cada despacho para repetirla sola retendría cierres con un contexto que ya pasó: se descarta.
  2. **Verificación.** El argumento es opcional: `redo()` sin él hace lo mismo que hoy, y la única llamada del repositorio (`tests/test_architecture.py:185`) no cambia. Si el efecto lanza, la excepción se propaga, el estado no se publica y la entrada sigue en el historial de `redo`, igual que un despacho cuyo `external_materialize` lanza. El descenso conserva su orden: `before_commit`, efecto externo, publicación y proyecciones. Quien llame a `redo()` sin el argumento tras un despacho que lo llevaba sigue obteniendo la divergencia: la documentación lo dice. Sin bloqueos.
  3. **Implementación** (en `src/sfa/yetzirah/engine.py`). La firma pasa a `def redo(self, external_materialize: Callable[[S], None] | None = None) -> bool:`. Tras la llamada a `before_commit` ([engine.py:650-651](../../src/sfa/yetzirah/engine.py#L650-L651)):
     ```python
     # Fase 1, como en un despacho: el efecto externo de este redo corre antes de publicar.
     if external_materialize is not None:
         external_materialize(next_state)
     ```
  4. **Tests.** Nuevos, en `tests/test_plan_03.py`:
     - `test_p8_redo_runs_the_external_effect_before_publishing`: despacho con efecto, `undo()` con compensación y `redo(external_materialize=efecto)`; dentro del efecto `engine.state` aún es el anterior, y al terminar el estado y el mundo exterior coinciden.
     - `test_p8_redo_with_failing_effect_publishes_nothing`: el efecto lanza; el estado sigue siendo el anterior y un `redo()` posterior devuelve `True`.
     - `test_p8_redo_without_effect_replays_only_engine_hooks`: sin el argumento, `before_commit` y `maljut_sink` se repiten y el efecto del despacho no.
     - Arnés de reversiones: una mutación que retira la llamada nueva.
     - **Aceptación:** `pytest tests/test_plan_03.py tests/test_architecture.py -k "p8_ or redo"` pasa.
  5. **Documentación.** En README ([README.md:19](../../README.md#L19)) y en `claude.md` ([claude.md:10](../../claude.md#L10)), tras la frase que describe qué pasa cuando `external_materialize` lanza: «`redo()` runs Phase 1 again: `before_commit` and the `external_materialize` passed to `redo()`. A dispatch's own `external_materialize` is not stored; pass the effect to `redo()` when the undone dispatch carried one.»
  - **Cierre.** Verificado contra `engine.py:643-659` y `reconciler.py:260-262` y con la sonda. Queda determinado lo que el esqueleto dejaba «por determinar»: camino abierto de sesgo optimista. No queda nada abierto.
- **Estado:** IMPLEMENTADO

### 1.4 Hallazgos de la ampliación

#### P9. El identificador de publicación de `ex07` no incluye el contenido del artefacto
- **Evidencia:** `publication_id` deriva el identificador del hash del contrato, el nombre del artefacto y su versión ([ex07 main.py:157-159](../../examples/ex07_research_graph_pipeline/main.py#L157-L159)). Medido ([`sonda_local.out`](03-sondas/sonda_local.out), sección P9): dos corridas con el mismo contrato y un corpus distinto producen artefactos con distinto `content_hash`, la misma versión (1) y **el mismo** `publication_id`. Apareció al ampliar P7.
- **Daño:** camino abierto. La demostración usa un log temporal nuevo en cada ejecución ([ex07 main.py:188-189](../../examples/ex07_research_graph_pipeline/main.py#L188-L189)). Quien copie el ejemplo sobre un log persistente no publicará la segunda corrida, y `publish` le devolverá `False`, que es la respuesta de «ya estaba publicado».
- **Sesgo:** optimista: se da por publicado un contenido que nunca salió.
- **Falsación:** que dos paquetes con el mismo contrato y contenido distinto reciban identificadores distintos, y el mismo paquete, el mismo.
- **Remedio (ejemplo):** incluir el `content_hash` del artefacto en el identificador.
- **Ampliación:**
  1. **Challenge.** `derive_action_id(run_id, node_id, artifact_version, tool_call_index)` identifica una acción dentro de una corrida ([sinks.py:336-339](../../src/sfa/assiah/sinks.py#L336-L339)), y `ex07` le pasa como `run_id` el hash del contrato, que identifica el contrato y no la corrida. El contenido aprobado es lo que distingue una publicación de otra: entra en el `run_id`. `derive_action_id` no cambia: su contrato documentado sigue siendo cierto.
  2. **Verificación.** El identificador de un mismo paquete sigue siendo estable tras una caída: `content_hash` es canónico y estable entre procesos (plan 02, P18). `benchmarks/eval_workflows.py` usa `publication_id` solo a través de la función ([eval_workflows.py:82](../../benchmarks/eval_workflows.py#L82) y `:89`): no cambia. Si P7 se desbloquea, la misma fórmula pasa a la librería como `package_action_id`. Sin bloqueos.
  3. **Implementación** (en `examples/ex07_research_graph_pipeline/main.py`). El cuerpo de `publication_id` pasa a `return derive_action_id(f"{package.contract_hash}:{package.artifact.content_hash}", package.artifact.artifact_id, package.artifact.version, 0)`, y su docstring a «Identificador del efecto externo: el mismo paquete da el mismo id tras una caida; otro contenido da otro id.»
  4. **Tests.** Nuevo `tests/test_examples.py::test_ex07_publication_id_depends_on_content`: dos corridas de `build_pipeline` con el corpus de la demostración dan el mismo identificador, y una con otro corpus da uno distinto. Arnés de reversiones: una mutación que devuelve la fórmula anterior. **Aceptación:** `pytest tests/test_examples.py -k ex07` pasa y `python -m benchmarks.eval_workflows` termina con código 0.
  5. **Documentación.** README y `claude.md` no describen `publication_id` (`grep -n publication_id README.md claude.md`: 0 líneas): no cambian.
  - **Cierre.** Verificado contra `ex07 main.py:157-159` y con la sonda. No queda nada abierto.
- **Estado:** IMPLEMENTADO

---

## 2. Propuestas que piden una decisión del titular antes de ser puntos

- **Un segundo paquete opcional de adaptadores para Assiah** (analizador SQL real, persistencia sobre una base de datos, ejecución aislada en microVM). El núcleo seguiría sin dependencias; el paquete nuevo las tendría. Es una decisión de producto.
  - **Recomendación:** que siga siendo una propuesta. Un segundo paquete duplica lo que hay que mantener (gate, versiones, control de publicación) y ningún integrador lo ha pedido. El README ya nombra el equivalente de producción de cada pieza en su tabla de endurecimiento ([README.md:180-187](../../README.md#L180-L187)). Se convierte en punto cuando exista un primer caso real que lo necesite.
- **Alias de nomenclatura** junto a los nombres sefiróticos, para equipos que prefieran términos convencionales. Toca la identidad del proyecto.
  - **Recomendación:** no hacerlo. Dos nombres para cada símbolo duplican la superficie pública y obligan a elegir cuál aparece en trazas y errores. La traducción ya está en la documentación: la tabla de capas del README tiene la columna «Classical Equivalent» ([README.md:55-60](../../README.md#L55-L60)).

---

## 3. Decisiones y mediciones que solo puede dar el titular

| Punto | Qué hace falta | Recomendación |
| :-- | :-- | :-- |
| P1 y P2 | Repetir el gate en Windows sobre el commit de implementación y dejar la salida en `docs/plans/03-sondas/gate-win11.out` | Con el mismo protocolo de las mediciones del plan 02; el sello espera a esa salida |
| P2 | La carpeta `data/` que ya existe en su árbol de trabajo | Borrarla: es salida de demostración, git la ignora y los ejemplos dejan de usarla |
| §2 | Decidir si las dos propuestas pasan a ser puntos | Ninguna de las dos, por lo dicho en el §2 |
| Versión | Qué versión lleva el código tras este plan | `1.3.0`, en un commit propio tras el sello: el plan añade API pública y endurece el guard SQL |

**Decisiones ya tomadas.**

- 2026-12-23: el titular ejecuta la sonda de `reasoning_effort` con su clave (P4) y adopta el diseño de la aprobación humana escrito en P7.
- 2026-12-23: el titular acepta que el nombre de su cuenta de Windows quede en las tres versiones antiguas de `gate-win11.out` que conserva el historial (`dd9e8a3`, `c7a556d`, `ea5450c`). El historial no se reescribe.

---

## 4. Orden propuesto

**P1 → P3 → P8 → P9 → P2 → P5 → P6 → P7 → P4.**

- P1 va primero: es el único con fecha.
- P3, P8 y P9 corrigen un sesgo optimista y van antes que las mejoras.
- P7 va después de P6 y de P9: su compactación conserva la aprobación y su identificador es el de P9.
- P4 va el último: son dos líneas de tipo y no condiciona a ningún otro.
- Cada punto con código añade su mutación al arnés de reversiones ([`reversiones.py`](01-sondas/reversiones.py)); las que el plan deja sin ancla (`P6-args`, `02-P16-case` y, con P7, `02-P20`) se ponen al día en el punto que las toca.

---

## 5. Registro de afirmaciones sin verificar

- Los valores `none` y `minimal` de `reasoning_effort` (P4): la API los enumera como admitidos en su mensaje de error; no se han probado con una llamada.
- Que la construcción del paquete falle a partir del 2027-02-18 (P1): lo afirma el aviso de `setuptools`; no se puede medir antes de esa fecha.
- Que `ex04` y `ex06` limpien su directorio temporal en Windows (P2): `ex07` y `ex08` lo hacen con el mismo patrón; lo confirmará el gate de Windows tras implementar.
- El comportamiento del guard SQL en motores que pliegan a mayúsculas los nombres sin comillas (P3): el conjunto verificado es SQLite 3, PostgreSQL 16 y MySQL 8.0.
- Que `benchmarks/eval_workflows.py` use un log nuevo en cada escenario (P9): no se leyó; el daño de P9 se describe solo para `ex07`.

---

## 6. Bloqueos abiertos

Ninguno. Los dos que dejó la ampliación se resolvieron el 2026-12-23: P4 con la medición del titular y P7 con su decisión.

---

## 7. Afirmaciones que se cayeron o se precisaron al ampliar

- **P6, esqueleto:** «cada acción deja dos registros» sugería una mejora de un factor 2. Medido: 9,4 veces, porque la compactación agrupa 256 registros por trama. *Lección:* el coste de abrir un WAL lo marcan las tramas, no los registros.
- **P8, esqueleto:** daño y sesgo «por determinar». Medido: camino abierto de sesgo optimista, y solo para el efecto que se pasa por despacho; `before_commit` y `maljut_sink` sí se repiten.
- **P3, esqueleto:** hablaba de la tabla. Medido: el nombre de la base de datos tiene el mismo hueco (`APP.users`).
- **P2, esqueleto:** daba el sesgo por neutro. Medido: la salida de `ex04` que enseña el README cambia con cada ejecución.
- **Al preparar la sonda del P2:** se daban por 9 los comandos de verificación del README. Son 10 (`sonda_local.out`, sección P2); el test exige «al menos 9».
- **P4, plan 02:** retiró `xhigh` y `max` del tipo por no poder medirlos. Medido con la clave del titular: la API los acepta, y rechaza un valor inventado. *Lección:* retirar lo no medido fue lo correcto mientras no había dato; un control negativo es lo que convierte «no dio error» en una medición.
- **Sonda del P9, primera versión:** dio «contenido distinto: False» porque modificaba un campo que `Source` no tiene. Corregida antes de usar el dato. *Lección:* una sonda que no cambia lo que dice cambiar confirma cualquier cosa; se comprueba primero que la entrada es distinta.

---

## 8. Informe de implementación (2026-12-23)

Implementado sobre `8972fa0`, en el orden del §4. Línea base: mypy sin errores en 52 ficheros, ruff limpio, `300 passed, 1 skipped`. Al cerrar: mypy sin errores en 53 ficheros, ruff limpio y **`315 passed, 1 skipped`** en Python 3.14 y en 3.12.

| Punto | Qué hace ahora | Cifra medida | Test que lo fija |
| :-- | :-- | :-- | :-- |
| P1 | `pyproject.toml` declara `license = "MIT"` con `setuptools>=77.0`. El control de publicación construye el paquete en modo `--release` | La construcción no emite `SetuptoolsDeprecationWarning` ni ningún `DeprecationWarning`; METADATA lleva `License-Expression: MIT` y `License-File: LICENSE` | Comprobación «el paquete se construye sin avisos de obsolescencia» de `control_publicacion.py` |
| P3 | El guard SQL compara `allowed_tables` literal y acepta un nombre sin comillas solo en minúsculas | En PostgreSQL 16.16 y MySQL 8.0.46: 0 vectores que un motor lee y el guard acepta ([`sonda_tabla_mayusculas_tras_p3.out`](03-sondas/sonda_tabla_mayusculas_tras_p3.out)); [`sonda_sql_motores.out`](03-sondas/sonda_sql_motores.out) es idéntica a la del plan 02 | `test_p3_*` (2) y `test_p16_quoted_table_with_other_case_is_rejected` |
| P8 | `redo(external_materialize=…)` ejecuta el efecto en la fase 1, antes de publicar | Dentro del efecto, `engine.state` es el anterior; si lanza, el estado no se publica | `test_p8_*` (3) |
| P9 | El identificador de publicación incluye el `content_hash` del artefacto | Mismo contrato y versión con contenido distinto: identificadores distintos | `test_ex07_publication_id_depends_on_content` |
| P2 | `ex04` y `ex06` ejecutan su demostración en un directorio temporal | `data/` conserva sus tamaños (13 384 y 21 762 bytes) tras dos pasadas del test y tras el gate completo en las dos versiones de Python | `test_readme_command_runs_as_written`, que compara el árbol antes y después de cada comando |
| P5 | `ToolSpec.optional_args`: los obligatorios tienen que estar y no entra nada sin declarar | Las llamadas rechazadas no llegan al `handler` ni gastan presupuesto | `test_p5_optional_argument_is_accepted_and_unknown_is_rejected` |
| P6 | `IdempotentActionLog.compact()` deja un registro por acción que consta | 9 registros → 4 en el test; la sonda de la ampliación midió 847,0 ms → 89,9 ms al abrir 20 000 acciones | `test_p6_*` (2) |
| P7 | `Approval` (Briah), `IdempotentActionLog.execute_package()`, `approval_of()` y `package_action_id()` (Assiah). `ex07` y el benchmark publican por la puerta de la librería | La aprobación ya consta en el WAL cuando corre el efecto, y sobrevive a reabrir y a compactar | `test_p7_*` (5) y `test_ex07_publication_requires_approval` |
| P4 | `reasoning_effort` admite `xhigh` y `max` | Los dos valores llegan al cuerpo de la petición; la API los aceptó en la sonda del titular | `test_p4_accepted_efforts_reach_the_payload` y mypy |

**Ficheros tocados.**

- Código: `pyproject.toml` (P1); `src/sfa_ai/guardrails.py` (P3); `src/sfa/yetzirah/engine.py` (P8); `src/sfa_ai/harness.py` (P5); `src/sfa/assiah/sinks.py` (P6, P7); `src/sfa/briah/contracts.py` y `src/sfa/__init__.py` (P7); `src/sfa_ai/adapters.py` (P4).
- Ejemplos y benchmark: `ex04` y `ex06` (P2); `ex07` (P9, P7); `benchmarks/eval_workflows.py` (P7).
- Tests: `tests/test_plan_03.py` (nuevo, 14 tests); `tests/test_plan_02.py` (P3); `tests/test_examples.py` (P9, P7); `tests/test_readme_commands.py` (P2).
- Documentación: `README.md` y `claude.md` (P3, P8, P5, P6, P7; P4 solo en `claude.md`).
- Sondas y arnés: `control_publicacion.py` (P1); `reversiones.py` (12 mutaciones nuevas y 3 puestas al día); salidas nuevas en [`03-sondas/`](03-sondas/).

**Comentarios que el cambio dejaba en falso y se reescribieron.**

- `guardrails.py`: «Un nombre entrecomillado distingue mayusculas: se compara tal cual» pasa a describir la comparación literal y la regla de las minúsculas (P3).
- `tests/test_plan_02.py:83`: «sin comillas, el motor lo pliega» pasa a «Sin comillas y con mayusculas: PostgreSQL la plegaria y MySQL en Linux leeria otra tabla» (P3).
- `harness.py`: el docstring de `ToolSpec` pasa de «argumentos exactos» a «argumentos declarados, obligatorios y opcionales» (P5).
- `ex07 main.py`: el comentario de la publicación nombra `execute_package` (P7).

**Arnés de reversiones.** Sobre una copia exportada del índice: 119 mutaciones, 0 sin detectar ([`reversiones.out`](03-sondas/reversiones.out)). P1 no tiene mutación porque su guarda es el control de publicación; P4 tampoco, porque es un tipo y lo guarda mypy.

**Precisiones hechas al plan durante la implementación.**

- P5: la frase «argument shape» aparece dos veces en el README (líneas 23 y 183), no una. Se pusieron al día las dos.
- P7: `contracts.py` no tiene `__all__`; `Approval` se exporta en `sfa/__init__.py`. Se añadió un quinto test (acción abortada y aprobación inválida en el log).
- P2: el tamaño de `data/` que cita la aceptación era el del momento de la ampliación; la carpeta siguió creciendo hasta que se aplicó el punto. La aceptación se comprobó con los tamaños de ese momento.
- P1: la comprobación nueva del control falla sobre `8972fa0`, que aún tenía la licencia en forma de tabla. Es el resultado esperado y muestra que la comprobación detecta el aviso.

**Citas de línea.** Las citas de línea de los apartados de ampliación describen el código anterior a la implementación (`8972fa0`); las de `ex07 main.py` del bloque `__main__` se pusieron al día porque el fichero se acortó.

**Queda abierto.**

- El gate de Windows sobre el commit de implementación (P1 y P2), del titular: salida en `docs/plans/03-sondas/gate-win11.out`.
- Las afirmaciones del §5.
- El plan se cierra con `/challenge-revision`.
