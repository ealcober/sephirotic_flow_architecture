from __future__ import annotations
import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Generic, Literal, Protocol, TypeVar
from sfa.atziluth.axioms import (
    ControllerDecision,
    FailureLayer,
    LoopStatus,
    SephirotNode,
    StructuredDefect,
)

S = TypeVar("S")
I = TypeVar("I")
O = TypeVar("O")
T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class RunContract:
    """Triada superior como una sola unidad, sellada antes del descenso.

    Keter: el objetivo y los presupuestos. Jojma: los artefactos que la corrida puede producir
    (vacio declara que no se restringen). Bina: las fronteras de herramientas y fuentes. Nada por
    debajo lo modifica; lo que vuelve desde abajo entra otra vez por Keter como intencion nueva.
    """

    task_id: str
    allowed_tools: frozenset[str]
    allowed_sources: frozenset[str]
    max_attempts: int
    max_tool_calls: int
    require_human_approval: bool = False
    goal: str = ""
    artifacts: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not self.task_id:
            raise ValueError("task_id no puede estar vacio.")
        if self.max_attempts < 1:
            raise ValueError("max_attempts debe ser mayor que cero.")
        if self.max_tool_calls < 0:
            raise ValueError("max_tool_calls no puede ser negativo.")

    def contract_hash(self) -> str:
        """SHA-256 de la forma canonica: no depende del orden de construccion de los conjuntos."""
        canonical = {
            "task_id": self.task_id,
            "goal": self.goal,
            "allowed_tools": sorted(self.allowed_tools),
            "allowed_sources": sorted(self.allowed_sources),
            "artifacts": sorted(self.artifacts),
            "max_attempts": self.max_attempts,
            "max_tool_calls": self.max_tool_calls,
            "require_human_approval": self.require_human_approval,
        }
        return hashlib.sha256(json.dumps(canonical, sort_keys=True).encode("utf-8")).hexdigest()


class RotaPath(Protocol, Generic[I, O]):
    @property
    def path_id(self) -> int: ...
    @property
    def origin(self) -> SephirotNode: ...
    @property
    def target(self) -> SephirotNode: ...
    def forward(self, data: I) -> O: ...
    def backward(self, data: O) -> I: ...


def verify_rota_roundtrip(path: RotaPath[I, O], sample: I) -> bool:
    """Checks `backward(forward(x)) == x` (left inverse) and `forward(backward(forward(x))) == forward(x)` (forward stability) for one sample."""
    enc = path.forward(sample)
    dec = path.backward(enc)
    return bool(dec == sample and path.forward(dec) == enc)


def verify_rota_laws(path: RotaPath[I, O], samples: Sequence[I]) -> bool:
    return all(verify_rota_roundtrip(path, x) for x in samples)


class ShinReconciler(Protocol, Generic[S]):
    def assimilate_entropy(self, candidate: S, errors: list[str], attempt: int) -> S: ...


@dataclass(frozen=True, slots=True)
class ValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()
    defects: tuple[StructuredDefect, ...] = ()

    def structured(self) -> tuple[StructuredDefect, ...]:
        """Defectos nativos o, para validadores que solo dan texto, uno por mensaje.

        El localizador heredado es el propio mensaje: dos errores distintos no comparten huella.
        """
        if self.defects:
            return self.defects
        return tuple(StructuredDefect("INVARIANT_VIOLATION", msg, msg) for msg in self.errors)

    def messages(self) -> list[str]:
        """Los errores en texto para un Shin heredado: `errors`, o los defectos renderizados."""
        if self.errors:
            return list(self.errors)
        return [f"{d.code}@{d.locator}: {d.remediation}" for d in self.defects]


DispatchStatus = Literal["committed", "rejected", "cas_conflict"]


@dataclass(frozen=True, slots=True)
class DispatchOutcome(Generic[S]):
    accepted: bool
    status: DispatchStatus
    state: S
    version: int
    loop_status: LoopStatus = LoopStatus.REJECTED
    defects: tuple[StructuredDefect, ...] = ()
    defect_history: tuple[frozenset[tuple[str, str]], ...] = ()
    attempts: int = 0

    def __post_init__(self) -> None:
        # `loop_status` nunca contradice a `accepted` ni a `status`, aunque no se pase.
        if self.accepted:
            object.__setattr__(self, "loop_status", LoopStatus.ACCEPTED)
        elif self.status == "cas_conflict":
            object.__setattr__(self, "loop_status", LoopStatus.CAS_CONFLICT)


@dataclass(frozen=True, slots=True)
class ArtifactEnvelope(Generic[T]):
    """Artefacto versionado de un nodo, con el linaje exacto de las versiones que consumio."""

    artifact_id: str
    version: int
    payload: T
    content_hash: str
    depends_on: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True, slots=True)
class ApprovalPackage(Generic[T]):
    """Proyeccion de Yesod de un grafo: lo que un revisor aprueba antes de un efecto irreversible."""

    contract_hash: str
    artifact: ArtifactEnvelope[T]
    lineage: tuple[tuple[str, int, str], ...]
    limitations: tuple[StructuredDefect, ...]
    checks_passed: tuple[str, ...]
    requires_human_approval: bool


@dataclass(frozen=True, slots=True)
class Approval:
    """Aprobacion humana de un paquete: quien, cuando y sobre que contenido.

    `content_hash` es el del artefacto que el revisor vio. `approved_at` lo pone quien llama: el
    reloj es una frontera externa.
    """

    approver: str
    approved_at: str
    content_hash: str

    def __post_init__(self) -> None:
        if not self.approver:
            raise ValueError("approver no puede estar vacio.")


_HARNESS_PERMISSION = frozenset({"TOOL_NOT_ALLOWED", "SOURCE_NOT_ALLOWED"})
_HARNESS_SCOPE = frozenset({"TOOL_NOT_REGISTERED", "INVALID_ARGUMENTS", "TOOL_BUDGET_EXHAUSTED", "TOOL_ERROR"})


def classify_failure_layer(
    decision: ControllerDecision, defects: Sequence[StructuredDefect]
) -> FailureLayer | None:
    """Capa responsable de una decision que no es `ACCEPT`, por el codigo de sus defectos."""
    if decision is ControllerDecision.ACCEPT:
        return None
    codes = {d.code for d in defects}
    if codes & _HARNESS_PERMISSION:
        return FailureLayer.HARNESS_PERMISSION
    if codes & _HARNESS_SCOPE:
        return FailureLayer.HARNESS_SCOPE
    if any(code.startswith("GRAPH_STALE") for code in codes):
        return FailureLayer.GRAPH_STALE_VERSION
    if decision is ControllerDecision.INVALIDATE_UPSTREAM:
        return FailureLayer.GRAPH_DEPENDENCY
    if decision is ControllerDecision.STALL_ABORT:
        return FailureLayer.LOOP_STALL
    return FailureLayer.LOOP_VALIDATION


@dataclass(frozen=True, slots=True)
class DecisionTraceRecord:
    """Registro de una decision: contrato, entradas, operacion, veredicto y capa responsable."""

    contract_hash: str
    node_id: str
    input_artifacts: tuple[tuple[str, int], ...]
    proposed_action: str
    executed_operation: str
    verdict: bool
    defects: tuple[StructuredDefect, ...]
    decision: ControllerDecision
    failure_layer: FailureLayer | None

    def to_json(self) -> str:
        """Una linea JSON determinista: la traza completa es un fichero JSONL."""
        return json.dumps(
            {
                "contract_hash": self.contract_hash,
                "node_id": self.node_id,
                "input_artifacts": [list(a) for a in self.input_artifacts],
                "proposed_action": self.proposed_action,
                "executed_operation": self.executed_operation,
                "verdict": self.verdict,
                "defects": [[d.code, d.locator, d.remediation, d.is_blocking] for d in self.defects],
                "decision": str(self.decision),
                "failure_layer": None if self.failure_layer is None else str(self.failure_layer),
            },
            sort_keys=True,
            ensure_ascii=False,
        )
