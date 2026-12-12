"""Sonda del flujo real del motor en ambos sentidos (Or Yashar descendente / Or Chozer ascendente).

PRED (escrita antes de ejecutar):
- Descenso: K J B Je G T(on_commit) ... N Y M, con Hod (codificacion del snapshot) antes de Netsaj.
  Si Hod aparece despues de Netsaj, el codigo sigue el orden de indices 0..9 y no hay desviacion.
- Ascenso: Guevura -> Shin -> Jesed en un rechazo; undo restaura Tiferet desde Hod y reproyecta Yesod.
"""
from __future__ import annotations

from sfa.briah.contracts import ValidationResult
from sfa.yetzirah.engine import SephiroticEngine

trace: list[str] = []


def tap(name: str, fn):  # type: ignore[no-untyped-def]
    def inner(*a):  # type: ignore[no-untyped-def]
        trace.append(name)
        return fn(*a)
    return inner


class Codec:
    path_id, origin, target = 8, None, None

    def forward(self, s: int) -> str:
        trace.append("HOD(7)")
        return str(s)

    def backward(self, s: str) -> int:
        return int(s)


class Shin:
    def assimilate_entropy(self, c: int, errors: list[str], attempt: int) -> int:
        trace.append("DAAT/SHIN")
        return 2


eng = SephiroticEngine[int, int](
    initial_state=0,
    keter_dispatch=tap("KETER(0)", lambda i: i),
    jojma_ingest=tap("JOJMA(1)", lambda i: i),
    bina_parse=tap("BINA(2)", lambda i: i),
    jesed_mutate=tap("JESED(3)", lambda s, i: s + i),
    guevura_validate=tap("GUEVURA(4)", lambda c, b: ValidationResult(c % 2 == 0, ("odd",))),
    shin_reconciler=Shin(),
    on_commit=tap("TIFERET(5)", lambda c: c),
    netsaj_schedule=tap("NETSAJ(6)", lambda c: None),
    yesod_project=tap("YESOD(8)", lambda c: c),
    maljut_sink=tap("MALJUT(9)", lambda v: None),
    rota_codec=Codec(),  # type: ignore[arg-type]
)
trace.clear()
eng.dispatch(2)
print("DESCENSO      :", " -> ".join(trace))
trace.clear()
eng.dispatch(1)  # impar: Guevura rechaza, Shin corrige a 2
print("RECHAZO+SHIN  :", " -> ".join(trace))
trace.clear()
eng.undo()
print("ASCENSO (undo):", " -> ".join(trace), "| state =", eng.state, "| yesod =", eng.yesod_view)
