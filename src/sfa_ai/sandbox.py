from __future__ import annotations

import os
import selectors
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from typing import Final
from sfa_ai.guardrails import AstCodeSafetyGuard
from sfa_ai.models import AgentPlan, ToolCall


# Los limites del sandbox son RLIMIT, y el modulo `resource` solo existe en POSIX.
_POSIX: Final = os.name == "posix"


@dataclass(frozen=True, slots=True)
class SandboxExecutionResult:
    success: bool
    stdout: str
    stderr: str
    returncode: int


class SubprocessPythonSandbox:
    def __init__(
        self,
        guard: AstCodeSafetyGuard | None = None,
        timeout_seconds: float = 2.0,
        max_memory_mb: int = 128,
        cpu_seconds: int = 2,
        strict_rlimits: bool = True,
        max_output_bytes: int = 65_536,
        isolate_network: bool = False,
    ) -> None:
        if not _POSIX:
            # Falla en cerrado: sin RLIMIT no hay sandbox que ofrecer.
            raise NotImplementedError(
                "SubprocessPythonSandbox requiere POSIX: sus limites usan el modulo resource."
            )
        # Un limite no positivo no acota nada (en 3.12 setrlimit acepta un CPU negativo sin error).
        if cpu_seconds < 1 or max_memory_mb < 1 or timeout_seconds <= 0:
            raise ValueError("cpu_seconds y max_memory_mb deben ser >= 1 y timeout_seconds > 0.")
        self._guard = guard if guard is not None else AstCodeSafetyGuard()
        self._timeout = timeout_seconds
        self._max_memory_mb = max_memory_mb
        self._cpu_seconds = cpu_seconds
        self._strict_rlimits = strict_rlimits
        if max_output_bytes < 1:
            raise ValueError("max_output_bytes debe ser mayor que cero.")
        self._max_output_bytes = max_output_bytes
        self._isolate_network = isolate_network

    def execute_code(self, code: str) -> SandboxExecutionResult:
        probe = AgentPlan(goal="sandbox", steps=(ToolCall("python_exec", {"code": code}),))
        violations = self._guard.check_plan(probe)
        if violations:
            return SandboxExecutionResult(False, "", "; ".join(violations), -1)
        mods = sorted(self._guard._module_attrs.keys())
        bnames = sorted(self._guard._allowed_builtins)
        # Con isolate_network, el hijo entra en sus propios espacios de nombres de usuario y de
        # red antes de fijar los limites; si el host no lo permite, falla en cerrado (125).
        isolate = (
            "import os\n"
            "try: os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNET)\n"
            "except (AttributeError, OSError):\n"
            "    sys.stderr.write('SFA_NETWORK_NOT_ISOLATED\\n'); sys.exit(125)\n"
        ) if self._isolate_network else ""
        runner = (
            "import builtins, resource, sys\n"
            + isolate
            + f"mem = {self._max_memory_mb} * 1024 * 1024\n"
            f"strict = {self._strict_rlimits!r}\n"
            "errs = []\n"
            f"for k, v in (('RLIMIT_CPU', ({self._cpu_seconds}, {self._cpu_seconds})), ('RLIMIT_FSIZE', (0, 0))):\n"
            "    try: resource.setrlimit(getattr(resource, k), v)\n"
            "    except (ValueError, OSError) as e: errs.append(str(e))\n"
            "mem_ok = False\n"
            "for a in ('RLIMIT_AS', 'RLIMIT_DATA', 'RLIMIT_RSS'):\n"
            "    if hasattr(resource, a):\n"
            "        try: resource.setrlimit(getattr(resource, a), (mem, mem)); mem_ok = True; break\n"
            "        except (ValueError, OSError): pass\n"
            "if errs or not mem_ok:\n"
            "    if strict: sys.exit(125)\n"
            "    sys.stderr.write('SFA_RLIMIT_NOT_APPLIED: ' + '; '.join(errs or ['memory']) + '\\n')\n"
            f"am, an = frozenset({mods!r}), frozenset({bnames!r})\n"
            "ri = builtins.__import__\n"
            "def si(n, g=None, l=None, f=(), lv=0):\n"
            "    if lv != 0 or n.split('.')[0] not in am: raise ImportError(n)\n"
            "    return ri(n, g, l, f, lv)\n"
            "sb = {k: getattr(builtins, k) for k in an if hasattr(builtins, k)}\n"
            "sb['__import__'] = si\n"
            "exec(compile(sys.stdin.read(), '<sfa>', 'exec'), {'__builtins__': sb})\n"
        )
        # El codigo entra por un fichero temporal (leer no lo limita RLIMIT_FSIZE): nadie escribe
        # en un pipe y no puede haber bloqueo por un stdin lleno.
        with tempfile.TemporaryFile() as stdin_file:
            stdin_file.write(code.encode("utf-8"))
            stdin_file.seek(0)
            proc = subprocess.Popen(
                [sys.executable, "-I", "-S", "-c", runner],
                stdin=stdin_file, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={},
            )
        assert proc.stdout is not None and proc.stderr is not None
        # Pase lo que pase en el padre (tambien una excepcion a mitad de lectura), el hijo no
        # queda vivo ni los pipes abiertos.
        try:
            stdout_fd, stderr_fd = proc.stdout.fileno(), proc.stderr.fileno()
            out: dict[int, bytearray] = {stdout_fd: bytearray(), stderr_fd: bytearray()}
            deadline = time.monotonic() + self._timeout
            failure = ""
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout, selectors.EVENT_READ)
                sel.register(proc.stderr, selectors.EVENT_READ)
                while sel.get_map() and not failure:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        failure = "SANDBOX_TIMEOUT_EXPIRED"
                        break
                    for key, _ in sel.select(remaining):
                        data = os.read(key.fd, 65_536)
                        if not data:
                            sel.unregister(key.fileobj)
                            continue
                        out[key.fd] += data
                        # El padre no tiene RLIMIT: nunca retiene mas de la cota por flujo.
                        if len(out[key.fd]) > self._max_output_bytes:
                            del out[key.fd][self._max_output_bytes:]
                            failure = "SANDBOX_OUTPUT_LIMIT_EXCEEDED"
                            break
            if not failure:
                try:
                    proc.wait(timeout=max(0.0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    failure = "SANDBOX_TIMEOUT_EXPIRED"
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            proc.stdout.close()
            proc.stderr.close()
        stdout = out[stdout_fd].decode("utf-8", errors="replace").strip()
        stderr = out[stderr_fd].decode("utf-8", errors="replace").strip()
        if failure == "SANDBOX_TIMEOUT_EXPIRED":
            return SandboxExecutionResult(False, "", failure, -2)
        if failure:
            return SandboxExecutionResult(False, stdout, failure, -3)
        return SandboxExecutionResult(proc.returncode == 0, stdout, stderr, proc.returncode)
