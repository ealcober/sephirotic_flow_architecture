from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from sfa_ai.guardrails import AstCodeSafetyGuard
from sfa_ai.models import AgentPlan, ToolCall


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
    ) -> None:
        # Un limite no positivo no acota nada (en 3.12 setrlimit acepta un CPU negativo sin error).
        if cpu_seconds < 1 or max_memory_mb < 1 or timeout_seconds <= 0:
            raise ValueError("cpu_seconds y max_memory_mb deben ser >= 1 y timeout_seconds > 0.")
        self._guard = guard if guard is not None else AstCodeSafetyGuard()
        self._timeout = timeout_seconds
        self._max_memory_mb = max_memory_mb
        self._cpu_seconds = cpu_seconds
        self._strict_rlimits = strict_rlimits

    def execute_code(self, code: str) -> SandboxExecutionResult:
        probe = AgentPlan(goal="sandbox", steps=(ToolCall("python_exec", {"code": code}),))
        violations = self._guard.check_plan(probe)
        if violations:
            return SandboxExecutionResult(False, "", "; ".join(violations), -1)
        mods = sorted(self._guard._module_attrs.keys())
        bnames = sorted(self._guard._allowed_builtins)
        runner = (
            "import builtins, resource, sys\n"
            f"mem = {self._max_memory_mb} * 1024 * 1024\n"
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
            "exec(compile(sys.stdin.read(), '<sfa>', 'exec'), {'__builtins__': sb}, {})\n"
        )
        try:
            proc = subprocess.run([sys.executable, "-I", "-S", "-c", runner], input=code, capture_output=True, text=True, timeout=self._timeout, env={})
        except subprocess.TimeoutExpired:
            return SandboxExecutionResult(False, "", "SANDBOX_TIMEOUT_EXPIRED", -2)
        return SandboxExecutionResult(proc.returncode == 0, proc.stdout.strip(), proc.stderr.strip(), proc.returncode)
