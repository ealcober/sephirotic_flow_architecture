"""S9: cuantas ejecuciones de la suite actual cambiarian con un corte por estancamiento.

PRED: hay tests donde Guevura rechaza dos veces seguidas con los mismos errores y aun asi se hace
un tercer intento (ahi un corte STALLED con paciencia 1 cambiaria el numero de llamadas a Shin).
Si el recuento es 0, el corte puede activarse por defecto sin romper nada.

Uso: PYTHONPATH=src:. python docs/plans/01-sondas/sonda_stall.py
"""
from __future__ import annotations

import os
import sys

import pytest

from sfa.yetzirah import engine as E

hits: dict[str, int] = {}
_orig_init = E.SephiroticEngine.__init__


def _init(self, *args, **kwargs):  # type: ignore[no-untyped-def]
    _orig_init(self, *args, **kwargs)
    inner = self._guevura
    seen: list[tuple[str, ...] | None] = []

    def guevura(candidate, base):  # type: ignore[no-untyped-def]
        verdict = inner(candidate, base)
        seen.append(None if verdict.valid else tuple(verdict.errors))
        if len(seen) >= 3 and seen[-3] is not None and seen[-3] == seen[-2]:
            test = os.environ.get("PYTEST_CURRENT_TEST", "?").split(" ")[0]
            hits[test] = hits.get(test, 0) + 1
        return verdict

    self._guevura = guevura


E.SephiroticEngine.__init__ = _init  # type: ignore[method-assign]
rc = pytest.main(["-q", "-p", "no:cacheprovider", "tests"])
print(f"\n[S9] pytest rc={rc}")
print(f"[S9] tests con rechazo repetido identico seguido de otro intento: {len(hits)}")
for test, n in sorted(hits.items()):
    print(f"[S9]   {n}x {test}")
sys.exit(0)
