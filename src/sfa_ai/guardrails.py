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
    """Analizador AST basado en lista blanca estricta de modulos, builtins y atributos."""

    ALLOWED_MODULES = frozenset(
        {"math", "datetime", "json", "statistics", "decimal", "itertools"}
    )
    ALLOWED_BUILTINS = frozenset(
        {
            "abs",
            "all",
            "any",
            "bool",
            "dict",
            "enumerate",
            "filter",
            "float",
            "int",
            "len",
            "list",
            "map",
            "max",
            "min",
            "print",
            "range",
            "round",
            "set",
            "sorted",
            "str",
            "sum",
            "tuple",
            "zip",
        }
    )
    FORBIDDEN_ATTRS = frozenset(
        {
            "gi_frame",
            "gi_code",
            "cr_frame",
            "cr_code",
            "ag_frame",
            "ag_code",
            "f_back",
            "f_globals",
            "f_locals",
            "f_builtins",
            "f_code",
            "func_globals",
            "func_code",
        }
    )

    def __init__(
        self,
        code_tool_name: str = "python_exec",
        allowed_modules: frozenset[str] | None = None,
        allowed_builtins: frozenset[str] | None = None,
    ) -> None:
        self._tool = code_tool_name
        self._allowed_modules = (
            allowed_modules if allowed_modules is not None else self.ALLOWED_MODULES
        )
        self._allowed_builtins = (
            allowed_builtins if allowed_builtins is not None else self.ALLOWED_BUILTINS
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

        defined_funcs: set[str] = {
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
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
                if node.attr.startswith("__") or node.attr in self.FORBIDDEN_ATTRS:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_DUNDER_ATTR: '{node.attr}'"
                    )
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                func_name = node.func.id
                if (
                    func_name not in self._allowed_builtins
                    and func_name not in defined_funcs
                ):
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_CALL: '{func_name}'"
                    )
        return violations


class SqlReadOnlyGuard:
    """Exige consultas SQL de solo lectura (SELECT/WITH/EXPLAIN) sin mutaciones ni funciones de disco."""

    ALLOWED_PREFIX = re.compile(r"^\s*(SELECT|WITH|EXPLAIN)\b", re.IGNORECASE)
    FORBIDDEN_KEYWORDS = re.compile(
        r"\b(DROP|DELETE|TRUNCATE|ALTER|UPDATE|INSERT|GRANT|REVOKE|MERGE|REPLACE|CREATE|EXEC|EXECUTE|ATTACH|DETACH|PRAGMA|COPY|INTO\s+OUTFILE|INTO\s+DUMPFILE|PG_READ_FILE|PG_READ_BINARY_FILE|PG_LS_DIR|PG_TERMINATE_BACKEND|PG_CANCEL_BACKEND|LOAD_EXTENSION|DBLINK|DBLINK_EXEC|LO_IMPORT|LO_EXPORT|LOAD_FILE)\b",
        re.IGNORECASE,
    )
    COMMENT_PATTERN = re.compile(r"--.*?$|/\*.*?\*/", re.MULTILINE | re.DOTALL)
    STRING_LITERAL_PATTERN = re.compile(r"'(?:''|[^'])*'")

    def __init__(self, sql_tool_name: str = "sql_query") -> None:
        self._tool = sql_tool_name

    def check_plan(self, plan: AgentPlan) -> list[str]:
        errors: list[str] = []
        for idx, step in enumerate(plan.steps):
            if step.tool_name != self._tool:
                continue
            raw_query = step.arguments.get("query", "")
            no_comments = self.COMMENT_PATTERN.sub(" ", raw_query).strip()
            if not no_comments:
                errors.append(f"STEP[{idx}] EMPTY_SQL_QUERY")
                continue

            scrubbed = self.STRING_LITERAL_PATTERN.sub("''", no_comments).strip()
            without_trailing = scrubbed[:-1].strip() if scrubbed.endswith(";") else scrubbed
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
