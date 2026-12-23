# 04 — Hallazgos tras la v1.3.0

- **Fecha:** 2026-12-24
- **Origen:** recorrido de la documentación visible con `/champliar-docs` sobre `2c29859` (etiqueta `v1.3.0`): whitepaper, `README.md`, `claude.md`, `CITATION.cff` y los diagramas. Lo que apareció y no es una edición de documentación pasa a este plan, junto con lo que el [plan 03](03-evolucion-tras-v1.2.0.md) dejó en su registro de afirmaciones sin verificar.
- **Estado del documento:** esqueleto. Cada punto trae su evidencia, verificada contra el código o medida en esta fecha; el challenge, la implementación, los tests y la documentación de cada uno se escriben con `/challenge-ampliar`.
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
- **Estado:** PENDIENTE

#### P2. El README remite a un canal de vulnerabilidades que no está activado
- **Evidencia:** el README dice «Report vulnerabilities through GitHub's private vulnerability reporting» ([README.md:189](../../README.md#L189)). Medido el 2026-12-24 con `gh api repos/<repositorio>/private-vulnerability-reporting`: HTTP 404, con el repositorio en privado. El mismo día, `security_and_analysis` es `null`: ni la detección de secretos ni la protección de *push* están activas.
- **Daño:** camino abierto que pasa a ser daño al publicar: quien encuentre un fallo no tendría un canal privado y lo que le queda es una incidencia pública.
- **Sesgo:** optimista: el README promete un canal.
- **Falsación:** que ese punto de la API devuelva `{"enabled": true}` con el repositorio público.
- **Remedio (acción del titular):** al cambiar la visibilidad, activar en la configuración de seguridad el aviso privado de vulnerabilidades, la detección de secretos y la protección de *push*. El punto se cierra con la salida de la API.
- **Estado:** PENDIENTE

#### P3. Ningún test ejecuta los bloques de Python del README
- **Evidencia:** `tests/test_readme_commands.py` extrae y ejecuta solo las líneas `python …` del bloque `bash` de verificación ([test_readme_commands.py:29](../../tests/test_readme_commands.py#L29)). El README tiene además 2 bloques `python`. Medido el 2026-12-24: el del grafo se ejecuta y sus `assert` pasan; el del enjambre se ejecuta entero salvo `execute_goal`, que llama a la red.
- **Daño:** camino abierto: un cambio de firma puede dejar en falso el primer código que copia quien llega al repositorio, sin que falle nada.
- **Sesgo:** neutro hoy: los dos bloques funcionan.
- **Falsación:** que un test falle cuando un bloque `python` del README deja de ejecutarse.
- **Remedio (test):** ejecutar los bloques tal como están escritos, con un transporte falso solo en la llamada de red.
- **Estado:** PENDIENTE

#### P4. El whitepaper no tiene fuente editable ni lo vigila el control de publicación
- **Evidencia:** `docs/paper/SFA_English_Whitepaper_v1.3.0.docx` es el único binario del repositorio y se actualiza sustituyendo texto dentro de su XML. El control comprueba la versión en `CITATION.cff`, en el README y en `claude.md` ([control_publicacion.py:83-85](02-sondas/control_publicacion.py#L83-L85)) y del whitepaper solo que sea el único binario ([control_publicacion.py:74](02-sondas/control_publicacion.py#L74)). Medido en este recorrido sobre la edición 1.2.0: no nombraba `lock_dir`, que el código tiene desde el plan 02, ni lo que añadió el plan 03.
- **Daño:** hubo daño, documental: la etiqueta `v1.2.0` salió con un whitepaper que describía menos de lo que el código hacía.
- **Sesgo:** conservador: omitía, no afirmaba nada falso.
- **Falsación:** que el control falle cuando el nombre o el título del whitepaper no llevan la versión de `pyproject.toml`.
- **Remedio (control, y una decisión):** una comprobación de versión en el control. Tener una fuente en texto de la que generar el `.docx` es una **decisión del titular**: quita la edición a mano y añade una herramienta de documentación.
- **Estado:** PENDIENTE

### 1.2 Afirmaciones sin verificar que necesitan una medición

#### P5. La `v1.3.0` no está medida en Windows
- **Evidencia:** el gate de Windows del plan 03 se ejecutó sobre `a8d4da2`, anterior a las correcciones de su revisión (P11 y los remedios de P6 y P7), y con el repositorio en el sistema de ficheros de WSL accedido desde Windows ([plan 03, §9](03-evolucion-tras-v1.2.0.md)). El README declara verificados en Windows 11 el WAL y `ZeroGCBuffer`, que no cambian desde su medición en un clon NTFS.
- **Daño:** ninguno conocido: las correcciones posteriores no usan nada propio de una plataforma.
- **Sesgo:** por determinar.
- **Falsación:** el gate completo sobre la etiqueta `v1.3.0`, desde un clon en NTFS, con Python 3.12 y 3.14.
- **Remedio (medición del titular):** repetir el protocolo del plan 03 sobre la etiqueta.
- **Estado:** PENDIENTE

#### P6. Los valores `none` y `minimal` de `reasoning_effort` no están medidos
- **Evidencia:** la API los enumera como admitidos en su mensaje de error ([`sonda_reasoning_effort.out`](03-sondas/sonda_reasoning_effort.out)); el tipo admite `low`, `medium`, `high`, `xhigh` y `max`. La sonda prueba cuatro valores ([sonda_reasoning_effort.py:27](02-sondas/sonda_reasoning_effort.py#L27)).
- **Daño:** ninguno: el tipo admite solo lo medido.
- **Sesgo:** conservador.
- **Falsación:** la sonda con los dos valores añadidos y la clave del titular.
- **Remedio (medición del titular):** los valores que la API acepte con un plan entran en el tipo.
- **Estado:** PENDIENTE

#### P7. El guard SQL no está verificado en motores que pliegan a mayúsculas
- **Evidencia:** la regla de `allowed_tables` (literal, y sin comillas solo en minúsculas) está medida en PostgreSQL 16, MySQL 8.0 y SQLite 3, y el README nombra ese conjunto ([README.md:184](../../README.md#L184)). En un motor que pliega a mayúsculas, `users` sin comillas designa la tabla `USERS`.
- **Daño:** ninguno dentro del conjunto declarado.
- **Sesgo:** por determinar fuera de él.
- **Falsación:** una sonda en un motor de ese tipo, o una frase en el README que declare la restricción.
- **Remedio (documentación o medición):** el challenge decide: declarar la restricción es barato y medir exige un motor que no está en los repositorios de paquetes de la máquina.
- **Estado:** PENDIENTE

### 1.3 Defectos menores

#### P8. `.gitignore` conserva una regla para `data/`, que ningún ejemplo escribe
- **Evidencia:** `data/` sigue en `.gitignore` ([.gitignore:10](../../.gitignore#L10)). `ex04` y `ex06` ejecutan su demostración en un directorio temporal desde el plan 03, y el test del README falla si un comando deja un fichero en el repositorio.
- **Daño:** ninguno: es configuración sin efecto en un clon nuevo. En un árbol que aún tenga la carpeta, la regla la oculta.
- **Sesgo:** neutro.
- **Falsación:** que `git status --porcelain --ignored` no liste `data/` y `.gitignore` no la nombre.
- **Remedio (configuración):** retirar la línea cuando el titular borre su carpeta.
- **Estado:** PENDIENTE

---

## 2. Decisiones y mediciones que solo puede dar el titular

| Punto | Qué hace falta | Recomendación |
| :-- | :-- | :-- |
| P2 | Activar el aviso privado de vulnerabilidades, la detección de secretos y la protección de *push* | Hacerlo en el mismo momento del cambio de visibilidad: el README ya promete el canal |
| P4 | Decidir si el whitepaper pasa a generarse desde una fuente en texto | Sí, cuando vuelva a cambiar: dos ediciones seguidas han exigido cirugía sobre el XML, y la fuente en texto se puede revisar en un *diff* |
| P5 | Gate de Windows sobre `v1.3.0` desde un clon NTFS | Hacerlo sin prisa: no bloquea la publicación |
| P6 | La sonda de `reasoning_effort` con dos valores más | Solo si se van a usar; el punto no tiene daño |
| P8 | Borrar la carpeta `data/` de su árbol de trabajo | Borrarla: es salida de demostración |

Las dos propuestas del plan 03 (un paquete opcional de adaptadores y alias de nomenclatura) siguen en su §2, con la recomendación de no convertirlas en puntos.

---

## 3. Orden propuesto

**P1 → P3 → P4 → P7 → P8 → P2 → P5 → P6.**

- P1 va primero: es el único de sesgo optimista dentro del código.
- P3 y P4 son guardas: evitan que la documentación visible vuelva a desfasarse.
- P2, P5 y P6 esperan al titular.

---

## 4. Registro de afirmaciones sin verificar

- El comportamiento de `IdempotentActionLog` con dos procesos (P1): medido con dos instancias en un proceso; el caso de dos procesos se infiere.
- Que el aviso privado de vulnerabilidades esté disponible para este repositorio al hacerlo público (P2): la API devuelve 404 en privado, que es también lo que devuelve cuando la función no está activada.
- Que el whitepaper editado se abra igual en Microsoft Word: validado contra el esquema y convertido a PDF con LibreOffice (6 páginas); no se abrió con Word.

Quedó verificada en este recorrido una afirmación que el plan 03 dejó sin leer: `benchmarks/eval_workflows.py` usa un log nuevo por escenario, en un directorio temporal ([eval_workflows.py:108-115](../../benchmarks/eval_workflows.py#L108-L115)).

---

## 5. Bloqueos abiertos

Ninguno.
