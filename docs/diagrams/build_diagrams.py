"""Genera los tres diagramas SVG del Arbol de la Vida a partir de los axiomas del codigo.

    python docs/diagrams/build_diagrams.py

Los 10 nodos y los 11 pares canonicos salen de `sfa.atziluth.axioms`; aqui solo viven los datos de
presentacion (nombre hebreo, color tradicional, planeta, textos). `tests/test_diagrams.py` compara
los ficheros versionados con lo que este script produce: un diagrama no puede desviarse del codigo.

Solo libreria estandar. La salida es determinista y autocontenida: sin scripts, sin recursos
externos y sin fuentes incrustadas.
"""
from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from sfa.atziluth.axioms import CANONICAL_ROTA_PAIRS, SephirotNode

OUT_DIR = Path(__file__).resolve().parent
FONT = "'DejaVu Sans', 'Noto Sans', 'Segoe UI', Arial, sans-serif"
LEFT, CENTER, RIGHT = 340, 560, 780

# Presentacion de cada Sefira: nombre latino, hebreo, color (escala de la Reina), tinta, planeta.
SEPHIROT: dict[int, tuple[str, str, str, str, str]] = {
    0: ("Kéter", "כתר", "#FFFFFF", "#111111", ""),
    1: ("Jojmá", "חכמה", "#9E9E9E", "#111111", ""),
    2: ("Biná", "בינה", "#141414", "#FFFFFF", ""),
    3: ("Jésed", "חסד", "#1F4FBF", "#FFFFFF", "Jupiter"),
    4: ("Guevurá", "גבורה", "#C62828", "#FFFFFF", "Mars"),
    5: ("Tiféret", "תפארת", "#F9D71C", "#111111", "Sun"),
    6: ("Nétsaj", "נצח", "#2E8B57", "#FFFFFF", "Venus"),
    7: ("Hod", "הוד", "#F28C28", "#111111", "Mercury"),
    8: ("Yesod", "יסוד", "#6A3FA0", "#FFFFFF", "Moon"),
    9: ("Maljút", "מלכות", "#141414", "#FFFFFF", "Earth"),
}
MALJUT_QUARTERS = ("#C8B400", "#6B7A1E", "#8A3B12", "#141414")  # citrino, oliva, bermejo, negro
POSITIONS: dict[int, tuple[int, int]] = {
    0: (CENTER, 120), 1: (RIGHT, 250), 2: (LEFT, 250), 3: (RIGHT, 480), 4: (LEFT, 480),
    5: (CENTER, 600), 6: (RIGHT, 730), 7: (LEFT, 730), 8: (CENTER, 860), 9: (CENTER, 1010),
}
DAAT_BAND = (325, 405)  # Daat es un bus transversal: una banda entre Briah y Yetzirah
RADIUS = 56
# Capa de cada nodo, como la ensena el README: (clave, latino, hebreo, y inicial, y final, color).
LAYERS = (
    ("atziluth", "Atziluth", "אצילות", 50, 185, "#FBF6E3"),
    ("briah", "Briah", "בריאה", 185, 315, "#EEF3FB"),
    ("yetzirah", "Yetzirah", "יצירה", 415, 925, "#F1F8F1"),
    ("assiah", "Assiah", "עשיה", 925, 1090, "#F7EFEA"),
)

FUNCTION = {
    0: "Intent dispatcher: one entry point",
    1: "Raw event stream: ingests the signal",
    2: "Schema and parser: types the payload",
    3: "Optimistic mutator: proposes the candidate",
    4: "Guardrails: validates the invariants",
    5: "State store: write-ahead source of truth",
    6: "Post-commit hooks",
    7: "Audit history: undo and redo",
    8: "Projection: view model, approval package",
    9: "I/O sink: log, sandbox, external effects",
}
LAYER_FUNCTION = {
    "atziluth": "Axioms: pure invariants, zero I/O",
    "briah": "Contracts: typed protocols",
    "yetzirah": "Engine: state, repair loop, work graphs",
    "assiah": "Adapters: write-ahead log, sinks, effects",
}
ROLE = {
    0: "1. The intent enters once",
    1: "2. The signal is ingested",
    2: "3. The payload is typed; the contract is sealed",
    3: "4. A candidate is proposed, outside the lock",
    4: "5. The candidate is validated; defects go back",
    5: "6. Materialize first, then publish",
    6: "7. Post-commit work is scheduled",
    7: "8. The previous state is recorded",
    8: "9. The view is projected for approval",
    9: "10. The effect runs, at most once",
}
ENGINEERING = {
    0: ["keter_dispatch(intent)"],
    1: ["jojma_ingest(signal)"],
    2: ["bina_parse(payload)"],
    3: ["jesed_mutate(base_state, intent)", "runs outside _lock"],
    4: ["guevura_validate(candidate, base)", "StructuredDefect, LoopStatus"],
    5: ["Phase 1 (_io_lock): before_commit,", "external_materialize", "Phase 2 (_lock): publish, version + 1"],
    6: ["netsaj_schedule(state)"],
    7: ["RotaPath snapshot, verified", "undo() / redo()"],
    8: ["yesod_project(state)", "ApprovalPackage"],
    9: ["maljut_sink(view)", "WriteAheadLogSink, IdempotentActionLog", "SubprocessPythonSandbox"],
}
LAYER_MODULE = {
    "atziluth": "src/sfa/atziluth/axioms.py",
    "briah": "src/sfa/briah/contracts.py",
    "yetzirah": "src/sfa/yetzirah/engine.py, graph.py",
    "assiah": "src/sfa/assiah/sinks.py",
}


def _text(x: float, y: float, content: str, size: int = 15, anchor: str = "middle", fill: str = "#111111",
          weight: str = "normal", extra: str = "") -> str:
    return (f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" '
            f'font-weight="{weight}"{extra}>{escape(content)}</text>')


def _node(index: int) -> str:
    latin, hebrew, color, ink, planet = SEPHIROT[index]
    x, y = POSITIONS[index]
    name = SephirotNode(index).name
    parts = [f'<g data-node="{index}" data-name="{name}">']
    if index == 9:  # Maljut: los cuatro colores, en cuartos
        arcs = ((0, -1, 1, 0), (1, 0, 0, 1), (0, 1, -1, 0), (-1, 0, 0, -1))
        for quarter, (ax, ay, bx, by) in zip(MALJUT_QUARTERS, arcs):
            parts.append(f'<path d="M {x} {y} L {x + ax * RADIUS} {y + ay * RADIUS} A {RADIUS} {RADIUS} 0 0 1 '
                         f'{x + bx * RADIUS} {y + by * RADIUS} Z" fill="{quarter}"/>')
        parts.append(f'<circle cx="{x}" cy="{y}" r="{RADIUS}" fill="none" stroke="#111111" stroke-width="2"/>')
    else:
        parts.append(f'<circle cx="{x}" cy="{y}" r="{RADIUS}" fill="{color}" stroke="#111111" stroke-width="2"/>')
    labels = [(y - 18, f"{index} · {latin}", 14, "bold", ""), (y + 6, hebrew, 20, "normal", ' direction="rtl"')]
    if planet:
        labels.append((y + 28, planet, 12, "normal", ""))
    for ty, content, size, weight, extra in labels:
        if index == 9:
            # Halo como copia aparte por detras: LibreOffice (y otros lectores de SVG) ignoran paint-order y
            # pintaban el trazo encima del texto blanco, que salia negro sobre los cuartos oscuros.
            parts.append(_text(x, ty, content, size, fill="#111111", weight=weight,
                               extra=extra + ' stroke="#111111" stroke-width="3" stroke-linejoin="round" '
                               'aria-hidden="true"'))
        parts.append(_text(x, ty, content, size, fill=ink, weight=weight, extra=extra))
    parts.append("</g>")
    return "".join(parts)


def _side_lines(index: int, lines: list[str], size: int = 12) -> str:
    """Texto junto al nodo: a la derecha de los del pilar derecho y central, a la izquierda del resto."""
    x, y = POSITIONS[index]
    left = x == LEFT
    tx, anchor = (x - RADIUS - 16, "end") if left else (x + RADIUS + 16, "start")
    start = y - (len(lines) - 1) * (size + 4) / 2 + 4
    return "".join(_text(tx, start + i * (size + 4), line, size, anchor, "#222222") for i, line in enumerate(lines))


def _base(title: str, desc: str, width: int, layer_text: dict[str, str], under_nodes: str = "") -> list[str]:
    """Capas, triada, bus y pares; `under_nodes` se dibuja por debajo de los nodos, que van al final."""
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 1130" font-family="{FONT}" role="img">',
        f"<title>{escape(title)}</title>",
        f"<desc>{escape(desc)}</desc>",
        f'<rect width="{width}" height="1130" fill="#FFFFFF"/>',
        _text(width / 2, 34, title, 20, weight="bold"),
    ]
    for key, latin, hebrew, top, bottom, color in LAYERS:
        out.append(f'<g data-layer="{key}"><rect x="20" y="{top}" width="{width - 40}" height="{bottom - top}" '
                   f'fill="{color}" stroke="#B8B8B8" stroke-width="1" rx="10"/>'
                   + _text(34, top + 22, f"{latin} · {hebrew}", 15, "start", "#333333", "bold")
                   + _text(34, top + 42, layer_text[key], 12, "start", "#444444") + "</g>")
    # La triada superior es una sola unidad sellada: un contorno la une por encima de las capas.
    triad_x, triad_w = LEFT - RADIUS - 8, RIGHT - LEFT + 2 * RADIUS + 16
    out.append(f'<rect x="{triad_x}" y="58" width="{triad_w}" height="258" fill="none" stroke="#B8860B" '
               'stroke-width="3" stroke-dasharray="10 6" rx="24" data-triad="run-contract"/>')
    for i, line in enumerate(("RunContract: Kéter, Jojmá", "and Biná act as one", "sealed unit")):
        out.append(_text(triad_x + 16, 82 + 16 * i, line, 13, "start", "#7A5A00", "bold"))
    pairs = []
    for pair, origin, target in CANONICAL_ROTA_PAIRS:
        (x1, y1), (x2, y2) = POSITIONS[int(origin)], POSITIONS[int(target)]
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        pairs.append(f'<g data-pair="{pair}" data-from="{int(origin)}" data-to="{int(target)}">'
                   f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#555555" stroke-width="3"/>'
                   f'<circle cx="{mx}" cy="{my}" r="11" fill="#FFFFFF" stroke="#555555" stroke-width="1"/>'
                   + _text(mx, my + 4, str(pair), 11, fill="#333333") + "</g>")
    top, bottom = DAAT_BAND
    out.append(f'<g data-bus="daat"><rect x="20" y="{top}" width="{width - 40}" height="{bottom - top}" '
               f'fill="#F4F0FA" stroke="#6A3FA0" stroke-width="2" stroke-dasharray="6 5" rx="10"/>'
               + _text(width - 40, top + 32, "Daát · דעת · context bus, not a node", 13, "end", "#3B2366", "bold")
               + _text(width - 40, top + 52, "hosts Shin (ש), the bounded reconciler", 12, "end", "#3B2366") + "</g>")
    out.extend(pairs)
    out.append(under_nodes)
    out.extend(_node(index) for index in sorted(POSITIONS))
    return out


def _arrow(path: str, color: str, dashed: bool = False, width: int = 4) -> str:
    dash = ' stroke-dasharray="9 6"' if dashed else ""
    marker = "gold" if color == "#B8860B" else "return"
    return f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{width}"{dash} marker-end="url(#{marker})"/>'


MARKERS = ('<defs><marker id="gold" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" '
           'orient="auto"><path d="M 0 0 L 10 5 L 0 10 z" fill="#B8860B"/></marker>'
           '<marker id="return" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" '
           'orient="auto"><path d="M 0 0 L 10 5 L 0 10 z" fill="#8E24AA"/></marker></defs>')


def names_and_layers() -> str:
    out = _base("Sephirotic Flow Architecture: the Tree, its names and its layers",
                "The ten Sephirot with their Latin and Hebrew names, traditional colours and planets, the eleven "
                "canonical pairs and the four layers, each with its function.", 1120, LAYER_FUNCTION)
    out.extend(_side_lines(index, [FUNCTION[index]]) for index in sorted(POSITIONS))
    out.append(_text(560, 1115, "10 nodes (0..9), 11 canonical pairs, 4 layers. Daát is a bus, not a node.", 13,
                     fill="#444444"))
    return "\n".join(out) + "\n</svg>\n"


def flow_and_tzimtzum() -> str:
    segments = []
    for step in range(9):  # un tramo por etapa, de borde a borde: la punta queda a la vista
        (x1, y1), (x2, y2) = POSITIONS[step], POSITIONS[step + 1]
        length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        start = f"{x1 + ux * (RADIUS + 2):.1f} {y1 + uy * (RADIUS + 2):.1f}"
        end = f"{x2 - ux * (RADIUS + 8):.1f} {y2 - uy * (RADIUS + 8):.1f}"
        segments.append(_arrow(f"M {start} L {end}", "#B8860B", width=6))
    flow = '<g data-flow="or-yashar">' + "".join(segments) + "</g>"
    out = _base("Sephirotic Flow Architecture: the flow, the Tzimtzum and each role",
                "The descent from 0 to 9 (Or Yashar), the returns (Or Chozer), the sealing of the supernal triad "
                "before the descent, and the architectural role of each stage.", 1200, LAYER_FUNCTION, flow)
    out.insert(3, MARKERS)
    (gx, gy), (jx, jy), (hx, hy) = POSITIONS[4], POSITIONS[3], POSITIONS[7]
    (tx, ty), (yx, yy), (mx, my), (kx, ky) = POSITIONS[5], POSITIONS[8], POSITIONS[9], POSITIONS[0]
    edge = 1170  # el retorno de Maljut a Keter sube por el margen derecho
    returns = [
        # Guevura -> Daat/Shin -> Jesed: los errores suben al bus y vuelven a Jesed
        f"M {gx + 34} {gy - 46} Q {CENTER} {DAAT_BAND[0] + 30} {jx - 38} {jy - 44}",
        f"M {hx + 54} {hy - 22} Q {tx - 150} {ty + 100} {tx - 46} {ty + 38}",  # Hod -> Tiferet (undo)
        f"M {hx + 44} {hy + 38} Q {yx - 170} {yy + 20} {yx - 60} {yy + 4}",  # Hod -> Yesod (undo)
        # Maljut -> Keter: las observaciones suben por el margen y entran otra vez por arriba
        f"M {mx + 42} {my + 40} Q {mx + 70} 1078 {mx + 200} 1078 H {edge - 25} Q {edge} 1078 {edge} 1053 "
        f"V 95 Q {edge} 70 {edge - 25} 70 H {kx + 90} L {kx + 48} {ky - 36}",
    ]
    out.append('<g data-flow="or-chozer">' + "".join(_arrow(p, "#8E24AA", dashed=True, width=3) for p in returns)
               + "</g>")
    out.extend(_side_lines(index, [ROLE[index]]) for index in sorted(POSITIONS))
    triad_x = LEFT - RADIUS + 8
    gold, violet = "#7A5A00", "#5E1A70"
    notes = [
        (triad_x, 140, "Tzimtzum: sealed once,", gold, "start"),
        (triad_x, 156, "before the descent.", gold, "start"),
        (triad_x, 172, "Nothing below rewrites it.", gold, "start"),
        (40, DAAT_BAND[0] + 32, "Or Chozer: errors return", violet, "start"),
        (40, DAAT_BAND[0] + 50, "to Jésed through Daát / Shin", violet, "start"),
        (40, 800, "undo: Hod restores", violet, "start"), (40, 818, "Tiféret and re-projects Yesod", violet, "start"),
        (edge - 20, 548, "observations re-enter", violet, "end"), (edge - 20, 566, "from the top", violet, "end"),
    ]
    out.extend(_text(x, y, line, 12, anchor, fill, "bold") for x, y, line, fill, anchor in notes)
    out.append(_text(600, 1115, "Solid gold: descent 0 → 9 (Or Yashar).  Dashed violet: returns (Or Chozer).", 13,
                     fill="#444444"))
    return "\n".join(out) + "\n</svg>\n"


def engineering() -> str:
    width = 1470
    out = _base("Sephirotic Flow Architecture: engineering view",
                "Each node with its engine hook, the two phases of the write-ahead commit, the Daat context bus "
                "with Shin, the write-ahead log, the sandbox and the work-graph runtime.", width, LAYER_MODULE)
    out.extend(_side_lines(index, ENGINEERING[index], 12) for index in sorted(POSITIONS))
    panels = [
        (1120, 430, "Daát bus", ["DAAT_ABYSS_BUS (ContextVar)", "set at dispatch, reset in finally",
                               "carries shin_defects to Shin"]),
        (1120, 560, "Repair loop", ["max_reconciliation_steps, stall_patience", "accepted · blocked · stalled",
                                  "exhausted · rejected · cas_conflict",
                                  "a changed on_commit result is re-validated"]),
        (1120, 708, "Work graphs", ["SephiroticGraphRuntime: waves,", "selective invalidation, max_graph_rewinds",
                                  "DecisionTraceRecord per decision"]),
        (1120, 838, "Harness (sfa_ai)", ["HarnessPolicyGate: tools, sources, budget", "guards before execution",
                                       "observations return as untrusted data"]),
    ]
    for x, y, title, lines in panels:
        out.append(f'<rect x="{x}" y="{y}" width="330" height="{38 + 18 * len(lines)}" fill="#FFFFFF" '
                   f'stroke="#555555" stroke-width="1.5" rx="8"/>')
        out.append(_text(x + 12, y + 22, title, 14, "start", weight="bold"))
        out.extend(_text(x + 12, y + 42 + 18 * i, line, 12, "start", "#222222") for i, line in enumerate(lines))
    out.append(_text(width / 2, 1115, "Dependencies point inward: Yetzirah and Assiah import Briah and Atziluth; "
                                      "Assiah never imports Yetzirah.", 13, fill="#444444"))
    return "\n".join(out) + "\n</svg>\n"


DIAGRAMS = {
    "01-tree-names-and-layers.svg": names_and_layers,
    "02-tree-flow-and-tzimtzum.svg": flow_and_tzimtzum,
    "03-tree-engineering.svg": engineering,
}

if __name__ == "__main__":
    for filename, build in DIAGRAMS.items():
        (OUT_DIR / filename).write_text(build(), encoding="utf-8")
        print("escrito", filename)
