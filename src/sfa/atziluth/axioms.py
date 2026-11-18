from __future__ import annotations
from enum import IntEnum
from typing import Final

NODES_PER_TREE: Final[int] = 10
PATHS_PER_TREE: Final[int] = 22
ROTA_INVERSE_PAIRS: Final[int] = 11


class SephirotNode(IntEnum):
    """Las 10 Sefirot canonicas (indices 0..9 para alineacion Zero-GC)."""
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
