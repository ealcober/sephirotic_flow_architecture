from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from sfa_ai.guardrails import AstCodeSafetyGuard
from sfa_ai.models import AgentPlan, ToolCall


@dataclass(frozen=True, slots=True)
class SandboxExecutionResult:
    """Resultado de ejecucion aislada en subproceso con limites de recursos del SO."""
    success: bool
    stdout: str
    stderr: str
    returncode: int


class SubprocessPythonSandbox:
    """Ejecutor aislado de Python en subproceso sin red ni acceso a disco y con limites RLIMIT."""

    def __init__(
        self,
        guard: AstCodeSafetyGuard | None = None,
        timeout_seconds: float = 2.0,
        max_memory_mb: int = 128,
        cpu_seconds: int = 2,
    ) -> None:
        self._guard = guard if guard is not None else AstCodeSafetyGuard()
        self._timeout = timeout_seconds
        self._max_memory_mb = max_memory_mb
        self._cpu_seconds = cpu_seconds

    def execute_code(self, code: str) -> SandboxExecutionResult:
        """Valida mediante AST y ejecuta en un subproceso aislado (-I -S) con RLIMIT."""
        probe_plan = AgentPlan(
            goal="sandbox_exec",
            steps=(ToolCall(tool_name="python_exec", arguments={"code": code}),),
        )
        violations = self._guard.check_plan(probe_plan)
        if violations:
            return SandboxExecutionResult(
                success=False,
                stdout="",
                stderr="; ".join(violations),
                returncode=-1,
            )

        allowed_mods = sorted(self._guard._module_attrs.keys())
        allowed_builtins = sorted(self._guard._allowed_builtins)
        runner = (
            "import builtins, resource, sys\n"
            f"mem_bytes = {self._max_memory_mb} * 1024 * 1024\n"
            "try:\n"
            f"    resource.setrlimit(resource.RLIMIT_CPU, ({self._cpu_seconds}, {self._cpu_seconds}))\n"
            "    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))\n"
            "    resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))\n"
            "except Exception:\n"
            "    pass\n"
            f"allowed_mods = frozenset({allowed_mods!r})\n"
            f"allowed_names = frozenset({allowed_builtins!r})\n"
            "real_import = builtins.__import__\n"
            "def safe_import(name, globals=None, locals=None, fromlist=(), level=0):\n"
            "    root = name.split('.')[0]\n"
            "    if level != 0 or root not in allowed_mods:\n"
            "        raise ImportError(f'Module {name!r} is not allowed in SFA sandbox')\n"
            "    return real_import(name, globals, locals, fromlist, level)\n"
            "safe_builtins = {k: getattr(builtins, k) for k in allowed_names if hasattr(builtins, k)}\n"
            "safe_builtins['__import__'] = safe_import\n"
            "src = sys.stdin.read()\n"
            "exec(compile(src, '<sfa_sandbox>', 'exec'), {'__builtins__': safe_builtins}, {})\n"
        )
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-c", runner],
                input=code,
                capture_output=True,
                text=True,
                timeout=self._timeout,
                env={},
            )
        except subprocess.TimeoutExpired:
            return SandboxExecutionResult(
                success=False,
                stdout="",
                stderr="SANDBOX_TIMEOUT_EXPIRED",
                returncode=-2,
            )
        return SandboxExecutionResult(
            success=(proc.returncode == 0),
            stdout=proc.stdout.strip(),
            stderr=proc.stderr.strip(),
            returncode=proc.returncode,
        )
