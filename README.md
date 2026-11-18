# Sephirotic Flow Architecture (SFA)

[![Python](https://img.shields.io/badge/Python-3.12%2B%20%7C%20mypy%20--strict-blue.svg)](https://www.python.org/)
[![Memory Model](https://img.shields.io/badge/Memory-Zero--GC%20%7C%20SharedMemory-success.svg)](#hiperescalabilidad-fractal-zero-gc)
[![Formalism](https://img.shields.io/badge/Math-Category%20Theory%20%7C%20Banach%20Fixed--Point-purple.svg)](#rigor-matemático-y-convergencia)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Sephirotic Flow Architecture (SFA)** es un patrón arquitectónico híbrido de grado industrial que sintetiza **Clean Architecture**, **CQRS** (*Command Query Responsibility Segregation*) y **Flujo Unidireccional de Estado** sobre una topología de Grafo Dirigido Acíclico (DAG) de **4 capas concéntricas** (*Olamot*), **3 columnas de control** (*Kavim*), exactamente **10 nodos funcionales indexables `0..9`** (*Sefirot*), **1 bus contextual efímero transversal** (*Daát*) y **22 canales de transformación bidireccional** (*Netivot / ROTA*).

Diseñado para sistemas concurrentes críticos, motores de simulación a **60+ FPS** y orquestación segura de **Enjambres Multi-Agente de IA**, SFA resuelve el trilema entre **creatividad estocástica, seguridad determinista y rendimiento en tiempo real**.

> 📄 **Especificación Técnica Completa (Whitepaper):** Consulta el paper técnico en [`docs/paper/Arquitectura_Sefirotica_Final_Definitiva.docx`](docs/paper/Arquitectura_Sefirotica_Final_Definitiva.docx).

---

## ¿Por qué SFA? Ventajas Arquitectónicas

1. **Determinismo Absoluto y Convergencia Matemática:** Separa estrictamente la generación optimista o estocástica de cambios (*Jésed*) de su validación mediante invariantes formales (*Guevurá*). Mediante contracción métrica (Teorema del Punto Fijo de Banach), toda mutación converge hacia un único estado consolidado e inmutable (*Tiféret*), erradicando las condiciones de carrera (*race conditions*).
2. **Trazabilidad Bidireccional (Protocolo ROTA):** Los 22 senderos de comunicación operan como **11 pares de middlewares inversos** (`forward` / `backward`). Cada transformación descendente posee su inversa exacta ascendente, habilitando auditoría forense, *Time-Travel Debugging* y *rollbacks* atómicos sin pérdida de datos.
3. **Hiperescalabilidad Fractal (Zero-GC Superposition):** Cada nodo funcional puede anidar recursivamente una instancia completa de la arquitectura (orden $N$) sin provocar explosión combinatoria en memoria RAM ($O(10^N)$). Todos los subárboles operan sobre vistas contiguas de memoria compartida (`multiprocessing.shared_memory.SharedMemory` + `memoryview`) indexadas por desplazamientos *bitwise*, eliminando asignaciones dinámicas en el *heap*.
4. **Control de Alucinaciones en IA Agéntica:** Aísla los modelos generativos (LLMs) en la columna expansiva y los somete a *guardrails* deterministas en la columna restrictiva. Un middleware efímero de asimilación de entropía (*Daát / Shin*) intercepta los rechazos de validación y fuerza ciclos acotados de autocorrección antes de autorizar cualquier efecto físico (*Tool Calling*).

---

## Macro-Arquitectura: Las 4 Capas Concéntricas (*Olamot*)

El sistema impone una regla estricta de dependencia hacia el interior (*Dependency Rule*): las capas externas conocen y dependen de las internas, pero las capas internas jamás importan ni dependen de las externas.

| Mundo (Capa SFA) | Rol de Ingeniería | Responsabilidad y Pureza | Equivalente Clásico |
| :--- | :--- | :--- | :--- |
| **1. Atziluth** *(Arquetipo)* | **Núcleo de Invariantes** | Axiomas matemáticos puros, constantes inmutables y reglas del dominio. Cero estado mutable y cero I/O. | Domain Entities / Pure Core |
| **2. Briah** *(Creación)* | **Modelado y Esquemas** | Contratos de datos (`Protocol`), parsers estrictos y validación estructural de señales de entrada. | Use Cases / Schema Validators |
| **3. Yetzirah** *(Formación)* | **Orquestación y Estado** | Motor de mutaciones, resolución de restricciones, *store* central (*Tiféret*) y *buffers* de proyección. | State Store / Application Logic |
| **4. Assiah** *(Acción)* | **Infraestructura e I/O** | Renderizado (DOM, Canvas/WebGL), persistencia física (*Write-Ahead Log*), red y captura de eventos. | Adapters / UI / Infrastructure |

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

## Contratos Formales en Python 3.12+

```python
from enum import IntEnum
from typing import Generic, Protocol, TypeVar

S = TypeVar("S")
I = TypeVar("I")
O = TypeVar("O")

class SephirotNode(IntEnum):
    """Las 10 Sefirot canónicas (índices 0..9 para alineación Zero-GC)."""
    KETER = 0; JOJMA = 1; BINA = 2; JESED = 3; GUEVURA = 4
    TIFERET = 5; NETSAJ = 6; HOD = 7; YESOD = 8; MALJUT = 9

class RotaPath(Protocol, Generic[I, O]):
    """Par de middlewares inversos (Protocolo ROTA: F ⊣ G)."""
    @property
    def path_id(self) -> int: ...
    @property
    def origin(self) -> SephirotNode: ...
    @property
    def target(self) -> SephirotNode: ...
    def forward(self, data: I) -> O: ...
    def backward(self, data: O) -> I: ...

class ShinReconciler(Protocol, Generic[S]):
    """Operador Shin en Daát: asimilación de entropía y reconciliación armónica."""
    def assimilate_entropy(self, candidate: S, errors: list[str], attempt: int) -> S: ...
```

---

## Estructura del Repositorio

```text
sephirotic_flow_architecture/
├── docs/
│   └── paper/              # Whitepaper técnico completo (v1.1.0 .docx)
├── src/
│   ├── sfa/                # Núcleo arquitectónico organizado en los 4 Mundos
│   │   ├── atziluth/       # Capa 1: Axiomas, índices 0..9 y constantes puras
│   │   ├── briah/          # Capa 2: Protocolos ROTA, Shin y contratos de esquema
│   │   ├── yetzirah/       # Capa 3: SephiroticEngine, Daát Bus y ZeroGCBuffer
│   │   └── assiah/         # Capa 4: Adaptadores I/O y Write-Ahead Log (WAL)
│   └── sfa_ai/             # Extensión para Enjambres Multi-Agente y Guardrails LLM
├── tests/                  # Suite de verificación (mypy --strict + pytest)
├── CITATION.cff            # Metadatos de citación académica
├── LICENSE                 # Licencia MIT
├── pyproject.toml          # Configuración de paquete y tipado estricto
└── README.md
```

## Ejemplos Ejecutables

Los ejemplos se pueden ejecutar sin API keys ni dependencias externas:

```bash
python examples/01_sudoku_kabbalistico/main.py
python examples/02_ai_swarm_demo/main.py
python examples/03_zero_gc_game_loop/main.py
python examples/04_wal_resilient_ledger/main.py
```

---

## Instalación y Verificación Local

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Verificación de tipado estático estricto y pruebas de convergencia
mypy src tests && pytest -v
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
  url         = {[https://github.com/ealcober/sephirotic_flow_architecture](https://github.com/ealcober/sephirotic_flow_architecture)}
}
```