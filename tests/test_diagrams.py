"""Los diagramas SVG del README salen de los axiomas y no pueden desviarse de ellos (plan 02, P13)."""
from __future__ import annotations

import hashlib
import importlib.util
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from sfa.atziluth.axioms import CANONICAL_ROTA_PAIRS, SephirotNode

ROOT = Path(__file__).resolve().parents[1]
DIAGRAMS_DIR = ROOT / "docs" / "diagrams"
FILES = ("01-tree-names-and-layers.svg", "02-tree-flow-and-tzimtzum.svg", "03-tree-engineering.svg")
SVG = "{http://www.w3.org/2000/svg}"


def _elements(filename: str) -> list[ET.Element]:
    return list(ET.parse(DIAGRAMS_DIR / filename).getroot().iter())


@pytest.mark.parametrize("filename", FILES)
def test_diagram_is_well_formed_and_self_contained(filename: str) -> None:
    elements = _elements(filename)  # ET.parse falla si el XML no esta bien formado
    assert elements[0].tag == f"{SVG}svg"
    tags = {element.tag for element in elements}
    assert not tags & {f"{SVG}script", f"{SVG}image", f"{SVG}foreignObject", f"{SVG}style"}
    for element in elements:
        for name, value in element.attrib.items():
            if name.endswith("href") or "url(" in value:
                assert value.startswith("#") or value.startswith("url(#"), (name, value)


@pytest.mark.parametrize("filename", FILES)
def test_diagram_matches_the_axioms(filename: str) -> None:
    elements = _elements(filename)
    nodes = {int(e.attrib["data-node"]): e.attrib["data-name"] for e in elements if "data-node" in e.attrib}
    assert nodes == {int(node): node.name for node in SephirotNode}
    pairs = sorted(
        (int(e.attrib["data-pair"]), int(e.attrib["data-from"]), int(e.attrib["data-to"]))
        for e in elements
        if "data-pair" in e.attrib
    )
    assert pairs == sorted((pair, int(origin), int(target)) for pair, origin, target in CANONICAL_ROTA_PAIRS)
    # Daat es un bus: esta en el diagrama, pero no cuenta como nodo.
    bus = [e for e in elements if "data-bus" in e.attrib]
    assert len(bus) == 1 and "data-node" not in bus[0].attrib
    assert [e.attrib["data-layer"] for e in elements if "data-layer" in e.attrib] == [
        "atziluth", "briah", "yetzirah", "assiah",
    ]
    # La triada superior va unida como una sola unidad.
    assert len([e for e in elements if e.attrib.get("data-triad") == "run-contract"]) == 1


def test_diagrams_are_up_to_date() -> None:
    spec = importlib.util.spec_from_file_location("build_diagrams", DIAGRAMS_DIR / "build_diagrams.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert tuple(module.DIAGRAMS) == FILES
    for filename, build in module.DIAGRAMS.items():
        assert (DIAGRAMS_DIR / filename).read_text(encoding="utf-8") == build(), filename


def test_readme_embeds_the_three_diagrams_in_order() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    embedded = re.findall(r"!\[[^\]]*\]\(docs/diagrams/([^)]+\.svg)\)", readme)
    assert tuple(embedded) == FILES
    assert "KÉTER (Root Intent Dispatcher)" not in readme  # el diagrama de texto ya no esta


def _png_text(png: bytes) -> dict[str, str]:
    chunks: dict[str, str] = {}
    pos = 8
    while pos < len(png):
        (length,) = struct.unpack(">I", png[pos : pos + 4])
        kind, data = png[pos + 4 : pos + 8], png[pos + 8 : pos + 8 + length]
        if kind == b"tEXt":
            key, _, value = data.partition(b"\x00")
            chunks[key.decode("latin-1")] = value.decode("latin-1")
        pos += 12 + length
    return chunks


def test_whitepaper_figures_come_from_the_current_diagrams() -> None:
    # El whitepaper lleva cada diagrama como PNG rasterizado del SVG: Word y LibreOffice pintan el SVG
    # distinto que un navegador (halo de Maljut, orden y centrado del hebreo). Cada PNG guarda el SHA-256
    # de su SVG; si un diagrama cambia, el .docx hay que rehacerlo con el nuevo.
    (paper,) = (ROOT / "docs" / "paper").glob("*.docx")
    with zipfile.ZipFile(paper) as docx:
        media = sorted(name for name in docx.namelist() if name.startswith("word/media/"))
        assert media == sorted(f"word/media/{filename[:-4]}.png" for filename in FILES)
        for filename in FILES:
            png = docx.read(f"word/media/{filename[:-4]}.png")
            digest = hashlib.sha256((DIAGRAMS_DIR / filename).read_bytes()).hexdigest()
            assert _png_text(png).get("sfa-source-sha256") == digest, filename
