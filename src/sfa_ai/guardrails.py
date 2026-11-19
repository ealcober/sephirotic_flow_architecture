from __future__ import annotations
import ast
import re
from typing import Protocol
from sfa.briah.contracts import ValidationResult
from sfa_ai.models import AgentPlan, AgentState


class PlanRule(Protocol):
    """Regla simbolica determinista evaluada en Guevura."""
    def check_plan(self, plan: AgentPlan) -> list[str]: ...


class ToolAllowlistGuard:
    """Bloquea invocaciones a herramientas fuera del perimetro autorizado."""
    def __init__(self, allowed_tools: frozenset[str]) -> None:
        self._allowed = allowed_tools

    def check_plan(self, plan: AgentPlan) -> list[str]:
        errors: list[str] = []
        for idx, step in enumerate(plan.steps):
            if step.tool_name not in self._allowed:
                errors.append(
                    f"STEP[{idx}] FORBIDDEN_TOOL: '{step.tool_name}' no esta autorizada."
                )
        return errors


    class AstCodeSafetyGuard:
        # Cambio a allowlist: solo paquetes puros
        ALLOWED_MODULES = frozenset({"math", "datetime", "json", "re", "statistics", "decimal", "itertools"})
        
        def __init__(self, code_tool_name: str = "python_exec") -> None:
            self._tool = code_tool_name

        def check_plan(self, plan: AgentPlan) -> list[str]:
            errors: list[str] = []
            for idx, step in enumerate(plan.steps):
                if step.tool_name != self._tool:
                    continue
                try:
                    tree = ast.parse(step.arguments.get("code", ""))
                except SyntaxError as exc:
                    errors.append(f"STEP[{idx}] AST_SYNTAX_ERROR: {exc.msg}")
                    continue
                for node in ast.walk(tree):
                    # 1. Bloquear importaciones fuera de allowlist
                    if isinstance(node, (ast.Import, ast.ImportFrom)):
                        for alias in node.names:
                            base = alias.name.split(".")[0]
                            if base not in self.ALLOWED_MODULES:
                                errors.append(f"STEP[{idx}] FORBIDDEN_IMPORT: '{base}'")
                    # 2. Bloquear atributos dunder (__class__, __subclasses__)
                    elif isinstance(node, ast.Attribute):
                        if node.attr.startswith("__"):
                            errors.append(f"STEP[{idx}] FORBIDDEN_DUNDER_ATTR: '{node.attr}'")
            return errors

    class SqlReadOnlyGuard:
        # Cambio a allowlist (inicio estricto de sentencia)
        ALLOWED_PREFIX = re.compile(r"^\s*(SELECT|WITH|EXPLAIN)\b", re.IGNORECASE)
        
        def __init__(self, sql_tool_name: str = "sql_query") -> None:
            self._tool = sql_tool_name

        def check_plan(self, plan: AgentPlan) -> list[str]:
            errors: list[str] = []
            for idx, step in enumerate(plan.steps):
                if step.tool_name != self._tool:
                    continue
                query = step.arguments.get("query", "").strip()
                # 1. Prohibir encadenamiento (;)
                if ";" in query and not query.endswith(";"):
                    errors.append(f"STEP[{idx}] MULTIPLE_STATEMENTS_DETECTED")
                # 2. Exigir SELECT/WITH
                elif not self.ALLOWED_PREFIX.match(query):
                    errors.append(f"STEP[{idx}] MUTATING_SQL_OP_DETECTED")
            return errors

    def _inspect_ast(self, code: str, step_idx: int) -> list[str]:
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return [f"STEP[{step_idx}] AST_SYNTAX_ERROR: {exc.msg}"]

        violations: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if root_mod in self.FORBIDDEN_MODULES:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_IMPORT: '{root_mod}'"
                        )
            elif isinstance(node, ast.ImportFrom) and node.module:
                root_mod = node.module.split(".")[0]
                if root_mod in self.FORBIDDEN_MODULES:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_IMPORT: '{root_mod}'"
                    )
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id in self.FORBIDDEN_CALLS:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_CALL: '{node.func.id}'"
                    )
        return violations


class SqlReadOnlyGuard:
    """Impide sentencias SQL destructivas o de escritura (DDL/DML)."""
    FORBIDDEN_PATTERN = re.compile(
        r"\b(DROP|DELETE|TRUNCATE|ALTER|UPDATE|INSERT|GRANT|REVOKE)\b",
        re.IGNORECASE,
    )

    def __init__(self, sql_tool_name: str = "sql_query") -> None:
        self._tool = sql_tool_name

    def check_plan(self, plan: AgentPlan) -> list[str]:
        errors: list[str] = []
        for idx, step in enumerate(plan.steps):
            if step.tool_name != self._tool:
                continue
            query = step.arguments.get("query", "")
            match = self.FORBIDDEN_PATTERN.search(query)
            if match:
                errors.append(
                    f"STEP[{idx}] FORBIDDEN_SQL_OP: '{match.group(1).upper()}'"
                )
        return errors


class CompositeGuevuraGuard:
    """Evaluador compuesto de invariantes para el nodo Guevura (4)."""
    def __init__(self, rules: tuple[PlanRule, ...]) -> None:
        self._rules = rules

    def validate(self, candidate: AgentState, current: AgentState) -> ValidationResult:
        plan = candidate.pending_plan
        if plan is None:
            return ValidationResult(valid=False, errors=("EMPTY_PENDING_PLAN",))
        if not plan.steps:
            return ValidationResult(valid=False, errors=("PLAN_WITHOUT_STEPS",))

        all_errors: list[str] = []
        for rule in self._rules:
            all_errors.extend(rule.check_plan(plan))

        if all_errors:
            return ValidationResult(valid=False, errors=tuple(all_errors))
        return ValidationResult(valid=True)
