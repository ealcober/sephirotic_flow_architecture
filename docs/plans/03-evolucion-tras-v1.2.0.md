# 03 — Evolución tras la v1.2.0

- **Fecha:** 2026-12-23
- **Origen:** decisión del titular al cerrar el [plan 02](02-arreglos-y-pendientes-del-plan-01.md): lo que aquel dejó como defecto con fecha, como afirmación sin verificar o como mejora pasa a este plan.
- **Estado del documento:** esqueleto. Cada punto trae su evidencia, verificada contra el código sobre `71d78ea` (etiqueta `v1.2.0`); el challenge, la implementación, los tests y la documentación de cada uno se escriben con `/challenge-ampliar`.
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
- **Estado:** PENDIENTE

#### P2. El test de los comandos del README escribe en el repositorio
- **Evidencia:** `tests/test_readme_commands.py` lanza cada comando con `cwd` en la raíz. `ex04` y `ex06` escriben en `data/ledger.wal` y `data/ai_ledger.wal` ([ex04 main.py:159](../../examples/ex04_wal_resilient_ledger/main.py#L159), [ex06 main.py:206](../../examples/ex06_hybrid_ledger_ai_pipeline/main.py#L206)), y cada ejecución añade registros al mismo fichero. `data/` está en `.gitignore`. Medido el 2026-12-23: los dos ficheros pesan 11 568 y 18 810 bytes tras las corridas de esta fecha.
- **Daño:** camino abierto: el test depende de un estado que arrastra de corridas anteriores, y esos ficheros crecen sin límite.
- **Sesgo:** neutro hoy: los dos ejemplos terminan con `exit=0` sobre un log ya existente.
- **Falsación:** que ejecutar la suite dos veces deje el árbol del repositorio igual que estaba, también en lo ignorado por git.
- **Remedio (test o ejemplos):** a decidir en el challenge: que los ejemplos escriban en un directorio temporal cuando se lanzan sin argumentos, o que el test los ejecute en una copia.
- **Estado:** PENDIENTE

### 1.2 Afirmaciones sin verificar que necesitan una medición

#### P3. En MySQL sobre Linux, una tabla que solo difiera en mayúsculas de una permitida pasaría el guard
- **Evidencia:** el guard compara en minúsculas el nombre de una tabla no entrecomillada ([guardrails.py:1195](../../src/sfa_ai/guardrails.py#L1195)). La revisión del plan 02 midió que MySQL 8.0.46 distingue mayúsculas en los nombres de CTE; que también las distinga en los nombres de tabla es lo esperable en Linux, pero no está medido.
- **Daño:** camino abierto, y exige que exista una tabla así (`USERS` junto a `users`) con datos que no deban leerse.
- **Sesgo:** optimista.
- **Falsación:** una sonda en MySQL real con las dos tablas: o el motor las trata como la misma, y el punto se cae, o las distingue y el guard tiene que rechazar la que no está en la lista.
- **Remedio (medición, y código si se confirma):** repetir `sonda_sql_motores.py` con ese vector. Comparar siempre la grafía exacta rechazaría consultas legítimas en PostgreSQL, que pliega a minúsculas: el challenge decide.
- **Estado:** PENDIENTE

#### P4. Los valores `xhigh` y `max` de `reasoning_effort` se retiraron sin medirlos
- **Evidencia:** el plan 02 (P10) los retiró del tipo porque no había clave para medirlos. `docs/plans/02-sondas/sonda_reasoning_effort.py` está lista: hace tres llamadas reales y pequeñas.
- **Daño:** ninguno: el tipo admite hoy solo lo verificado. Si la API los acepta, se está ofreciendo menos de lo posible.
- **Sesgo:** conservador.
- **Falsación:** la salida de la sonda con la clave del titular.
- **Remedio (medición del titular):** ejecutar la sonda; los valores que la API acepte vuelven al tipo.
- **Estado:** PENDIENTE

### 1.3 Mejoras

No son defectos: el sistema hace lo que su documentación dice.

#### P5. `ToolSpec` no admite argumentos opcionales
- **Evidencia:** `HarnessPolicyGate.invoke` exige que el conjunto de argumentos sea exactamente el declarado ([harness.py:71](../../src/sfa_ai/harness.py#L71)).
- **Daño:** una herramienta con un parámetro opcional hay que declararla dos veces o hacerlo obligatorio.
- **Sesgo:** conservador: es una interfaz estrecha a propósito.
- **Falsación:** que una herramienta declare argumentos opcionales y la puerta siga rechazando cualquier argumento no declarado.
- **Remedio (código):** un campo de argumentos opcionales en `ToolSpec`.
- **Estado:** PENDIENTE

#### P6. `IdempotentActionLog` no se puede compactar
- **Evidencia:** `WriteAheadLogSink` tiene `compact` ([sinks.py:283](../../src/sfa/assiah/sinks.py#L283)); `IdempotentActionLog` ([sinks.py:342](../../src/sfa/assiah/sinks.py#L342)) no lo usa: cada acción deja dos registros para siempre y el registro se relee entero al abrir.
- **Daño:** un servicio de larga vida abre cada vez más despacio.
- **Sesgo:** neutro.
- **Falsación:** que, tras compactar, las acciones resueltas ocupen un registro cada una y las que siguen en duda conserven su estado.
- **Remedio (código):** una operación de compactación que conserve el estado de cada acción.
- **Estado:** PENDIENTE

#### P7. La aprobación humana solo la hace cumplir el ejemplo
- **Evidencia:** la librería copia `require_human_approval` al paquete ([graph.py:329](../../src/sfa/yetzirah/graph.py#L329)) y quien la aplica es `ex07.publish` ([ex07 main.py:172](../../examples/ex07_research_graph_pipeline/main.py#L172)). La documentación lo dice así.
- **Daño:** cada integrador tiene que escribir su propia puerta.
- **Sesgo:** neutro.
- **Falsación:** que la librería ofrezca una forma de ejecutar un efecto que se niegue sin una aprobación registrada.
- **Remedio (código):** exige decidir cómo se representa una aprobación (quién, cuándo, sobre qué paquete): **decisión del titular** antes de ampliar.
- **Estado:** PENDIENTE

#### P8. `redo()` no vuelve a ejecutar el efecto externo de un despacho
- **Evidencia:** `redo()` llama a `before_commit` y no a `external_materialize` ([engine.py:643-651](../../src/sfa/yetzirah/engine.py#L643-L651)), que es un argumento de cada despacho y no un *hook* del motor. La consecuencia para quien combina `undo()` con compensación y después `redo()` no está medida.
- **Daño:** por determinar.
- **Sesgo:** por determinar.
- **Falsación:** una sonda que haga despacho con efecto externo, `undo()` con compensación y `redo()`, y compare el estado publicado con el efecto.
- **Remedio (medición primero):** la sonda decide si es un defecto, una restricción que documentar o nada.
- **Estado:** PENDIENTE

---

## 2. Propuestas que piden una decisión del titular antes de ser puntos

- **Un segundo paquete opcional de adaptadores para Assiah** (analizador SQL real, persistencia sobre una base de datos, ejecución aislada en microVM). El núcleo seguiría sin dependencias; el paquete nuevo las tendría. Es una decisión de producto.
- **Alias de nomenclatura** junto a los nombres sefiróticos, para equipos que prefieran términos convencionales. Toca la identidad del proyecto.

---

## 3. Decisiones y mediciones que solo puede dar el titular

| Punto | Qué hace falta |
| :-- | :-- |
| P1 | Repetir el gate en Windows tras el cambio de empaquetado |
| P4 | Ejecutar la sonda con su clave de la API |
| P7 | Decidir cómo se representa una aprobación |
| §2 | Decidir si las dos propuestas pasan a ser puntos |

---

## 4. Orden propuesto

**P1 → P2 → P3 → P8 → P4 → P5 → P6 → P7.**

- P1 va primero: es el único con fecha.
- P3 y P8 empiezan por una medición, que decide si hay algo que implementar.
- P4 y P7 esperan al titular.

---

## 5. Registro de afirmaciones sin verificar

- Que MySQL en Linux distinga mayúsculas en los nombres de tabla (P3): medido solo para los nombres de CTE.
- La consecuencia de `redo()` tras una compensación (P8).

---

## 6. Bloqueos abiertos

Ninguno.
