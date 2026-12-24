"""P14 del plan 02: control de publicacion del repositorio (solo lectura).

    python docs/plans/02-sondas/control_publicacion.py               # estado final: arbol limpio y origin al dia
    python docs/plans/02-sondas/control_publicacion.py --pre-commit  # sin las comprobaciones de estado de git
    python docs/plans/02-sondas/control_publicacion.py --release     # ademas, la etiqueta v<version> en HEAD
                                                                     # y la construccion del paquete (necesita red)

Termina con codigo 0 solo si todas las comprobaciones pasan. La busqueda de secretos es por
patrones: descarta lo evidente, no garantiza la ausencia de secretos.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MODE = "--release" if "--release" in sys.argv else "--pre-commit" if "--pre-commit" in sys.argv else "final"

SECRETS = re.compile(
    r"sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|BEGIN (?:RSA|OPENSSH|EC|DSA) PRIVATE KEY|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|api[_-]?key\s*[:=]\s*['\"][A-Za-z0-9_\-]{16,}['\"]",
    re.IGNORECASE,
)
# Con barra normal o invertida: una ruta de WSL vista desde Windows es \\wsl.localhost\<distro>\home\<usuario>\...
PERSONAL_PATHS = re.compile(
    r"[\\/]home[\\/][a-z][a-z0-9_-]+[\\/]|[\\/]media[\\/][a-z][a-z0-9_-]+[\\/]|[A-Za-z]:\\Users\\[A-Za-z0-9]"
)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
failures: list[str] = []


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"[{'OK' if ok else 'FALLA'}] {name}{': ' + detail if detail else ''}")
    if not ok:
        failures.append(name)


tracked = [ROOT / line for line in git("ls-files").splitlines()]
texts: dict[Path, str] = {}
binaries: list[str] = []
for path in tracked:
    data = path.read_bytes()
    if b"\x00" in data[:8192]:
        binaries.append(str(path.relative_to(ROOT)))
    else:
        texts[path] = data.decode("utf-8", errors="replace")

print(f"control de publicacion | modo: {MODE} | ficheros versionados: {len(tracked)}")

# 1. Secretos
hits = [f"{p.relative_to(ROOT)}" for p, text in texts.items() if SECRETS.search(text)]
check("secretos en el arbol (patrones)", not hits, ", ".join(hits))
history = subprocess.run(["git", "log", "--all", "-p", "--no-color"], cwd=ROOT, capture_output=True).stdout
added = [line for line in history.decode("utf-8", errors="replace").splitlines() if line.startswith("+")]
check("secretos en el historial (patrones)", not any(SECRETS.search(line) for line in added))

# 2. Datos personales
hits = [f"{p.relative_to(ROOT)}" for p, text in texts.items() if PERSONAL_PATHS.search(text)]
check("rutas de usuario en ficheros versionados", not hits, ", ".join(hits))

# 3. Arbol
junk = [str(p.relative_to(ROOT)) for p in tracked if "__pycache__" in p.parts or p.suffix == ".pyc" or "egg-info" in str(p)]
check("sin caches ni metadatos de empaquetado versionados", not junk, ", ".join(junk))
big = [f"{p.relative_to(ROOT)} ({p.stat().st_size // 1024} KiB)" for p in tracked if p.stat().st_size > 1024 * 1024]
check("ningun fichero de mas de 1 MiB", not big, ", ".join(big))
# El PDF del whitepaper, si esta, lleva el mismo nombre que el .docx: "version en el whitepaper" ata los dos.
docx = [b for b in binaries if b.endswith(".docx")]
check(
    "los unicos binarios son el whitepaper y su PDF",
    len(docx) == 1 and set(binaries) <= {docx[0], docx[0][: -len(".docx")] + ".pdf"},
    ", ".join(binaries),
)

# 4. Completitud
for name in ("LICENSE", "CITATION.cff", "README.md", "pyproject.toml"):
    check(f"existe {name}", (ROOT / name).is_file())
read = lambda name: (ROOT / name).read_text(encoding="utf-8")  # noqa: E731
version = re.search(r'^version = "([^"]+)"', read("pyproject.toml"), re.M)
assert version is not None
v = version.group(1)
check("version en CITATION.cff", re.search(rf"^version: {re.escape(v)}$", read("CITATION.cff"), re.M) is not None, v)
check("version en README (cita BibTeX)", f"version     = {{{v}}}" in read("README.md"), v)
check("version en claude.md", f"v{v}" in read("claude.md"), v)
# Garantiza que el whitepaper se abre en cada version; que diga lo mismo que el codigo lo revisa /champliar-docs.
papers = sorted((ROOT / "docs" / "paper").glob("*.docx"))
check(
    "version en el whitepaper",
    len(papers) == 1
    and papers[0].name == f"SFA_English_Whitepaper_v{v}.docx"
    and f"(SFA) v{v}" in zipfile.ZipFile(papers[0]).read("word/document.xml").decode("utf-8"),
    ", ".join(p.name for p in papers) or "ninguno",
)
broken = []
for path, text in texts.items():
    if path.suffix != ".md":
        continue
    for target in LINK.findall(text):
        if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
            continue
        if not (path.parent / target.split("#")[0]).exists():
            broken.append(f"{path.relative_to(ROOT)} -> {target}")
check("enlaces relativos de los .md", not broken, "; ".join(broken[:6]) + (f" (+{len(broken) - 6})" if len(broken) > 6 else ""))

# 5. Integridad
if MODE != "--pre-commit":
    check("arbol de trabajo limpio", git("status", "--porcelain") == "")
    check("origin/main al dia con HEAD", git("rev-list", "--left-right", "--count", "origin/main...HEAD").split() == ["0", "0"])
if MODE == "--release":
    tag = f"v{v}"
    tagged = subprocess.run(["git", "rev-list", "-n", "1", tag], cwd=ROOT, capture_output=True, text=True)
    check(f"etiqueta {tag} en HEAD", tagged.returncode == 0 and tagged.stdout.strip() == git("rev-parse", "HEAD").strip())
    # El gate no construye el paquete: un aviso de obsolescencia de la construccion solo se ve aqui.
    with tempfile.TemporaryDirectory() as tmp:
        archive = subprocess.run(["git", "archive", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=archive, check=True)
        build = subprocess.run(
            [sys.executable, "-m", "pip", "wheel", tmp, "--no-deps", "-w", str(Path(tmp) / "out"), "-v"],
            capture_output=True, text=True,
        )
    check(
        "el paquete se construye sin avisos de obsolescencia",
        build.returncode == 0 and "DeprecationWarning" not in build.stdout + build.stderr,
    )
    # El README promete el aviso privado de vulnerabilidades: un repositorio publico tiene que tenerlo activo.
    url = git("remote", "get-url", "origin").strip()
    repo = url.split("github.com", 1)[-1].lstrip(":/").removesuffix(".git")

    def gh(path: str) -> dict[str, object] | None:
        proc = subprocess.run(["gh", "api", f"repos/{repo}{path}"], capture_output=True, text=True)
        return json.loads(proc.stdout) if proc.returncode == 0 else None

    info = gh("")
    if info is None:
        check("seguridad del repositorio publico", False, f"gh api repos/{repo} no respondio")
    elif info.get("private") is True:
        check("seguridad del repositorio publico", True, "privado: se exige al hacerlo publico")
    else:
        pvr = gh("/private-vulnerability-reporting") or {}
        sa = info.get("security_and_analysis") or {}
        status = lambda key: (sa.get(key) or {}).get("status") if isinstance(sa, dict) else None  # noqa: E731
        missing = [name for name, ok in (
            ("aviso privado de vulnerabilidades", pvr.get("enabled") is True),
            ("deteccion de secretos", status("secret_scanning") == "enabled"),
            ("proteccion de push", status("secret_scanning_push_protection") == "enabled"),
        ) if not ok]
        check("seguridad del repositorio publico", not missing,
              "faltan: " + ", ".join(missing) if missing else "publico, con las tres opciones activas")

print(f"\ncomprobaciones fallidas: {len(failures)}")
sys.exit(1 if failures else 0)
