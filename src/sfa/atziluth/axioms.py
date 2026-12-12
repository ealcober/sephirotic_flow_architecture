from __future__ import annotations
from enum import IntEnum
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
