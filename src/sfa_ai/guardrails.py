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
    """Analizador AST basado en lista blanca estricta para ejecucion de Python."""

    ALLOWED_MODULES = frozenset(
        {"math", "datetime", "json", "re", "statistics", "decimal", "itertools"}
    )
    FORBIDDEN_CALLS = frozenset(
        {
            "eval",
            "exec",
            "__import__",
            "open",
            "compile",
            "getattr",
            "setattr",
            "delattr",
            "globals",
            "locals",
            "vars",
        }
    )

    def __init__(
        self,
        code_tool_name: str = "python_exec",
        allowed_modules: frozenset[str] | None = None,
    ) -> None:
        self._tool = code_tool_name
        self._allowed_modules = (
            allowed_modules if allowed_modules is not None else self.ALLOWED_MODULES
        )

    def check_plan(self, plan: AgentPlan) -> list[str]:
        errors: list[str] = []
        for idx, step in enumerate(plan.steps):
            if step.tool_name != self._tool:
                continue
            code = step.arguments.get("code", "")
            errors.extend(self._inspect_ast(code, idx))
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
                    if root_mod not in self._allowed_modules:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_IMPORT: '{root_mod}'"
                        )
            elif isinstance(node, ast.ImportFrom):
                if node.module is None:
                    violations.append(f"STEP[{step_idx}] FORBIDDEN_RELATIVE_IMPORT")
                else:
                    root_mod = node.module.split(".")[0]
                    if root_mod not in self._allowed_modules:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_IMPORT: '{root_mod}'"
                        )
            elif isinstance(node, ast.Attribute):
                if node.attr.startswith("__"):
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_DUNDER_ATTR: '{node.attr}'"
                    )
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id in self.FORBIDDEN_CALLS:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_CALL: '{node.func.id}'"
                    )
        return violations


class SqlReadOnlyGuard:
    """Exige consultas SQL de solo lectura (SELECT/WITH/EXPLAIN) sin encadenamiento."""

    ALLOWED_PREFIX = re.compile(r"^\s*(SELECT|WITH|EXPLAIN)\b", re.IGNORECASE)
    FORBIDDEN_KEYWORDS = re.compile(
        r"\b(DROP|DELETE|TRUNCATE|ALTER|UPDATE|INSERT|GRANT|REVOKE|MERGE|REPLACE|CREATE|EXEC|EXECUTE|ATTACH|DETACH|PRAGMA|COPY)\b",
        re.IGNORECASE,
    )
    COMMENT_PATTERN = re.compile(r"--.*?$|/\*.*?\*/", re.MULTILINE | re.DOTALL)

    def __init__(self, sql_tool_name: str = "sql_query") -> None:
        self._tool = sql_tool_name

    def check_plan(self, plan: AgentPlan) -> list[str]:
        errors: list[str] = []
        for idx, step in enumerate(plan.steps):
            if step.tool_name != self._tool:
                continue
            raw_query = step.arguments.get("query", "")
            cleaned = self.COMMENT_PATTERN.sub(" ", raw_query).strip()
            if not cleaned:
                errors.append(f"STEP[{idx}] EMPTY_SQL_QUERY")
                continue

            without_trailing = cleaned[:-1].strip() if cleaned.endswith(";") else cleaned
            if ";" in without_trailing:
                errors.append(f"STEP[{idx}] FORBIDDEN_MULTI_STATEMENT_SQL")
                continue

            keyword_match = self.FORBIDDEN_KEYWORDS.search(without_trailing)
            if keyword_match:
                errors.append(
                    f"STEP[{idx}] FORBIDDEN_SQL_OP: '{keyword_match.group(1).upper()}'"
                )
                continue

            if not self.ALLOWED_PREFIX.match(without_trailing):
                first_token = without_trailing.split(None, 1)[0].upper()
                errors.append(
                    f"STEP[{idx}] FORBIDDEN_SQL_OP: '{first_token}'"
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
