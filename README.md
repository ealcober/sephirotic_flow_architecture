# Sephirotic Flow Architecture (SFA)

[![Python](https://img.shields.io/badge/Python-3.12%2B%20%7C%20mypy%20--strict-blue.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-0%20External%20%7C%20Stdlib%20Only-brightgreen.svg)](#ejemplos-ejecutables-y-verificación-local)
[![Memory Model](https://img.shields.io/badge/Memory-Zero--GC%20%7C%205.47x%20Speedup-success.svg)](#benchmarks-zero-gc-vs-python-heap)
[![Formalism](https://img.shields.io/badge/Math-Category%20Theory%20%7C%20Banach%20Fixed--Point-purple.svg)](#macro-arquitectura-las-4-capas-concéntricas-olamot)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Sephirotic Flow Architecture (SFA)** es un patrón arquitectónico híbrido de grado industrial que sintetiza **Clean Architecture**, **CQRS** (*Command Query Responsibility Segregation*) y **Flujo Unidireccional de Estado** sobre una topología de Grafo Dirigido Acíclico (DAG) de **4 capas concéntricas** (*Olamot*), **3 columnas de control** (*Kavim*), exactamente **10 nodos funcionales indexables `0..9`** (*Sefirot*), **1 bus contextual efímero transversal** (*Daát*) y **22 canales de transformación bidireccional** (*Netivot / ROTA*).

Implementado íntegramente sobre la **biblioteca estándar de Python 3.12+** (cero dependencias de terceros en producción), SFA resuelve el trilema entre **creatividad estocástica, seguridad determinista y rendimiento en tiempo real** para sistemas concurrentes críticos, simulaciones a **60+ FPS** y **Enjambres Multi-Agente de IA**.

> **Especificación Técnica Completa (Whitepaper):** Consulta el documento formal en [`docs/paper/Arquitectura_Sefirotica_Final_Definitiva.docx`](docs/paper/Arquitectura_Sefirotica_Final_Definitiva.docx).

---

## ¿Por qué SFA? Ventajas Arquitectónicas

1. **Determinismo Absoluto y Convergencia Matemática:** Separa estrictamente la generación optimista o estocástica de cambios (*Jésed*) de su validación mediante invariantes formales (*Guevurá*). Mediante contracción métrica (Teorema del Punto Fijo de Banach), toda mutación converge hacia un único estado consolidado e inmutable (*Tiféret*), erradicando las condiciones de carrera (*race conditions*).
2. **Trazabilidad Bidireccional (Protocolo ROTA):** Los 22 senderos de comunicación operan como **11 pares de middlewares inversos** (`forward` / `backward`). Cada transformación descendente posee su inversa exacta ascendente, habilitando auditoría forense, *Time-Travel Debugging* y *rollbacks* atómicos sin pérdida de datos.
3. **Hiperescalabilidad Fractal (Zero-GC Superposition):** Cada nodo funcional puede anidar recursivamente una instancia completa de la arquitectura (orden $N$) sin provocar explosión combinatoria en memoria RAM ($O(10^N)$). Todos los subárboles operan sobre vistas contiguas de memoria compartida (`multiprocessing.shared_memory.SharedMemory` + `memoryview`) indexadas por desplazamientos *bitwise*, eliminando asignaciones dinámicas en el *heap* (**5.47x** de aceleración medida).
4. **Control de Alucinaciones en IA Agéntica (`sfa_ai`):** Aísla los modelos generativos (como **GPT-6.1 Sol** vía Responses API o modelos locales en Ollama/vLLM) en la columna expansiva y los somete a *guardrails* deterministas AST/SQL/dominio en la columna restrictiva. Un middleware efímero de asimilación de entropía (*Daát / Shin*) intercepta los rechazos de validación y fuerza ciclos acotados de autocorrección antes de autorizar cualquier efecto físico (*Tool Calling*).

---

## Macro-Arquitectura: Las 4 Capas Concéntricas (*Olamot*)

El sistema impone una regla estricta de dependencia hacia el interior (*Dependency Rule*): las capas externas conocen y dependen de las internas, pero las capas internas jamás importan ni dependen de las externas.

| Mundo (Capa SFA) | Rol de Ingeniería | Responsabilidad y Pureza | Equivalente Clásico |
| :--- | :--- | :--- | :--- |
| **1. Atziluth** *(Arquetipo)* | **Núcleo de Invariantes** | Axiomas matemáticos puros, constantes inmutables y reglas del dominio. Cero estado mutable y cero I/O. | Domain Entities / Pure Core |
| **2. Briah** *(Creación)* | **Modelado y Esquemas** | Contratos de datos (`Protocol`), parsers estrictos y validación estructural de señales de entrada. | Use Cases / Schema Validators |
| **3. Yetzirah** *(Formación)* | **Orquestación y Estado** | Motor de mutaciones, resolución de restricciones, *store* central (*Tiféret*) y *buffers* de proyección. | State Store / Application Logic |
| **4. Assiah** *(Acción)* | **Infraestructura e I/O** | Renderizado (DOM, Canvas/WebGL), persistencia física (*Write-Ahead Log* con `fsync`), red y captura de eventos. | Adapters / UI / Infrastructure |

---

## Topología de Flujo: 10 Sefirot (`0..9`) + Bus Efímero *Daát*

Conforme al axioma estructural (*«diez y no nueve, diez y no once»*) y a la alineación de memoria contigua, el sistema contiene **exactamente 10 nodos persistentes indexados de `0` a `9`**. **Daát** (*El Abismo*) no es una undécima Sefirá: es un **bus contextual transversal efímero** (`contextvars.ContextVar`) que existe únicamente durante el ciclo de despacho, inyecta dependencias aisladas por hilo/corrutina, aloja el reconciliador **Shin** (*YHSVH*) y se destruye al finalizar la ejecución.

```text
[CAPA 1: NÚCLEO DE INVARIANTES - ATZILUTH]
┌───────────────────────────────────┐
│  0. KÉTER (Root Intent Dispatcher)│ ──► Punto de entrada único de Intenciones (Intents)
└───────────────────────────────────┘
                 │
[CAPA 2: MODELADO Y ESQUEMAS - BRIAH]
                 ▼
┌───────────────────────────────────┐      ┌───────────────────────────────────┐
│  1. JOJMÁ (Raw Event Stream)      │ ───► │  2. BINÁ (Schema & Parser)        │
│  Ingesta señales crudas           │      │  Normaliza y tipa el dato         │
└───────────────────────────────────┘      └───────────────────────────────────┘
                                                            │
[BUS TRANSVERSAL EFÍMERO - FRONTERA BRIAH / YETZIRAH]        ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  DAÁT / SHIN (ContextVar Bus & Harmonic Entropy Reconciler - YHSVH)          │
│  Inyecta dependencias aisladas por hilo/corrutina y absorbe fallos de        │
│  validación (Self-Healing Loop) destruyéndose al finalizar el ciclo.         │
└──────────────────────────────────────────────────────────────────────────────┘
                 ┌──────────────────────────────────────────┐
                 ▼                                          ▼
[CAPA 3: ORQUESTACIÓN Y ESTADO - YETZIRAH]
┌───────────────────────────────────┐      ┌───────────────────────────────────┐
│  3. JÉSED (Optimistic Mutator)    │ ───► │  4. GUEVURÁ (Guardrails)          │
│  Propone estado candidato / LLM   │      │  Valida invariantes absolutos     │
└───────────────────────────────────┘      └───────────────────────────────────┘
                                                            │ (Si es válido)
                                                            ▼
                                           ┌───────────────────────────────────┐
                                           │  5. TIFÉRET (Core State Store)    │
                                           │  Single Source of Truth           │
                                           └───────────────────────────────────┘
        ┌───────────────────────────────────────────────────┼───────────────────────────────────────────────────┐
        ▼                                                   ▼                                                   ▼
┌───────────────────────────────────┐      ┌───────────────────────────────────┐      ┌───────────────────────────────────┐
│  6. NÉTSAJ (Fixed-Step Scheduler) │      │  7. HOD (Telemetry & Audit Log)   │      │  8. YESOD (ViewModel Buffer)      │
│  Simulación 60+ FPS y tareas async│      │  Serialización e historial Undo   │      │  Proyección desacoplada de GUI    │
└───────────────────────────────────┘      └───────────────────────────────────┘      └───────────────────────────────────┘
                                                                                                                │
[CAPA 4: INFRAESTRUCTURA E I/O - ASSIAH]                                                                        ▼
                                                                                               ┌───────────────────────────────────┐
                                                                                               │  9. MALJÚT (I/O Sink & Renderer)  │
                                                                                               │  DOM / WebGL / Network / WAL      │
                                                                                               └───────────────────────────────────┘
```

### Dinámica Bidireccional (Functores Adjuntos $F \dashv G$)

* **Flujo Descendente (*Relámpago de Luz* — $F$):** Una intención entra por **Kéter (0)**, se estructura en **Jojmá/Biná (1–2)**, recibe contexto efímero en **Daát**, genera una propuesta en **Jésed (3)** y supera los *guardrails* de **Guevurá (4)**. Si cumple los invariantes, cristaliza en **Tiféret (5)**, dispara tareas asíncronas en **Nétsaj (6)**, registra trazas en **Hod (7)**, proyecta el *ViewModel* en **Yesod (8)** y ejecuta I/O físico en **Maljút (9)**.
* **Flujo Ascendente (*Camino de Retorno* — $G$):** Un evento físico capturado en **Maljút (9)** se desacopla de la plataforma en **Yesod (8)**, se traduce a intención de dominio en **Tiféret (5)** y reingresa por **Kéter (0)** para iniciar un nuevo ciclo determinista.

---

## Uso Rápido: Enjambre Agéntico Anti-Alucinaciones (`GPT-6.1 Sol`)

El módulo `sfa_ai` conecta modelos de razonamiento (mediante `urllib.request` + `json`, sin SDKs externos) con validadores simbólicos deterministas en *Guevurá* y auto-corrección acotada en *Shin*:

```python
from sfa_ai import (
    AstCodeSafetyGuard,
    CompositeGuevuraGuard,
    SqlReadOnlyGuard,
    SwarmOrchestrator,
    ToolAllowlistGuard,
    build_gpt61_sol_planner,
)

# 1. Planificador en Jesed (3) usando OpenAI Responses API (gpt-6.1-sol)
planner = build_gpt61_sol_planner(reasoning_effort="medium")

# 2. Guardrails deterministas en Guevura (4)
guard = CompositeGuevuraGuard(
    rules=(
        ToolAllowlistGuard(frozenset({"sql_query", "python_exec"})),
        SqlReadOnlyGuard(),      # Bloquea DROP, DELETE, UPDATE, INSERT, ALTER...
        AstCodeSafetyGuard(),    # Analiza el AST y bloquea os, subprocess, eval, exec...
    )
)

# 3. Orquestador con reconciliacion acotada en Daat/Shin
swarm = SwarmOrchestrator(planner=planner, guard=guard, max_reflection_steps=3)
approved = swarm.execute_goal("Auditar usuarios activos sin modificar la base de datos")
```

Para entornos locales sin conexión a internet, basta con sustituir `build_gpt61_sol_planner()` por `build_local_ollama_planner(model="qwen2.5-coder:14b")`.

---

## Benchmarks: Zero-GC vs. Python Heap

Ejecutando `python benchmarks/bench_zero_gc.py` sobre una topología fractal de **3 niveles (30 nodos Sefiróticos)** durante **5,000 ticks**:

| Métrica | `ZeroGCBuffer` (`SharedMemory`) | Objetos Inmutables en Heap | Mejora |
| :--- | :--- | :--- | :--- |
| **Throughput** | **227,567 ticks/s** | 41,569 ticks/s | **5.47x más rápido** |
| **Latencia Media (`avg`)** | **4.39 µs** | 24.06 µs | **-81.7% latencia** |
| **Latencia Cola (`p99`)** | **13.26 µs** | 47.68 µs | **-72.2% jitter** |
| **Asignación en Heap (`tracemalloc`)** | **0 bytes** | 4,352 bytes | **Zero-GC real** |

---

## Estructura del Repositorio

```text
sephirotic_flow_architecture/
├── benchmarks/
│   └── bench_zero_gc.py                  # Comparativa de latencia y memoria Zero-GC vs Heap
├── docs/
│   └── paper/                            # Whitepaper técnico completo (v1.1.0 .docx)
├── examples/
│   ├── ex01_sudoku_kabbalistico/         # Motor de reglas, Shin y Undo/Redo ROTA
│   ├── ex02_ai_swarm_demo/               # Bloqueo de SQL/AST inseguro y convergencia Shin
│   ├── ex03_zero_gc_game_loop/           # Bucle fijo a 60 Hz con 0 bytes en heap
│   ├── ex04_wal_resilient_ledger/        # Libro mayor de partida doble con fsync WAL
│   ├── ex05_gpt61_sol_reconciliation/    # Suite multi-escenario (mock y --live GPT-6.1 Sol)
│   └── ex06_hybrid_ledger_ai_pipeline/   # Pipeline híbrido Agente IA + partida doble + WAL
├── src/
│   ├── sfa/                              # Núcleo arquitectónico organizado en los 4 Mundos
│   │   ├── atziluth/                     # Capa 1: Axiomas, índices 0..9 y constantes puras
│   │   ├── briah/                        # Capa 2: Protocolos ROTA, Shin y contratos
│   │   ├── yetzirah/                     # Capa 3: SephiroticEngine, Daát Bus y ZeroGCBuffer
│   │   └── assiah/                       # Capa 4: Adaptadores I/O y WriteAheadLogSink
│   └── sfa_ai/                           # Extensión agéntica (adapters, guardrails, reconciler)
├── tests/                                # Suite completa (34 archivos tipados, 19 tests)
├── CITATION.cff                          # Metadatos de citación académica
├── claude.md                             # Guía de arquitectura e invariantes para asistentes LLM
├── LICENSE                               # Licencia MIT
├── pyproject.toml                        # Configuración de paquete y mypy --strict
└── README.md
```

---

## Ejemplos Ejecutables y Verificación Local

Todos los ejemplos y pruebas funcionan sin API keys ni dependencias de red (los ejemplos `ex05` y `ex06` admiten además `--live` con `OPENAI_API_KEY` o `--ollama`):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 1. Verificación de tipado estático estricto (34 archivos) y suite de pruebas (19 tests)
mypy src tests examples benchmarks && pytest -v

# 2. Ejecución determinista de los 6 ejemplos de referencia
python examples/ex01_sudoku_kabbalistico/main.py
python examples/ex02_ai_swarm_demo/main.py
python examples/ex03_zero_gc_game_loop/main.py
python examples/ex04_wal_resilient_ledger/main.py
python examples/ex05_gpt61_sol_reconciliation/main.py
python examples/ex06_hybrid_ledger_ai_pipeline/main.py

# 3. Ejecución en vivo contra GPT-6.1 Sol (opcional, requiere OPENAI_API_KEY)
python examples/ex05_gpt61_sol_reconciliation/main.py --live
python examples/ex06_hybrid_ledger_ai_pipeline/main.py --live

# 4. Benchmark de memoria Zero-GC
python benchmarks/bench_zero_gc.py
```

---

## Citación Académica

Si haces referencia a esta arquitectura en trabajos académicos o proyectos de ingeniería, utiliza el botón **"Cite this repository"** de GitHub o la siguiente entrada BibTeX:

```bibtex
@techreport{SFA2026,
  author      = {Alcober, E.},
  title       = {Sephirotic Flow Architecture (SFA): Formalización Fractal, Categórica y Zero-GC para Sistemas Concurrentes Críticos e IA Agéntica},
  institution = {Independent Systems Architecture Research},
  year        = {2026},
  version     = {1.1.0},
  url         = {https://github.com/ealcober/sephirotic_flow_architecture}
}
```