# Sephirotic Flow Architecture (SFA)

[![TypeScript](https://img.shields.io/badge/TypeScript-Strict%20ES2022-blue.svg)](https://www.typescriptlang.org/)
[![Memory Model](https://img.shields.io/badge/Memory-Zero--GC%20%7C%20SharedArrayBuffer-success.svg)](#hiperescalabilidad-fractal-zero-gc)
[![Formalism](https://img.shields.io/badge/Math-Category%20Theory%20%7C%20Banach%20Fixed--Point-purple.svg)](#rigor-matemático-y-convergencia)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Sephirotic Flow Architecture (SFA)** es un patrón arquitectónico híbrido de grado industrial que unifica **Clean Architecture**, **CQRS** (Command Query Responsibility Segregation) y **Flujo Unidireccional de Estado** sobre una topología de Grafo Dirigido Acíclico (DAG) de 4 capas concéntricas, 3 columnas de control y 22 canales de transformación bidireccional.

Diseñado para sistemas concurrentes críticos, motores de simulación/videojuegos a **60+ FPS** y orquestación segura de **Enjambres Multi-Agente de IA**, SFA resuelve el trilema entre **creatividad estocástica, seguridad determinista y rendimiento en tiempo real**.

> 📄 **Especificación Completa (Whitepaper):** Consulta el paper técnico completo en [`docs/paper/Arquitectura_Sefirotica_Maestro_Final_Actualizado.docx`](docs/paper/Arquitectura_Sefirotica_Maestro_Final_Actualizado.docx).

---

## ¿Por qué SFA? Ventajas Arquitectónicas

1. **Determinismo Absoluto y Convergencia Matemática:** Separa estrictamente la generación optimista/estocástica de cambios (*Jésed*) de la validación determinista de invariantes (*Guevurá*). Mediante contracción métrica (Teorema del Punto Fijo de Banach), toda mutación converge hacia un único estado válido e inmutable (*Tiféret*), erradicando las condiciones de carrera (*race conditions*).
2. **Trazabilidad Bidireccional (Protocolo ROTA):** Los 22 senderos de comunicación operan como **11 pares de middlewares inversos** (`forward` / `backward`). Cada transformación descendente posee su inversa exacta ascendente, habilitando auditoría criptográfica, *Time-Travel Debugging* y *rollbacks* atómicos sin pérdida de información.
3. **Hiperescalabilidad Fractal (Zero-GC Superposition):** Cada nodo del sistema puede anidar recursivamente una instancia completa de la arquitectura (orden $N$) sin provocar explosión combinatoria en memoria ($O(10^N)$). Los subárboles operan mediante vistas contiguas sobre un único bloque `SharedArrayBuffer` y desplazamientos *bitwise*, eliminando las pausas de recolección de basura (*Garbage Collection*).
4. **Control de Alucinaciones en IA Agéntica:** Aísla los modelos generativos (LLMs) en el pilar expansivo y los somete a *guardrails* formales en el pilar restrictivo. Un middleware central de asimilación de entropía (*Daát / Shin*) intercepta los rechazos de validación y fuerza ciclos acotados de autocorrección antes de permitir cualquier llamada a herramientas externas (*Tool Calling*).

---

## Macro-Arquitectura: Las 4 Capas Concéntricas

El sistema impone una regla estricta de dependencia hacia el interior: las capas externas dependen de las internas, pero el núcleo jamás conoce la infraestructura ni la interfaz.

| Capa (Taxonomía SFA) | Rol de Ingeniería | Responsabilidad y Pureza | Equivalente Clásico |
| :--- | :--- | :--- | :--- |
| **1. Atziluth** *(Arquetipo)* | **Núcleo de Invariantes** | Axiomas matemáticos, constantes inmutables y reglas puras del dominio. Cero estado y cero I/O. | Domain Entities / Pure Core |
| **2. Briah** *(Creación)* | **Modelado y Esquemas** | Contratos de datos, parsers estrictos y validación estructural de señales de entrada. | Use Cases / Schema Validators |
| **3. Yetzirah** *(Formación)* | **Orquestación y Estado** | Motor de mutaciones, resolución de restricciones, *store* central y *buffers* de proyección. | State Store / Application Logic |
| **4. Assiah** *(Acción)* | **Infraestructura e I/O** | Renderizado (DOM, Canvas/WebGL), persistencia física (WAL), red y captura de eventos. | Adapters / UI / Infrastructure |

---

## Topología de Flujo y Comunicación

La ejecución se divide en tres columnas funcionales (**Pilares**): **Expansión** (derecha), **Restricción** (izquierda) y **Reconciliación** (centro).

```text
[CAPA 1: NÚCLEO DE INVARIANTES]
┌─────────────────────────────┐
│  1. KÉTER (Root Dispatcher) │ ──► Punto de entrada único de Intenciones (Intents)
└─────────────────────────────┘
               │
[CAPA 2: MODELADO Y ESQUEMAS]
               ▼
┌─────────────────────────────┐      ┌─────────────────────────────┐
│  2. JOJMÁ (Event Stream)    │ ───► │  3. BINÁ (Schema & Parser)  │
│  Ingesta señales crudas     │      │  Normaliza y tipa el dato   │
└─────────────────────────────┘      └─────────────────────────────┘
                                                    │
[MIDDLEWARE DE RECONCILIACIÓN E INYECCIÓN]          ▼
┌──────────────────────────────────────────────────────────────────┐
│  DAÁT / SHIN (Context Bus & Entropy Reducer)                     │
│  Inyecta dependencias (DI) y absorbe excepciones/errores sin     │
│  colapsar el estado central (Self-Healing Loop).                 │
└──────────────────────────────────────────────────────────────────┘
               ┌────────────────────────────────────┐
               ▼                                    ▼
[CAPA 3: ORQUESTACIÓN Y ESTADO]
┌─────────────────────────────┐      ┌─────────────────────────────┐
│  4. JÉSED (Optimistic Mut.) │ ───► │  5. GUEVURÁ (Guardrails)    │
│  Propone estado candidato   │      │  Valida invariantes y       │
│  (o plan estocástico LLM)   │      │  bloquea violaciones        │
└─────────────────────────────┘      └─────────────────────────────┘
                                                    │ (Si es válido)
                                                    ▼
                                     ┌─────────────────────────────┐
                                     │  6. TIFÉRET (Core Store)    │
                                     │  Single Source of Truth     │
                                     └─────────────────────────────┘
               ┌────────────────────────────────────┼────────────────────────────────────┐
               ▼                                    ▼                                    ▼
┌─────────────────────────────┐      ┌─────────────────────────────┐      ┌─────────────────────────────┐
│  7. NÉTSAJ (Scheduler)      │      │  8. HOD (Telemetry & Logs)  │      │  9. YESOD (ViewModel)       │
│  Fixed-step loop & async    │      │  Auditoría y serialización  │      │  Staging buffer desacoplado │
└─────────────────────────────┘      └─────────────────────────────┘      └─────────────────────────────┘
                                                                                         │
[CAPA 4: INFRAESTRUCTURA E I/O]                                                          ▼
                                                                          ┌─────────────────────────────┐
                                                                          │  10. MALJÚT (I/O Sink)      │
                                                                          │  DOM / WebGL / Network / DB │
                                                                          └─────────────────────────────┘
```

### Dinámica Bidireccional (Functores Adjuntos $F \dashv G$)

* **Flujo Descendente (*Relámpago de Luz* — $F$):** Una intención entra por **Kéter (1)**, se estructura en **Jojmá/Biná (2–3)**, recibe contexto en **Daát**, genera una propuesta en **Jésed (4)** y supera los *guardrails* de **Guevurá (5)**. Si cumple todos los invariantes, cristaliza en **Tiféret (6)**, dispara tareas asíncronas en **Nétsaj (7)**, registra trazas en **Hod (8)**, proyecta el *ViewModel* en **Yesod (9)** y ejecuta I/O real en **Maljút (10)**.
* **Flujo Ascendente (*Camino de Retorno* — $G$):** Un evento físico capturado en **Maljút (10)** se desacopla de la plataforma en **Yesod (9)**, se traduce a intención de dominio en **Tiféret (6)** y reingresa por **Kéter (1)** para iniciar un nuevo ciclo determinista.

---

## Contratos Formales en TypeScript

La interfaz base desacopla completamente la lógica de dominio del entorno de ejecución y garantiza operaciones *zero-allocation* mediante punteros sobre memoria contigua:

```typescript
export type SephirotNode =
  | 'KETER' | 'JOJMA' | 'BINA' | 'DAAT'
  | 'JESED' | 'GUEVURA' | 'TIFERET'
  | 'NETSAJ' | 'HOD' | 'YESOD' | 'MALJUT';

/** Par de middlewares inversos (Protocolo ROTA) */
export interface RotaPath<I, O> {
  readonly id: number;
  readonly from: SephirotNode;
  readonly to: SephirotNode;
  forward(input: I): O;
  backward(output: O): I;
}

/** Nodo recursivo de orden N sobre memoria compartida (Zero-GC) */
export interface FractalSephirah<N extends number> {
  readonly level: N;
  readonly bufferOffset: number; // Offset bitwise sobre SharedArrayBuffer
  readonly children: N extends 0 ? never : Record<SephirotNode, FractalSephirah<number>>;
}

/** Middleware de reconciliación armónica y asimilación de entropía (Shin) */
export interface YHSVH_Middleware<State> {
  assimilateEntropy(candidate: State, errorTrace: Error): State;
  reconcile(jesedProposal: State, guevuraConstraints: unknown): State;
}
```

---

## Estructura del Repositorio

```text
sephirotic-flow-architecture/
├── docs/
│   └── paper/              # Whitepaper técnico completo (.docx / .pdf)
├── packages/
│   ├── core/               # Motor universal (@sfa/core) organizado en los 4 Mundos
│   └── ai-swarm/           # Orquestador Multi-Agente con Guardrails deterministas
├── examples/
│   ├── sudoku-kabbalistico/# Implementación de referencia de motor de reglas
│   └── game-loop-60fps/    # Benchmark Zero-GC con Double-Buffering en TypedArrays
├── CITATION.cff            # Metadatos de citación académica
└── README.md
```

---

## Citación Académica

Si haces referencia a esta arquitectura en trabajos académicos o proyectos de ingeniería, utiliza el botón **"Cite this repository"** de GitHub o la siguiente entrada BibTeX:

```bibtex
@techreport{SFA2026,
  author      = {Apellidos, Nombre},
  title       = {Sephirotic Flow Architecture (SFA): Formalización Fractal, Categórica y Criptográfica para Sistemas Concurrentes Críticos e IA Agéntica},
  institution = {Independent Systems Architecture Research},
  year        = {2026},
  version     = {1.0.0},
  url         = {[https://github.com/tu-usuario/sephirotic-flow-architecture](https://github.com/tu-usuario/sephirotic-flow-architecture)}
}
```