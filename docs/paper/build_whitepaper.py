"""Genera docs/paper/SFA_English_Whitepaper_v1.4.0.docx: estilos, dos columnas, control de huerfanos,
figuras y secciones nuevas sobre los 47 parrafos de la edicion base.

    git show 1ad53e5:docs/paper/SFA_English_Whitepaper_v1.4.0.docx > base.docx
    python docs/paper/build_whitepaper.py base.docx docs/diagrams <png_dir> docs/paper/SFA_English_Whitepaper_v1.4.0.docx

- base.docx es la edicion base (etiqueta v1.4.0): sus 47 parrafos conservan su texto; cambian el formato,
  el prefijo "- " de las viñetas, que pasa a ser viñeta real, y el numero de los titulos. Al final se
  comprueba.
- <png_dir> lleva un PNG por diagrama, rasterizado con Chrome a escala 2 y reducido a 256 colores:

      google-chrome --headless=new --hide-scrollbars --force-device-scale-factor=2 \
          --window-size=<ancho del viewBox>,1130 --screenshot=raw.png docs/diagrams/<diagrama>.svg
      convert raw.png -strip -colors 256 PNG8:<png_dir>/<diagrama>.png

  Las figuras van en PNG y no en SVG porque Word y LibreOffice pintan el SVG distinto que un navegador
  (halo de Maljut, orden y centrado del hebreo). Cada PNG lleva el SHA-256 de su SVG en un bloque tEXt;
  tests/test_diagrams.py exige que coincida con el SVG versionado.
- Las figuras flotan arriba de la pagina anclada al parrafo que la abre (DEFAULT_ANCHORS). Si el texto
  cambia, se pasan anclas nuevas como argumentos "n=prefijo del parrafo"; sin ninguna ancla, se
  construye sin figuras para medir la paginacion (pdftotext de la primera linea de cada pagina).
- Despues: validar el .docx, exportarlo a PDF y revisarlo pagina a pagina.
"""
from __future__ import annotations

import hashlib
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path
from xml.sax.saxutils import escape

SRC, DIAGRAMS, FALLBACK, OUT = (Path(a) for a in sys.argv[1:5])

orig_xml = zipfile.ZipFile(SRC).read("word/document.xml").decode("utf-8")
ORIG = re.findall(r'<w:p><w:r><w:rPr>.*?</w:rPr><w:t xml:space="preserve">(.*?)</w:t></w:r></w:p>', orig_xml)
assert len(ORIG) == 47 and orig_xml.count("<w:p>") == 47

# ---------------------------------------------------------------- runs y parrafos
def run(text: str, *, b: bool = False, i: bool = False, raw: bool = False, sc: bool = False) -> str:
    rpr = ("<w:b/>" if b else "") + ("<w:i/>" if i else "") + ("<w:smallCaps/>" if sc else "")
    body = text if raw else escape(text)
    return f'<w:r>{"<w:rPr>" + rpr + "</w:rPr>" if rpr else ""}<w:t xml:space="preserve">{body}</w:t></w:r>'


class P:
    def __init__(self, style: str, runs: str, extra: str = "") -> None:
        self.style, self.runs, self.extra, self.sect = style, runs, extra, ""

    def xml(self) -> str:
        return f'<w:p><w:pPr><w:pStyle w:val="{self.style}"/>{self.extra}{self.sect}</w:pPr>{self.runs}</w:p>'


class Raw:  # tablas: no admiten sectPr
    def __init__(self, xml: str) -> None:
        self._xml = xml

    def xml(self) -> str:
        return self._xml


BULLET = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>'


def lead_in(raw: str) -> str:
    """Negrita para el encabezado corrido 'Algo: resto' si los dos puntos llegan pronto."""
    k = raw.find(": ")
    if 0 < k <= 120 and ". " not in raw[:k]:
        return run(raw[: k + 1], b=True, raw=True) + run(raw[k + 1 :], raw=True)
    return run(raw, raw=True)


def orig(idx: int, style: str = "Body") -> P:
    return P(style, run(ORIG[idx], raw=True))


def orig_lead(idx: int, style: str = "Body") -> P:
    return P(style, lead_in(ORIG[idx]))


def orig_bullet(idx: int) -> P:
    assert ORIG[idx].startswith("- ")
    return P("ListBullet", lead_in(ORIG[idx][2:]), BULLET)


def orig_heading(idx: int, number: str) -> P:
    title = re.sub(r"^\d+\. ", "", ORIG[idx])
    return P("Heading1", run(f"{number}. ", raw=True) + run(title, raw=True))


def heading(text: str, style: str = "Heading1") -> P:
    return P(style, run(text))


def body(text: str, style: str = "Body") -> P:
    return P(style, lead_in(escape(text)))


def plain(text: str, style: str = "Body") -> P:
    return P(style, run(text))


def bullet(text: str) -> P:
    return P("ListBullet", lead_in(escape(text)), BULLET)


# ---------------------------------------------------------------- tablas
def table(widths: list[int], header: list[str], rows: list[list[str]]) -> Raw:
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)

    def cell(text: str, w: int, head: bool) -> str:
        return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/></w:tcPr>'
                f'<w:p><w:pPr><w:pStyle w:val="TableText"/></w:pPr>{run(text, b=head)}</w:p></w:tc>')

    def row(cells: list[str], head: bool) -> str:
        trpr = "<w:trPr><w:cantSplit/>" + ("<w:tblHeader/>" if head else "") + "</w:trPr>"
        tcs = "".join(cell(c, w, head) for c, w in zip(cells, widths, strict=True))
        return f"<w:tr>{trpr}{tcs}</w:tr>"

    head_row = row(header, True).replace(
        "<w:tcPr>", '<w:tcPr><w:tcBorders><w:bottom w:val="single" w:sz="4" w:space="0" w:color="000000"/></w:tcBorders>'
    )
    # tcBorders va despues de tcW dentro de tcPr: se reordena
    head_row = re.sub(r"<w:tcPr>(<w:tcBorders>.*?</w:tcBorders>)(<w:tcW [^>]*/>)", r"<w:tcPr>\2\1", head_row)
    return Raw(
        f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/><w:jc w:val="center"/>'
        '<w:tblBorders><w:top w:val="single" w:sz="8" w:space="0" w:color="000000"/>'
        '<w:bottom w:val="single" w:sz="8" w:space="0" w:color="000000"/></w:tblBorders>'
        '<w:tblLayout w:type="fixed"/>'
        '<w:tblCellMar><w:left w:w="57" w:type="dxa"/><w:right w:w="57" w:type="dxa"/></w:tblCellMar>'
        f'<w:tblLook w:val="0020" w:firstRow="1" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="1" w:noVBand="1"/></w:tblPr>'
        f"<w:tblGrid>{grid}</w:tblGrid>{head_row}{''.join(row(r, False) for r in rows)}</w:tbl>"
    )


def table_caption(num: str, title: str) -> P:
    return P("TableCaption", run(f"Table {num}. ", sc=True) + run(title, sc=True))


# ---------------------------------------------------------------- figuras
TEXT_W_TWIPS = 11906 - 2 * 1134
EMU_W = TEXT_W_TWIPS * 635
FIGS = [
    ("01-tree-names-and-layers.svg", 1120, 1130),
    ("02-tree-flow-and-tzimtzum.svg", 1200, 1130),
    ("03-tree-engineering.svg", 1470, 1130),
]
A = "http://schemas.openxmlformats.org/drawingml/2006/main"


def figure(n: int, alt: str, caption: str) -> list[P]:
    name, vw, vh = FIGS[n - 1]
    cx, cy = EMU_W, round(EMU_W * vh / vw)
    drawing = (
        f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:effectExtent l="0" t="0" r="0" b="0"/><wp:docPr id="{n}" name="Figure {n}" descr="{escape(alt)}"/>'
        f'<wp:cNvGraphicFramePr><a:graphicFrameLocks xmlns:a="{A}" noChangeAspect="1"/></wp:cNvGraphicFramePr>'
        f'<a:graphic xmlns:a="{A}"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:nvPicPr><pic:cNvPr id="{n}" name="figure{n}.png" descr="{escape(alt)}"/><pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="rIdPng{n}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
        "</wp:inline></w:drawing></w:r>"
    )
    frame = (f'<w:framePr w:w="{TEXT_W_TWIPS}" w:hSpace="0" w:vSpace="283" w:wrap="notBeside" '
             'w:vAnchor="margin" w:hAnchor="margin" w:xAlign="center" w:yAlign="top"/>')
    return [P("Figure", drawing, frame), P("FigureCaption", run(f"Fig. {n}. ", b=True) + run(caption), frame)]


# ---------------------------------------------------------------- secciones (sectPr)
def sect(cols: int, kind: str, first: bool = False) -> str:
    refs = ('<w:headerReference w:type="default" r:id="rIdHeader"/>'
            '<w:footerReference w:type="default" r:id="rIdFooter"/>') if first else ""
    return (f'<w:sectPr>{refs}<w:type w:val="{kind}"/><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1418" w:right="1134" w:bottom="1418" w:left="1134" w:header="709" w:footer="709" w:gutter="0"/>'
            f'<w:cols w:num="{cols}" w:space="340"/>{"<w:titlePg/>" if first else ""}</w:sectPr>')


body_items: list[P | Raw] = []
section_kinds: list[tuple[int, str, bool]] = []  # en orden, una por cada corte


def end_section(cols: int, kind: str, first: bool = False) -> None:
    last = body_items[-1]
    assert isinstance(last, P), "una seccion debe terminar en parrafo"
    last.sect = sect(cols, kind, first)


def add(*items: P | Raw) -> None:
    body_items.extend(items)


PENDING_FIGS: list[tuple[int, str, str]] = []


def add_figure(n: int, alt: str, caption: str) -> None:
    """Las figuras flotan arriba de la pagina: se anclan al parrafo que abre una pagina (ver ANCHORS)."""
    PENDING_FIGS.append((n, alt, caption))


def plain_text(item: "P | Raw") -> str:
    return "".join(re.findall(r'<w:t xml:space="preserve">(.*?)</w:t>', item.xml())) if isinstance(item, P) else ""


# ================================================================= CONTENIDO
# --- cabecera (una columna)
add(
    orig(0, "Title"),
    orig(1, "Subtitle"),
    plain("E. Alcober", "Author"),
    plain("Release 1.4.0 \u00b7 December 2026 \u00b7 https://github.com/ealcober/sephirotic_flow_architecture", "Affiliation"),
    orig(2, "AbstractHeading"),
    orig(3, "Abstract"),
    P("Keywords", run("Index Terms\u2014", b=True, i=True) + run(
        "Clean Architecture, optimistic concurrency control, write-ahead logging, hash chains, shared memory, "
        "LLM agents, guardrails, process sandboxing, work graphs.")),
)
end_section(1, "nextPage", first=True)

# --- 1. Introduction (nuevo)
add(
    heading("1. Introduction"),
    plain("A system that lets a language model propose actions has to reconcile two kinds of component. The planner "
          "is stochastic: the same request can yield a different plan on every run, and any plan can be wrong or "
          "unsafe. The state it changes, the effects it triggers and the record of what happened must remain "
          "deterministic, auditable and bounded.", "BodyFirst"),
    plain("SFA addresses this with an architectural pattern rather than a framework. It separates proposal from "
          "validation, validation from publication, and publication from external effects, and gives each step a "
          "fixed place in a ten-stage pipeline organized in four concentric layers. It combines the inward dependency "
          "rule of Clean Architecture [1], command\u2013query responsibility segregation [2], optimistic concurrency "
          "control [3], write-ahead logging with group commit [4], [5], hash chaining [6] keyed with HMAC [7], and "
          "least-privilege isolation [8]. A model, when there is one, lives in a single stage (Jesed) and runs outside "
          "the state lock; everything it proposes passes deterministic checks (Guevura) before anything is "
          "materialized, and every external effect leaves a hash-chained record (Assiah)."),
    plain("The reference implementation is written in Python 3.12+ on the standard library alone and is type-checked "
          "with mypy --strict. It serves agentic workloads, such as research with checkable citations, governed "
          "text-to-SQL analytics and incident remediation behind a human gate, and non-agentic ones, such as "
          "incremental data pipelines, embedded transactional state and fixed-step loops. Its limits are part of the "
          "design: one host, no distributed consensus, no real-time guarantees and no regulatory certification."),
    plain("The specification makes five contributions: (i) a layered taxonomy whose dependency rule is enforced by "
          "tests (Section 2); (ii) a ten-node flow map with eleven canonical pairs, checked before the engine starts, "
          "whose supernal triad is sealed as a single run contract (Section 3); (iii) a write-ahead commit in two "
          "phases with versioned optimistic concurrency and a bounded repair loop that stops with a reason "
          "(Section 4); (iv) zero-copy shared numeric state, tamper-evident persistence and at-most-once external "
          "effects on one host (Sections 5 and 6); and (v) defense-in-depth guardrails, a resource-limited sandbox "
          "and a work-graph runtime with selective invalidation for long-running agentic work (Sections 7 and 8). "
          "Section 9 states the threat model, Section 10 the verification methodology and Section 11 the deployment "
          "boundaries; Section 12 concludes."),
)

# --- 2. Taxonomy (original 1)
add(orig_heading(4, "2"), orig(5, "BodyFirst"), *(orig_lead(i) for i in (6, 7, 8, 9)))
add(plain("In classical terms, Atziluth holds domain entities and pure axioms, Briah use cases and schema contracts, "
          "Yetzirah the state store and application engine, and Assiah the adapters and infrastructure. Yetzirah and "
          "Assiah both import Briah and Atziluth, and Assiah never imports Yetzirah; the AST test enforces every "
          "forbidden direction, including sfa_ai, which consumes sfa and is never imported by it. Fig. 1 places the "
          "ten nodes on the four layers."))
add_figure(1, "The Tree of Life of SFA: ten Sephirot with their Latin and Hebrew names, traditional colours and "
              "planets, eleven canonical pairs and four layers",
           "The ten Sephirot of SFA with their Latin and Hebrew names, traditional colours and planets, the eleven "
           "canonical pairs and the four layers (Olamot). Generated from the axioms by docs/diagrams/build_diagrams.py.")

# --- 3. Flow topology (nuevo)
add(
    heading("3. Flow Topology and the Supernal Triad"),
    plain("The ten indices of SephirotNode (0..9) name the stages of the engine\u2019s pipeline (Table I); eleven "
          "canonical pairs connect them (Table II), which makes 22 directed arcs when each pair is walked in both "
          "directions. validate_topology_axioms() checks contiguous indices, the number of pairs, that the edges are "
          "distinct and that the graph is connected by breadth-first search from Keter; SephiroticEngine raises "
          "RuntimeError at construction when the check fails. The topology documents the flow without constraining "
          "execution: the engine runs a fixed pipeline of optional stage hooks, of which only jesed_mutate and "
          "guevura_validate are required.", "BodyFirst"),
    table_caption("I", "Nodes, engine hooks and stages"),
    table([1250, 1700, 1699], ["Node", "Engine hook", "Stage"], [
        ["0 Keter", "keter_dispatch", "Dispatches the intent: one entry point"],
        ["1 Jojma", "jojma_ingest", "Ingests the raw signal"],
        ["2 Bina", "bina_parse", "Types the payload; seals the contract"],
        ["3 Jesed", "jesed_mutate (required)", "Proposes the candidate outside the lock"],
        ["4 Guevura", "guevura_validate (required), shin_reconciler", "Validates invariants; defects return"],
        ["5 Tiferet", "before_commit, external_materialize, on_commit", "Materializes, then publishes"],
        ["6 Netsaj", "netsaj_schedule", "Runs the post-commit hook"],
        ["7 Hod", "rota_codec, undo(), redo()", "Keeps the bounded audit history"],
        ["8 Yesod", "yesod_project", "Projects the view; ApprovalPackage"],
        ["9 Maljut", "maljut_sink", "Delivers the view; external effects"],
    ]),
    plain("Daat is not an eleventh node. It is an ephemeral context bus, DAAT_ABYSS_BUS, a contextvars.ContextVar "
          "bound at the start of dispatch_outcome() and reset in a finally block. It carries request-scoped metadata "
          "isolated per thread and per coroutine, and it hosts the Shin reconciler during bounded repair: structured "
          "defects reach Shin through it.", "BodyAfterTable"),
    table_caption("II", "The eleven canonical pairs"),
    table([450, 1874, 450, 1875], ["#", "Pair", "#", "Pair"], [
        ["1", "Keter \u2013 Jojma", "7", "Tiferet \u2013 Netsaj"],
        ["2", "Jojma \u2013 Bina", "8", "Tiferet \u2013 Hod"],
        ["3", "Bina \u2013 Jesed", "9", "Tiferet \u2013 Yesod"],
        ["4", "Bina \u2013 Guevura", "10", "Hod \u2013 Yesod"],
        ["5", "Jesed \u2013 Guevura", "11", "Yesod \u2013 Maljut"],
        ["6", "Guevura \u2013 Tiferet", "", ""],
    ]),
    body("The supernal triad as one unit: Keter, Jojma and Bina act as one sealed unit. A single immutable "
         "RunContract carries the goal and budgets (Keter), the declared artifacts (Jojma) and the tool and source "
         "boundaries (Bina). It is sealed once, before the descent, and reaches Guevura through canonical pair 4 "
         "(Bina\u2013Guevura); nothing below rewrites it. In the engine the triad runs as _normalize_intent (Keter, "
         "then Jojma, then Bina), always before Jesed and with nothing in between, and contract_hash() identifies the "
         "contract in every approval package and trace record.", "BodyAfterTable"),
    body("Descent and returns: every dispatch descends from 0 to 9 (Or Yashar). Returns travel back along canonical "
         "pairs (Or Chozer): Guevura returns its defects through Daat and Shin to Jesed until the candidate is valid "
         "or the budget ends; undo() lets Hod restore Tiferet and re-project Yesod; Maljut closes the circle back to "
         "Keter when execute_with_observation() feeds tool observations into the next intent. Whatever returns from "
         "below re-enters from the top, which preserves the direction of the Tzimtzum: observations arrive as data "
         "inside the next intent, and graph invalidations as work orders for a declared ancestor."),
    plain("Fig. 2 draws this flow with the role of each stage, and Fig. 3 the engineering view of the same tree. The "
          "three figures are generated from the axioms by docs/diagrams/build_diagrams.py; tests/test_diagrams.py "
          "fails when a figure and the code disagree, and when a figure of this document was not rendered from the "
          "current diagram."),
)
add_figure(2, "The flow through the Tree: the descent from 0 to 9, the returns, the sealing of the supernal triad "
              "and the role of each stage",
           "The flow through the Tree: the descent from 0 to 9 (Or Yashar), the returns along canonical pairs "
           "(Or Chozer), the sealing of the supernal triad (Tzimtzum) and the role of each stage.")

# --- 4. Pipeline (original 2)
add(orig_heading(10, "4"), orig(11, "BodyFirst"), *(orig_lead(i, "ListNumber") for i in (12, 13, 14, 15, 16)))
add(
    plain("Defaults bound the work of every dispatch: max_reconciliation_steps K = 3 and max_cas_retries = 8, so "
          "Guevura runs at most 24 times per dispatch; the Hod history keeps max_history = 1000 states; and "
          "verify_rota = True checks every snapshot. On a version conflict the engine retries the compare-and-swap; "
          "when merge_on_conflict is provided it merges the candidate with the concurrent state, and the merged "
          "state passes Guevura again before it is committed. Every dispatch ends with one of the statuses of "
          "Table III, reported by DispatchOutcome together with the structured defects, their fingerprint history "
          "and the attempts used.", "BodyFirst"),
    table_caption("III", "Terminal statuses of a dispatch"),
    table([1150, 3499], ["Status", "Meaning"], [
        ["accepted", "The candidate passed Guevura and was published."],
        ["blocked", "A blocking defect was found; no retry."],
        ["stalled", "The same defect fingerprint repeated (opt-in via stall_patience)."],
        ["exhausted", "The repair budget is spent; the last invalid draft is not published."],
        ["rejected", "The candidate is invalid and there is no reconciler."],
        ["cas_conflict", "Version conflicts outlasted max_cas_retries."],
    ]),
    plain("Fig. 3 maps each hook to its node, together with the two commit phases, the Daat bus, the repair loop, "
          "work graphs and the harness.", "BodyAfterTable"),
)
add_figure(3, "Engineering view of the Tree: engine hooks per node, the two commit phases, the Daat context bus, the "
              "repair loop, work graphs and the harness",
           "Engineering view of the Tree: the engine hook of each node, the two phases of the write-ahead commit, "
           "the Daat context bus, the repair loop, work graphs and the harness.")

# --- 5. ZeroGCBuffer (original 3)
add(orig_heading(17, "5"), orig(18, "BodyFirst"), *(orig_bullet(i) for i in (19, 20, 21, 22, 23)))
add(
    plain("Table IV reproduces the benchmark of benchmarks/bench_zero_gc.py (Python 3.14, Linux). The buffer is not "
          "the fastest structure inside one process; its value is that several processes share one contiguous "
          "segment, updated in place, with no copies and no allocations in the hot loop. The benchmark measures "
          "throughput and allocations, not latency guarantees.", "BodyFirst"),
    table_caption("IV", "Zero-GC buffer against Python heap structures"),
    table([1349, 1100, 1100, 1100], ["Metric", "ZeroGCBuffer", "Immutable dataclasses", "Mutable list"], [
        ["Throughput (ticks/s)", "220,901", "39,184", "746,721"],
        ["Mean latency", "4.53 \u00b5s", "25.52 \u00b5s", "\u2014"],
        ["Hot-loop heap (tracemalloc)", "0 B net", "4,352 B peak", "\u2014"],
    ]),
    plain("3 levels, 30 slots, 5,000 ticks, median of 5 runs. The mutable list runs in a single process.", "TableNote"),
)

# --- 6. WAL (original 4)
add(orig_heading(24, "6"), orig(25, "BodyFirst"), orig(26, "Code"), *(orig_bullet(i) for i in (27, 28, 29)))
add(
    heading("6.1. One Log, Several Writers", "Heading2"),
    plain("Several IdempotentActionLog instances, in one process or in several, can share one log. Every write is "
          "conditioned on the head of the WAL: WriteAheadLogSink.append_if_head() appends only when the head read "
          "under the exclusive lock is the one the instance last observed, and raises WalHeadMismatch otherwise; the "
          "instance then re-reads the log and decides again. A negative decision (the action is already prepared or "
          "committed) is final only when the head has not moved. recover_with_head() returns the records and the "
          "head read together, and compaction passes the expected head so that it never discards a record written "
          "concurrently.", "BodyFirst"),
    plain("Two processes executing the same 100 actions run each effect exactly once (tests/test_plan_04.py). "
          "Without a concurrent writer the conditioned write costs the same as a plain append: 180.2 against "
          "181.2 \u00b5s per execute over 2,000 actions without fsync, measured on the design prototype. The ceiling "
          "is the re-read: when instances alternate, each one re-reads the log in O(n), 2,295 \u00b5s per execute at "
          "200 actions and 4,251 \u00b5s at 400. Compaction rewrites the chain, so head() is re-anchored after "
          "compacting."),
)

# --- 7. Guardrails (original 5)
add(orig_heading(30, "7"), orig(31, "BodyFirst"), *(orig_bullet(i) for i in (32, 33, 34, 35)))

# --- 8. Harness (original 7)
add(orig_heading(41, "8"), orig(42, "BodyFirst"), *(orig_bullet(i) for i in (43, 44, 45, 46)))

# --- 9. Threat model (nuevo)
add(
    heading("9. Security and Threat Model"),
    plain("SFA treats three inputs as untrusted: the output of the planner (the code, SQL and tool calls it "
          "proposes), the observations that tools return, and the bytes of the log on disk. Code and SQL pass "
          "allowlist guards before execution, and approved code runs in a resource-limited child process. Tool calls "
          "pass HarnessPolicyGate, and observations return to Keter as data inside a single-line JSON envelope that "
          "cannot open prompt lines. Log frames are verified by CRC32 and a hash chain on open; with an HMAC key, "
          "tampering by anyone without the key is detected, and anchoring head() outside the file detects tail "
          "truncation.", "BodyFirst"),
    plain("The guards are defense in depth. The enforcement boundaries are the database role and the deployment "
          "sandbox: a READ ONLY role with statement_timeout, and kernel or hypervisor isolation for untrusted "
          "multi-tenant code; filesystem reads by sandboxed code are confined by the deployment layer. Table V lists "
          "each boundary, the standard-library contract SFA provides and the production adapter that reinforces or "
          "replaces it."),
    table_caption("V", "Boundaries, core contracts and production adapters"),
    table([1000, 2349, 1300], ["Boundary", "SFA contract (stdlib)", "Production adapter"], [
        ["Execution sandbox", "SubprocessPythonSandbox: python -I -S, env={}, RLIMIT_CPU, RLIMIT_FSIZE=0, RLIMIT_AS "
         "or RLIMIT_DATA; optional user and network namespaces", "Firecracker, gVisor, Wasmtime"],
        ["Tool boundary", "HarnessPolicyGate: tools, sources, argument shape and call budget; observations as "
         "untrusted data", "Policy engine (OPA), per-tool credentials"],
        ["Database", "READ ONLY role with statement_timeout (required); SqlReadOnlyGuard (defense in depth)",
         "SQL AST parser per dialect (sqlglot)"],
        ["Persistence", "Hash-chained WAL, HMAC-SHA256, external head(); IdempotentActionLog",
         "PostgreSQL, SQLite WAL mode, EventStoreDB"],
        ["Concurrency", "Write-ahead commit, dispatch_async(), rollback_plan()", "Temporal, Ray"],
        ["Shared memory", "ZeroGCBuffer with ipc_lock()", "Lock-free atomics (C, Rust)"],
    ]),
)

# --- 10. Verification (nuevo)
add(
    heading("10. Verification Methodology"),
    plain("Each guarantee in this specification has an executable check, and the checks are themselves shown to fail "
          "when the guarantee they protect is removed.", "BodyAfterTable"),
    bullet("Static analysis: mypy in strict mode and ruff report no findings."),
    bullet("Test suite: on Linux with Python 3.12 and 3.14, 333 tests pass and one is skipped; the skipped test "
           "measures the ten-second limit of msvcrt.locking, which exists only on Windows. On Windows 11 the suite "
           "runs from an NTFS clone with Python 3.12 and 3.14, skipping the tests that need POSIX, and the eight "
           "examples exit with status 0."),
    bullet("Structural tests: tests/test_architecture.py enforces the dependency rule over the AST of every module; "
           "tests/test_diagrams.py regenerates the three figures from the axioms and checks that the figures of "
           "this document are rendered from them; tests/test_readme_commands.py runs the Python blocks of the README as written."),
    bullet("Mutation by reversal: docs/plans/01-sondas/reversiones.py applies 125 targeted mutations, each removing "
           "one guarantee from a copy of the tree, and runs the tests tied to it; all 125 are detected."),
    bullet("Real database engines: the bypass vectors of the table allowlist run against SQLite 3, PostgreSQL 16 and "
           "MySQL 8.0, and the case rule also against Firebird 3. With tables listed as Section 7 prescribes, the "
           "guard accepts no vector that an engine reads."),
    bullet("Release control: docs/plans/02-sondas/control_publicacion.py checks that no secrets or personal paths "
           "are versioned, that no file exceeds 1 MiB, that the version agrees across pyproject.toml, CITATION.cff, "
           "the README, claude.md and the name and title of this document, and that relative links resolve. In "
           "release mode it also requires a clean tree synchronized with origin, the release tag on HEAD, a package "
           "that builds without deprecation warnings and, for a public repository, private vulnerability reporting, "
           "secret scanning and push protection."),
)

# --- 11. Production boundaries (original 6)
add(orig_heading(36, "11"), orig(37, "BodyFirst"), *(orig_lead(i, "ListNumber") for i in (38, 39, 40)))
add(body("Limits of this release: SFA runs on one host, with no distributed consensus, no real-time guarantees and "
         "no regulatory certification. SephiroticGraphRuntime keeps graph state in one process; persisting it across "
         "restarts belongs to the deployer. SubprocessPythonSandbox requires POSIX. SqlReadOnlyGuard is lexical and "
         "does not replace the database role. A shared IdempotentActionLog re-reads the log in O(n) when instances "
         "alternate writes (Section 6.1)."))

# --- 12. Conclusion (nuevo)
add(
    heading("12. Conclusion"),
    plain("SFA turns the separation between a stochastic planner and a deterministic system into structure: a sealed "
          "contract at the top of the tree, one stage where proposals are made and one where they are judged, a "
          "write-ahead commit that materializes before it publishes, and a log that makes every external effect "
          "auditable and at most once. Returns travel back along canonical pairs and re-enter from the top, so the "
          "direction of the flow holds even when observations, defects and invalidations come back from below.",
          "BodyFirst"),
    plain("The implementation uses only the Python standard library, and the guarantees in this specification carry "
          "executable checks, so the pattern can be adopted incrementally and audited in place. Its extension seams "
          "at Assiah (kernel isolation, database roles, distributed logs) name the point where a deployment takes "
          "over."),
)

# --- References
REFS = [
    "R. C. Martin, Clean Architecture: A Craftsman\u2019s Guide to Software Structure and Design. Upper Saddle "
    "River, NJ, USA: Prentice Hall, 2017.",
    "M. Fowler, \u201cCQRS,\u201d martinfowler.com, 2011. [Online]. Available: https://martinfowler.com/bliki/CQRS.html",
    "H. T. Kung and J. T. Robinson, \u201cOn optimistic methods for concurrency control,\u201d ACM Trans. Database "
    "Syst., vol. 6, no. 2, pp. 213\u2013226, 1981.",
    "C. Mohan, D. Haderle, B. Lindsay, H. Pirahesh, and P. Schwarz, \u201cARIES: A transaction recovery method "
    "supporting fine-granularity locking and partial rollbacks using write-ahead logging,\u201d ACM Trans. Database "
    "Syst., vol. 17, no. 1, pp. 94\u2013162, 1992.",
    "D. J. DeWitt, R. H. Katz, F. Olken, L. D. Shapiro, M. R. Stonebraker, and D. Wood, \u201cImplementation "
    "techniques for main memory database systems,\u201d in Proc. ACM SIGMOD Int. Conf. Management of Data, 1984, "
    "pp. 1\u20138.",
    "S. Haber and W. S. Stornetta, \u201cHow to time-stamp a digital document,\u201d J. Cryptology, vol. 3, no. 2, "
    "pp. 99\u2013111, 1991.",
    "H. Krawczyk, M. Bellare, and R. Canetti, \u201cHMAC: Keyed-hashing for message authentication,\u201d RFC 2104, "
    "1997.",
    "J. H. Saltzer and M. D. Schroeder, \u201cThe protection of information in computer systems,\u201d Proc. IEEE, "
    "vol. 63, no. 9, pp. 1278\u20131308, 1975.",
]
add(P("ReferencesHeading", run("References")))
add(*(P("Reference", run(f"[{k}]\t") + run(r)) for k, r in enumerate(REFS, 1)))

# anclas: "n=prefijo del parrafo" en argv[5:]; "-" construye sin figuras (para medir la paginacion)
DEFAULT_ANCHORS = {"1": "Layer 2 - Briah", "2": "In classical terms", "3": "Defaults bound the work"}
ANCHORS = {} if sys.argv[5:] == ["-"] else dict(a.split("=", 1) for a in sys.argv[5:]) or DEFAULT_ANCHORS
for n, alt, caption in PENDING_FIGS:
    prefix = ANCHORS.get(str(n))
    if prefix is None:
        continue
    at = [k for k, it in enumerate(body_items) if plain_text(it).startswith(escape(prefix))]
    assert len(at) == 1, (n, prefix, len(at))
    body_items[at[0]:at[0]] = figure(n, alt, caption)

# la ultima seccion lleva su sectPr en el body
FINAL_SECT = sect(2, "continuous")

# ================================================================= ENSAMBLADO
NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
      f'xmlns:a="{A}" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')
document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<w:document {NS}><w:body>{"".join(it.xml() for it in body_items)}{FINAL_SECT}</w:body></w:document>')

# --- comprobacion: el texto de cada parrafo original sigue ahi
new_paras = ["".join(re.findall(r'<w:t xml:space="preserve">(.*?)</w:t>', p))
             for p in re.findall(r"<w:p>.*?</w:p>", document)]
for k, t in enumerate(ORIG):
    expect = t[2:] if t.startswith("- ") else t
    expect = re.sub(r"^\d+\. ", "", expect) if k in (4, 10, 17, 24, 30, 36, 41) else expect
    hits = [p for p in new_paras if p == expect or (k in (4, 10, 17, 24, 30, 36, 41) and p.endswith(". " + expect))]
    assert len(hits) == 1, (k, expect[:60])
assert document.count("(SFA) v1.4.0") >= 1

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
STYLES = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{W}">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="20"/><w:szCs w:val="20"/><w:lang w:val="en-US" w:eastAsia="en-US" w:bidi="ar-SA"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:widowControl/><w:spacing w:after="0" w:line="240" w:lineRule="auto"/><w:jc w:val="both"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/><w:pPr><w:widowControl/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="Body"><w:name w:val="Body Text Indented"/><w:basedOn w:val="Normal"/><w:qFormat/><w:pPr><w:widowControl/><w:ind w:firstLine="255"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="BodyFirst"><w:name w:val="Body Text First"/><w:basedOn w:val="Normal"/><w:next w:val="Body"/><w:qFormat/><w:pPr><w:widowControl/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="BodyAfterTable"><w:name w:val="Body Text After Table"/><w:basedOn w:val="BodyFirst"/><w:next w:val="Body"/><w:pPr><w:spacing w:before="160"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Subtitle"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="0" w:after="160"/><w:jc w:val="center"/></w:pPr><w:rPr><w:b/><w:sz w:val="44"/><w:szCs w:val="44"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Subtitle"><w:name w:val="Subtitle"/><w:basedOn w:val="Normal"/><w:next w:val="Author"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:after="240"/><w:jc w:val="center"/></w:pPr><w:rPr><w:i/><w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Author"><w:name w:val="Author"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:after="40"/><w:jc w:val="center"/></w:pPr><w:rPr><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Affiliation"><w:name w:val="Affiliation"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:after="360"/><w:jc w:val="center"/></w:pPr><w:rPr><w:i/><w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="AbstractHeading"><w:name w:val="Abstract Heading"/><w:basedOn w:val="Normal"/><w:next w:val="Abstract"/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:after="80"/><w:jc w:val="center"/></w:pPr><w:rPr><w:b/><w:smallCaps/><w:sz w:val="20"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Abstract"><w:name w:val="Abstract"/><w:basedOn w:val="Normal"/><w:pPr><w:widowControl/><w:spacing w:after="120"/><w:ind w:left="680" w:right="680"/></w:pPr><w:rPr><w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Keywords"><w:name w:val="Keywords"/><w:basedOn w:val="Abstract"/><w:pPr><w:spacing w:after="0"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="BodyFirst"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="240" w:after="100"/><w:jc w:val="left"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="BodyFirst"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="160" w:after="60"/><w:jc w:val="left"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:i/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="ReferencesHeading"><w:name w:val="References Heading"/><w:basedOn w:val="Heading1"/><w:next w:val="Reference"/></w:style>
<w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/><w:basedOn w:val="Normal"/><w:pPr><w:widowControl/><w:spacing w:before="40"/><w:ind w:left="227" w:hanging="170"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="ListNumber"><w:name w:val="List Number"/><w:basedOn w:val="Normal"/><w:pPr><w:widowControl/><w:spacing w:before="40"/><w:ind w:left="0"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="Code"><w:name w:val="Code"/><w:basedOn w:val="Normal"/><w:pPr><w:keepLines/><w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/><w:spacing w:before="80" w:after="80"/><w:jc w:val="center"/></w:pPr><w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/><w:sz w:val="14"/><w:szCs w:val="14"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Figure"><w:name w:val="Figure"/><w:basedOn w:val="Normal"/><w:next w:val="FigureCaption"/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="200" w:after="60"/><w:jc w:val="center"/></w:pPr></w:style>
<w:style w:type="paragraph" w:styleId="FigureCaption"><w:name w:val="caption"/><w:basedOn w:val="Normal"/><w:qFormat/><w:pPr><w:keepLines/><w:spacing w:after="240"/><w:jc w:val="center"/></w:pPr><w:rPr><w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="TableCaption"><w:name w:val="Table Caption"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="200" w:after="80"/><w:jc w:val="center"/></w:pPr><w:rPr><w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="TableText"><w:name w:val="Table Text"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="20" w:after="20"/><w:jc w:val="left"/></w:pPr><w:rPr><w:sz w:val="15"/><w:szCs w:val="15"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="TableNote"><w:name w:val="Table Note"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:before="40" w:after="160"/><w:jc w:val="center"/></w:pPr><w:rPr><w:i/><w:sz w:val="15"/><w:szCs w:val="15"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Reference"><w:name w:val="Reference"/><w:basedOn w:val="Normal"/><w:pPr><w:widowControl/><w:tabs><w:tab w:val="left" w:pos="397"/></w:tabs><w:spacing w:after="40"/><w:ind w:left="397" w:hanging="397"/></w:pPr><w:rPr><w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Header"><w:name w:val="header"/><w:basedOn w:val="Normal"/><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="4" w:space="4" w:color="808080"/></w:pBdr><w:jc w:val="center"/></w:pPr><w:rPr><w:i/><w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Footer"><w:name w:val="footer"/><w:basedOn w:val="Normal"/><w:pPr><w:jc w:val="center"/></w:pPr><w:rPr><w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr></w:style>
<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>
</w:styles>'''

NUMBERING = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering xmlns:w="{W}"><w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="singleLevel"/><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="\u2022"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="227" w:hanging="170"/></w:pPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>'''

SETTINGS = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="{W}"><w:defaultTabStop w:val="397"/><w:autoHyphenation/><w:consecutiveHyphenLimit w:val="2"/><w:hyphenationZone w:val="284"/><w:doNotHyphenateCaps/><w:characterSpacingControl w:val="doNotCompress"/><w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>'''

HEADER = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:hdr xmlns:w="{W}"><w:p><w:pPr><w:pStyle w:val="Header"/></w:pPr><w:r><w:t xml:space="preserve">Sephirotic Flow Architecture (SFA) v1.4.0 \u2014 Institutional Reference Specification</w:t></w:r></w:p></w:hdr>'''

FOOTER = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:ftr xmlns:w="{W}"><w:p><w:pPr><w:pStyle w:val="Footer"/></w:pPr><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>'''

R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
doc_rels = [
    ("rIdStyles", f"{R}/styles", "styles.xml"),
    ("rIdSettings", f"{R}/settings", "settings.xml"),
    ("rIdNumbering", f"{R}/numbering", "numbering.xml"),
    ("rIdHeader", f"{R}/header", "header1.xml"),
    ("rIdFooter", f"{R}/footer", "footer1.xml"),
]
media: dict[str, bytes] = {}
def with_source(png: bytes, svg: bytes) -> bytes:
    """Mete en el PNG un bloque tEXt con el SHA-256 del SVG del que sale (lo lee tests/test_diagrams.py)."""
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and png[12:16] == b"IHDR"
    data = b"sfa-source-sha256\x00" + hashlib.sha256(svg).hexdigest().encode("ascii")
    chunk = struct.pack(">I", len(data)) + b"tEXt" + data + struct.pack(">I", zlib.crc32(b"tEXt" + data))
    return png[:33] + chunk + png[33:]


for n, (name, _, _) in enumerate(FIGS, 1):
    stem = name[:-4]
    media[f"word/media/{stem}.png"] = with_source((FALLBACK / f"{stem}.png").read_bytes(), (DIAGRAMS / name).read_bytes())
    doc_rels += [(f"rIdPng{n}", f"{R}/image", f"media/{stem}.png")]
DOC_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(f'<Relationship Id="{i}" Type="{t}" Target="{g}"/>' for i, t, g in doc_rels)
            + "</Relationships>")

CT = "application/vnd.openxmlformats-officedocument.wordprocessingml"
CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Default Extension="png" ContentType="image/png"/>'
    f'<Override PartName="/word/document.xml" ContentType="{CT}.document.main+xml"/>'
    f'<Override PartName="/word/styles.xml" ContentType="{CT}.styles+xml"/>'
    f'<Override PartName="/word/settings.xml" ContentType="{CT}.settings+xml"/>'
    f'<Override PartName="/word/numbering.xml" ContentType="{CT}.numbering+xml"/>'
    f'<Override PartName="/word/header1.xml" ContentType="{CT}.header+xml"/>'
    f'<Override PartName="/word/footer1.xml" ContentType="{CT}.footer+xml"/>'
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    '</Types>'
)
ROOT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    f'<Relationship Id="rId1" Type="{R}/officeDocument" Target="word/document.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
    '</Relationships>'
)
CORE = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
    '<dc:title>Sephirotic Flow Architecture (SFA) v1.4.0</dc:title>'
    '<dc:subject>Institutional Reference Specification</dc:subject><dc:creator>E. Alcober</dc:creator>'
    '<dc:language>en-US</dc:language></cp:coreProperties>'
)

parts = {
    "[Content_Types].xml": CONTENT_TYPES, "_rels/.rels": ROOT_RELS, "docProps/core.xml": CORE,
    "word/document.xml": document, "word/styles.xml": STYLES, "word/settings.xml": SETTINGS,
    "word/numbering.xml": NUMBERING, "word/header1.xml": HEADER, "word/footer1.xml": FOOTER,
    "word/_rels/document.xml.rels": DOC_RELS,
}
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for name, text in parts.items():
        z.writestr(zipfile.ZipInfo(name, (2026, 12, 24, 0, 0, 0)), text.encode("utf-8"), zipfile.ZIP_DEFLATED)
    for name, data in media.items():
        z.writestr(zipfile.ZipInfo(name, (2026, 12, 24, 0, 0, 0)), data,
                   zipfile.ZIP_STORED if name.endswith(".png") else zipfile.ZIP_DEFLATED)
print("parrafos:", len(new_paras), "| original conservado: 47/47 | bytes:", OUT.stat().st_size)
