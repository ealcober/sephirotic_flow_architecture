from __future__ import annotations
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import IntEnum, StrEnum
from graphlib import CycleError, TopologicalSorter
from typing import Final

NODES_PER_TREE: Final[int] = 10
PATHS_PER_TREE: Final[int] = 22
ROTA_INVERSE_PAIRS: Final[int] = 11


class SephirotNode(IntEnum):
    KETER = 0
    JOJMA = 1
    BINA = 2
    JESED = 3
    GUEVURA = 4
    TIFERET = 5
    NETSAJ = 6
    HOD = 7
    YESOD = 8
    MALJUT = 9


class LoopStatus(StrEnum):
    """Estado terminal de un bucle de reparacion: por que termino."""

    ACCEPTED = "accepted"
    BLOCKED = "blocked"
    STALLED = "stalled"
    EXHAUSTED = "exhausted"
    REJECTED = "rejected"
    CAS_CONFLICT = "cas_conflict"


@dataclass(frozen=True, slots=True)
class StructuredDefect:
    """Defecto accionable emitido por Guevura: que falla, donde y que orden lo repara."""

    code: str
    locator: str
    remediation: str
    is_blocking: bool = False

    @property
    def fingerprint(self) -> tuple[str, str]:
        return (self.code, self.locator)


class NodeStatus(StrEnum):
    """Estado de un nodo de un grafo de trabajo."""

    PENDING = "pending"
    VALID = "valid"
    NEEDS_REVALIDATION = "needs_revalidation"
    BLOCKED = "blocked"
    FAILED = "failed"


class ControllerDecision(StrEnum):
    """Decision del controlador tras un resultado: lo que la traza registra."""

    CONTINUE_REPAIR = "continue_repair"
    ACCEPT = "accept"
    BLOCK = "block"
    STALL_ABORT = "stall_abort"
    EXHAUST = "exhaust"
    REJECT = "reject"
    INVALIDATE_UPSTREAM = "invalidate_upstream"


class FailureLayer(StrEnum):
    """Capa responsable de un fallo, para diagnosticar mirando la traza."""

    HARNESS_SCOPE = "harness_scope"
    HARNESS_PERMISSION = "harness_permission"
    LOOP_VALIDATION = "loop_validation"
    LOOP_STALL = "loop_stall"
    GRAPH_DEPENDENCY = "graph_dependency"
    GRAPH_STALE_VERSION = "graph_stale_version"


def flow_ancestors(forward: Mapping[str, Collection[str]], node: str) -> frozenset[str]:
    """Todos los nodos de los que `node` depende, directa o transitivamente."""
    seen: set[str] = set()
    stack = list(forward[node])
    while stack:
        cur = stack.pop()
        if cur not in seen:
            seen.add(cur)
            stack.extend(forward[cur])
    return frozenset(seen)


def validate_flow_graph(
    forward: Mapping[str, Collection[str]],
    returns: Mapping[str, Collection[str]] | None = None,
) -> tuple[str, ...]:
    """Errores de un grafo de trabajo; tupla vacia si es valido.

    `forward[n]` son las dependencias de `n` (aristas de avance): tienen que existir y no formar
    ciclos. `returns[n]` son los nodos que `n` puede invalidar (aristas de retorno): solo un
    ancestro, porque el retorno sube y el descenso baja.
    """
    errors = [
        f"UNKNOWN_DEPENDENCY: {n} -> {d}" for n in sorted(forward) for d in sorted(forward[n]) if d not in forward
    ]
    if errors:
        return tuple(errors)
    try:
        tuple(TopologicalSorter(forward).static_order())
    except CycleError as exc:
        return (f"CYCLE: {' -> '.join(str(x) for x in exc.args[1])}",)
    for src in sorted(returns or {}):
        for dst in sorted((returns or {})[src]):
            if src not in forward or dst not in flow_ancestors(forward, src):
                errors.append(f"RETURN_NOT_ANCESTOR: {src} -> {dst}")
    return tuple(errors)


CANONICAL_ROTA_PAIRS: Final[tuple[tuple[int, SephirotNode, SephirotNode], ...]] = (
    (1, SephirotNode.KETER, SephirotNode.JOJMA),
    (2, SephirotNode.JOJMA, SephirotNode.BINA),
    (3, SephirotNode.BINA, SephirotNode.JESED),
    (4, SephirotNode.BINA, SephirotNode.GUEVURA),
    (5, SephirotNode.JESED, SephirotNode.GUEVURA),
    (6, SephirotNode.GUEVURA, SephirotNode.TIFERET),
    (7, SephirotNode.TIFERET, SephirotNode.NETSAJ),
    (8, SephirotNode.TIFERET, SephirotNode.HOD),
    (9, SephirotNode.TIFERET, SephirotNode.YESOD),
    (10, SephirotNode.HOD, SephirotNode.YESOD),
    (11, SephirotNode.YESOD, SephirotNode.MALJUT),
)


def validate_topology_axioms() -> bool:
    if tuple(int(n) for n in SephirotNode) != tuple(range(NODES_PER_TREE)):
        return False
    if len(CANONICAL_ROTA_PAIRS) != ROTA_INVERSE_PAIRS or len(CANONICAL_ROTA_PAIRS) * 2 != PATHS_PER_TREE:
        return False
    if len({frozenset((o, d)) for _, o, d in CANONICAL_ROTA_PAIRS}) != ROTA_INVERSE_PAIRS:
        return False
    seen: set[int] = set()
    adj: dict[SephirotNode, set[SephirotNode]] = {n: set() for n in SephirotNode}
    for pid, orig, dst in CANONICAL_ROTA_PAIRS:
        if orig == dst or pid in seen:
            return False
        seen.add(pid)
        adj[orig].add(dst)
        adj[dst].add(orig)
    vis: set[SephirotNode] = {SephirotNode.KETER}
    q: list[SephirotNode] = [SephirotNode.KETER]
    while q:
        cur = q.pop(0)
        for nxt in adj[cur]:
            if nxt not in vis:
                vis.add(nxt)
                q.append(nxt)
    return len(vis) == NODES_PER_TREE
