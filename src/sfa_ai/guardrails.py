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
    """Analizador AST basado en lista blanca estricta de modulos, atributos, llamadas y ciclos."""

    ALLOWED_MODULE_ATTRS: dict[str, frozenset[str]] = {
        "math": frozenset(
            {
                "ceil",
                "comb",
                "cos",
                "e",
                "exp",
                "fabs",
                "floor",
                "gcd",
                "isclose",
                "isfinite",
                "isnan",
                "log",
                "log10",
                "log2",
                "perm",
                "pi",
                "pow",
                "sin",
                "sqrt",
                "tan",
                "trunc",
            }
        ),
        "statistics": frozenset(
            {
                "fmean",
                "geometric_mean",
                "harmonic_mean",
                "mean",
                "median",
                "median_high",
                "median_low",
                "mode",
                "multimode",
                "pstdev",
                "pvariance",
                "quantiles",
                "stdev",
                "variance",
            }
        ),
        "decimal": frozenset(
            {
                "Decimal",
                "ROUND_DOWN",
                "ROUND_HALF_DOWN",
                "ROUND_HALF_EVEN",
                "ROUND_HALF_UP",
                "ROUND_UP",
            }
        ),
        "json": frozenset({"dumps", "loads"}),
        "datetime": frozenset({"date", "datetime", "time", "timedelta", "timezone"}),
        "itertools": frozenset({"accumulate", "chain", "islice", "zip_longest"}),
    }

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

    SAFE_VALUE_ATTRS_AND_METHODS = frozenset(
        {
            "add",
            "append",
            "capitalize",
            "clear",
            "combine",
            "copy",
            "count",
            "date",
            "day",
            "endswith",
            "extend",
            "find",
            "fromisoformat",
            "fromtimestamp",
            "get",
            "hour",
            "imag",
            "index",
            "insert",
            "isalnum",
            "isalpha",
            "isdigit",
            "islower",
            "isoformat",
            "isoweekday",
            "isspace",
            "isupper",
            "items",
            "join",
            "keys",
            "lower",
            "lstrip",
            "microsecond",
            "minute",
            "month",
            "now",
            "pop",
            "quantize",
            "real",
            "remove",
            "replace",
            "reverse",
            "rstrip",
            "second",
            "sort",
            "split",
            "splitlines",
            "startswith",
            "strftime",
            "strptime",
            "strip",
            "time",
            "timestamp",
            "title",
            "today",
            "update",
            "upper",
            "utcnow",
            "values",
            "weekday",
            "year",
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

    MAX_EXPONENT = 32
    MAX_SHIFT = 32
    MAX_INT_VALUE = 10_000
    MAX_STRING_LITERAL_LEN = 256
    MAX_NUMERIC_STR_LEN = 18
    MAX_DECIMAL_EXPONENT = 12
    MAX_COMBINATORIAL_N = 64
    MAX_SINGLE_LOOP_RANGE = 1_000
    MAX_NESTED_RANGE = 100
    MAX_REPEAT_FACTOR = 1_000
    MAX_IN_LOOP_REPEAT_FACTOR = 32
    MAX_LOOP_NESTING = 2

    def __init__(
        self,
        code_tool_name: str = "python_exec",
        allowed_module_attrs: dict[str, frozenset[str]] | None = None,
        allowed_builtins: frozenset[str] | None = None,
    ) -> None:
        self._tool = code_tool_name
        self._module_attrs = (
            allowed_module_attrs
            if allowed_module_attrs is not None
            else self.ALLOWED_MODULE_ATTRS
        )
        self._allowed_builtins = (
            allowed_builtins if allowed_builtins is not None else self.ALLOWED_BUILTINS
        )

    def check_plan(self, plan: AgentPlan) -> list[str]:
        errors: list[str] = []
        for idx, step in enumerate(plan.steps):
            if step.tool_name != self._tool:
                continue
            code = str(step.arguments.get("code", ""))
            errors.extend(self._inspect_ast(code, idx))
        return errors

    def _is_allowlisted_module_member(
        self,
        node: ast.AST,
        imported_modules: dict[str, str],
    ) -> bool:
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id in imported_modules
        ):
            mod_name = imported_modules[node.value.id]
            return node.attr in self._module_attrs[mod_name]
        return False

    @classmethod
    def _is_sequence_expr(cls, node: ast.AST, seq_vars: set[str]) -> bool:
        if isinstance(node, (ast.List, ast.Tuple, ast.ListComp)):
            return True
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            return True
        if isinstance(node, ast.Name) and node.id in seq_vars:
            return True
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"list", "tuple", "str", "range"}
        ):
            return True
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Add)):
            return cls._is_sequence_expr(node.left, seq_vars) or cls._is_sequence_expr(
                node.right, seq_vars
            )
        return False

    def _collect_sequence_vars(self, tree: ast.AST) -> set[str]:
        seq_vars: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                if self._is_sequence_expr(node.value, seq_vars):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            seq_vars.add(target.id)
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                if (
                    isinstance(node.target, ast.Name)
                    and self._is_sequence_expr(node.value, seq_vars)
                ):
                    seq_vars.add(node.target.id)
            elif isinstance(node, ast.NamedExpr):
                if self._is_sequence_expr(node.value, seq_vars):
                    seq_vars.add(node.target.id)
        return seq_vars

    def _check_loop_and_recursion(self, tree: ast.AST, step_idx: int) -> list[str]:
        violations: list[str] = []
        call_graph: dict[str, set[str]] = {}
        lambda_counter = 0

        def check_iter_bounds(iter_node: ast.AST, depth: int) -> None:
            if (
                isinstance(iter_node, ast.Call)
                and isinstance(iter_node.func, ast.Name)
                and iter_node.func.id == "range"
            ):
                limit = (
                    self.MAX_NESTED_RANGE
                    if depth >= 2
                    else self.MAX_SINGLE_LOOP_RANGE
                )
                for arg in iter_node.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, int):
                        if abs(arg.value) > limit:
                            violations.append(
                                f"STEP[{step_idx}] FORBIDDEN_NESTED_RANGE_LIMIT: {arg.value}"
                            )
                    else:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_DYNAMIC_NESTED_RANGE"
                        )
            elif depth >= 2:
                violations.append(
                    f"STEP[{step_idx}] FORBIDDEN_DYNAMIC_NESTED_ITERABLE"
                )

        def check_in_loop_self_growth(node: ast.AST, depth: int) -> None:
            if depth <= 0:
                return
            if isinstance(node, ast.NamedExpr):
                target_id = node.target.id
                if isinstance(node.value, ast.BinOp) and isinstance(
                    node.value.op, (ast.Mult, ast.Add, ast.Pow, ast.LShift)
                ):
                    if any(
                        isinstance(sub, ast.Name) and sub.id == target_id
                        for sub in ast.walk(node.value)
                    ):
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_IN_LOOP_EXPONENTIAL_GROWTH: '{target_id}'"
                        )
            elif isinstance(node, ast.Assign):
                target_ids = {t.id for t in node.targets if isinstance(t, ast.Name)}
                if isinstance(node.value, ast.BinOp) and isinstance(
                    node.value.op, (ast.Mult, ast.Add, ast.Pow, ast.LShift)
                ):
                    for tid in target_ids:
                        if any(
                            isinstance(sub, ast.Name) and sub.id == tid
                            for sub in ast.walk(node.value)
                        ):
                            violations.append(
                                f"STEP[{step_idx}] FORBIDDEN_IN_LOOP_EXPONENTIAL_GROWTH: '{tid}'"
                            )
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                if isinstance(node.op, (ast.Mult, ast.Add, ast.Pow, ast.LShift)):
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_IN_LOOP_EXPONENTIAL_GROWTH: '{node.target.id}'"
                    )

        def visit(node: ast.AST, loop_depth: int, current_fn: str | None) -> None:
            nonlocal lambda_counter

            check_in_loop_self_growth(node, loop_depth)

            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                call_graph.setdefault(node.name, set())
                for child in ast.iter_child_nodes(node):
                    visit(child, loop_depth, node.name)
                return

            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Lambda):
                bound_names = [t.id for t in node.targets if isinstance(t, ast.Name)]
                fn_label = bound_names[0] if bound_names else f"<lambda_{lambda_counter}>"
                lambda_counter += 1
                call_graph.setdefault(fn_label, set())
                visit(node.value.body, loop_depth, fn_label)
                return

            if isinstance(node, ast.Lambda):
                lambda_counter += 1
                fn_label = f"<lambda_{lambda_counter}>"
                call_graph.setdefault(fn_label, set())
                visit(node.body, loop_depth, fn_label)
                return

            if isinstance(node, ast.For):
                next_depth = loop_depth + 1
                if next_depth > self.MAX_LOOP_NESTING:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_LOOP_NESTING: depth={next_depth}"
                    )
                check_iter_bounds(node.iter, next_depth)
                for child in ast.iter_child_nodes(node):
                    visit(child, next_depth, current_fn)
                return

            if isinstance(
                node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
            ):
                next_depth = loop_depth + len(node.generators)
                if next_depth > self.MAX_LOOP_NESTING:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_LOOP_NESTING: depth={next_depth}"
                    )
                for idx_gen, gen in enumerate(node.generators, start=1):
                    check_iter_bounds(gen.iter, loop_depth + idx_gen)
                for child in ast.iter_child_nodes(node):
                    visit(child, next_depth, current_fn)
                return

            if (
                current_fn is not None
                and isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
            ):
                call_graph.setdefault(current_fn, set()).add(node.func.id)

            for child in ast.iter_child_nodes(node):
                visit(child, loop_depth, current_fn)

        visit(tree, 0, None)

        state_map: dict[str, int] = {}

        def dfs(fn_name: str) -> bool:
            state_map[fn_name] = 1
            for callee in call_graph.get(fn_name, ()):
                if callee not in call_graph:
                    continue
                callee_state = state_map.get(callee, 0)
                if callee_state == 1:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_RECURSION: '{fn_name} -> {callee}'"
                    )
                    return True
                if callee_state == 0 and dfs(callee):
                    return True
            state_map[fn_name] = 2
            return False

        for fn in call_graph:
            if state_map.get(fn, 0) == 0:
                dfs(fn)

        return violations

    def _validate_numeric_constructor(
        self,
        ctor_name: str,
        call_node: ast.Call,
        step_idx: int,
    ) -> list[str]:
        if not call_node.args:
            return []
        arg0 = call_node.args[0]
        if isinstance(arg0, ast.Constant):
            if isinstance(arg0.value, (int, float)):
                return []
            if isinstance(arg0.value, str):
                stripped = arg0.value.strip()
                if len(stripped) > self.MAX_NUMERIC_STR_LEN:
                    return [f"STEP[{step_idx}] FORBIDDEN_LARGE_NUMERIC_STRING: '{ctor_name}'"]
                exp_match = re.search(r"[eE]([+-]?\d+)", stripped)
                if exp_match and abs(int(exp_match.group(1))) > self.MAX_DECIMAL_EXPONENT:
                    return [f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_DECIMAL_EXPONENT"]
                return []
        if ctor_name in {"int", "float"} and not self._is_sequence_expr(arg0, set()):
            return []
        return [f"STEP[{step_idx}] FORBIDDEN_DYNAMIC_NUMERIC_CONVERSION: '{ctor_name}'"]

    def _inspect_ast(self, code: str, step_idx: int) -> list[str]:
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return [f"STEP[{step_idx}] AST_SYNTAX_ERROR: {exc.msg}"]

        imported_modules: dict[str, str] = {}
        imported_symbols: dict[str, str] = {}
        seq_vars = self._collect_sequence_vars(tree)
        defined_funcs: set[str] = {
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        loop_depths: dict[ast.AST, int] = {}

        def index_depths(cur: ast.AST, depth: int) -> None:
            loop_depths[cur] = depth
            next_d = depth
            if isinstance(cur, (ast.For, ast.While)):
                next_d = depth + 1
            elif isinstance(
                cur, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
            ):
                next_d = depth + len(cur.generators)
            for ch in ast.iter_child_nodes(cur):
                index_depths(ch, next_d)

        index_depths(tree, 0)
        violations: list[str] = self._check_loop_and_recursion(tree, step_idx)

        for fn_name in defined_funcs:
            if fn_name.startswith("_"):
                violations.append(
                    f"STEP[{step_idx}] FORBIDDEN_DUNDER_FUNC_DEF: '{fn_name}'"
                )

        for node in ast.walk(tree):
            if isinstance(node, ast.While):
                violations.append(f"STEP[{step_idx}] FORBIDDEN_UNBOUNDED_LOOP: 'while'")

            elif isinstance(node, ast.AugAssign):
                if isinstance(node.target, ast.Name) and node.target.id in seq_vars:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_SEQUENCE_AUGASSIGN: '{node.target.id}'"
                    )

            elif isinstance(node, ast.Constant):
                if isinstance(node.value, int) and abs(node.value) > self.MAX_INT_VALUE:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_CONSTANT: {node.value}"
                    )
                elif (
                    isinstance(node.value, (str, bytes))
                    and len(node.value) > self.MAX_STRING_LITERAL_LEN
                ):
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_STRING_LITERAL"
                    )

            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
                if isinstance(node.right, ast.Constant) and isinstance(
                    node.right.value, (int, float)
                ):
                    if abs(node.right.value) > self.MAX_EXPONENT:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_EXPONENT: {node.right.value}"
                        )
                    elif (
                        isinstance(node.left, ast.Constant)
                        and isinstance(node.left.value, (int, float))
                    ):
                        if abs(node.left.value) > 1 and node.right.value > 0:
                            try:
                                evaluated = abs(node.left.value) ** node.right.value
                            except OverflowError:
                                evaluated = self.MAX_INT_VALUE + 1
                            if evaluated > self.MAX_INT_VALUE:
                                violations.append(
                                    f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_EXPONENT_VALUE"
                                )
                    else:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_NON_LITERAL_POWER_BASE"
                        )
                else:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_DYNAMIC_EXPONENT"
                    )

            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.LShift):
                if isinstance(node.right, ast.Constant) and isinstance(
                    node.right.value, int
                ):
                    if abs(node.right.value) > self.MAX_SHIFT:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_SHIFT: {node.right.value}"
                        )
                else:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_DYNAMIC_SHIFT"
                    )

            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
                left_is_seq = self._is_sequence_expr(node.left, seq_vars)
                right_is_seq = self._is_sequence_expr(node.right, seq_vars)
                if left_is_seq or right_is_seq:
                    if isinstance(node.left, ast.Name) and node.left.id in seq_vars:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_CHAINED_SEQUENCE_MULTIPLICATION"
                        )
                        continue
                    if isinstance(node.right, ast.Name) and node.right.id in seq_vars:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_CHAINED_SEQUENCE_MULTIPLICATION"
                        )
                        continue
                    other = node.right if left_is_seq else node.left
                    repeat_cap = (
                        self.MAX_IN_LOOP_REPEAT_FACTOR
                        if loop_depths.get(node, 0) > 0
                        else self.MAX_REPEAT_FACTOR
                    )
                    if not (
                        isinstance(other, ast.Constant)
                        and isinstance(other.value, int)
                        and abs(other.value) <= repeat_cap
                    ):
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_ALLOCATION"
                        )
                else:
                    for operand in (node.left, node.right):
                        if (
                            isinstance(operand, ast.Constant)
                            and isinstance(operand.value, int)
                            and abs(operand.value) > self.MAX_REPEAT_FACTOR
                        ):
                            violations.append(
                                f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_ALLOCATION: {operand.value}"
                            )

            elif isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if root_mod not in self._module_attrs:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_IMPORT: '{root_mod}'"
                        )
                    else:
                        bound_name = alias.asname if alias.asname else root_mod
                        imported_modules[bound_name] = root_mod

            elif isinstance(node, ast.ImportFrom):
                if node.module is None:
                    violations.append(f"STEP[{step_idx}] FORBIDDEN_RELATIVE_IMPORT")
                    continue
                root_mod = node.module.split(".")[0]
                if root_mod not in self._module_attrs:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_IMPORT: '{root_mod}'"
                    )
                    continue
                allowed_members = self._module_attrs[root_mod]
                for alias in node.names:
                    if alias.name == "*" or alias.name not in allowed_members:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_MODULE_ATTR: '{root_mod}.{alias.name}'"
                        )
                    else:
                        bound_sym = alias.asname if alias.asname else alias.name
                        imported_symbols[bound_sym] = f"{root_mod}.{alias.name}"

            elif isinstance(node, ast.Attribute):
                if node.attr.startswith("_") or node.attr in self.FORBIDDEN_ATTRS:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_DUNDER_ATTR: '{node.attr}'"
                    )
                elif isinstance(node.value, ast.Name) and node.value.id in imported_modules:
                    mod_name = imported_modules[node.value.id]
                    if node.attr not in self._module_attrs[mod_name]:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_MODULE_ATTR: '{mod_name}.{node.attr}'"
                        )
                elif isinstance(node.value, ast.Attribute):
                    if not (
                        self._is_allowlisted_module_member(node.value, imported_modules)
                        and node.attr in self.SAFE_VALUE_ATTRS_AND_METHODS
                    ):
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_CHAINED_ATTRIBUTE: '{node.attr}'"
                        )
                elif node.attr not in self.SAFE_VALUE_ATTRS_AND_METHODS:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_ATTRIBUTE_ACCESS: '{node.attr}'"
                    )

            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    func_name = node.func.id
                    if func_name in {"int", "float"}:
                        violations.extend(
                            self._validate_numeric_constructor(func_name, node, step_idx)
                        )
                    elif imported_symbols.get(func_name) == "decimal.Decimal":
                        violations.extend(
                            self._validate_numeric_constructor("Decimal", node, step_idx)
                        )
                    elif imported_symbols.get(func_name) in {"math.comb", "math.perm"}:
                        for arg in node.args:
                            if not (
                                isinstance(arg, ast.Constant)
                                and isinstance(arg.value, int)
                                and 0 <= arg.value <= self.MAX_COMBINATORIAL_N
                            ):
                                violations.append(
                                    f"STEP[{step_idx}] FORBIDDEN_COMBINATORIAL_BOUND"
                                )
                    elif (
                        func_name not in self._allowed_builtins
                        and func_name not in imported_symbols
                        and func_name not in defined_funcs
                    ):
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_CALL: '{func_name}'"
                        )
                elif isinstance(node.func, ast.Attribute):
                    receiver = node.func.value
                    method_name = node.func.attr
                    if isinstance(receiver, ast.Name) and receiver.id in imported_modules:
                        mod_name = imported_modules[receiver.id]
                        if mod_name == "decimal" and method_name == "Decimal":
                            violations.extend(
                                self._validate_numeric_constructor("Decimal", node, step_idx)
                            )
                        elif mod_name == "math" and method_name in {"comb", "perm"}:
                            for arg in node.args:
                                if not (
                                    isinstance(arg, ast.Constant)
                                    and isinstance(arg.value, int)
                                    and 0 <= arg.value <= self.MAX_COMBINATORIAL_N
                                ):
                                    violations.append(
                                        f"STEP[{step_idx}] FORBIDDEN_COMBINATORIAL_BOUND"
                                    )
                    elif method_name not in self.SAFE_VALUE_ATTRS_AND_METHODS:
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_METHOD_CALL: '{method_name}'"
                        )
                    elif (
                        method_name in {"extend", "append", "insert", "update"}
                        and isinstance(receiver, ast.Name)
                    ):
                        for arg in node.args:
                            if any(
                                isinstance(sub, ast.Name) and sub.id == receiver.id
                                for sub in ast.walk(arg)
                            ):
                                violations.append(
                                    f"STEP[{step_idx}] FORBIDDEN_SELF_REFERENTIAL_MUTATION: '{receiver.id}.{method_name}'"
                                )
                else:
                    violations.append(f"STEP[{step_idx}] FORBIDDEN_DYNAMIC_CALL")

        return violations


class SqlReadOnlyGuard:
    """Exige consultas SQL SELECT/WITH no recursivas con extraccion completa de tablas (FROM/JOIN/comas/comillas)."""

    ALLOWED_PREFIX = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)
    DOLLAR_QUOTE_PATTERN = re.compile(r"\$\$|\$[A-Za-z_][A-Za-z0-9_]*\$")
    FORBIDDEN_KEYWORDS = re.compile(
        r"\b(DROP|DELETE|TRUNCATE|ALTER|UPDATE|INSERT|GRANT|REVOKE|MERGE|REPLACE|CREATE|EXEC|EXECUTE|CALL|DO|SET|SET_CONFIG|LOAD|HANDLER|LOCK|UNLOCK|VACUUM|REINDEX|CLUSTER|REFRESH|ATTACH|DETACH|PRAGMA|COPY|INTO|EXPLAIN|ANALYZE|RECURSIVE|UNION|INTERSECT|EXCEPT|PG_SHADOW|PG_AUTHID|PG_ROLES|PG_USER|PG_HBA_FILE_RULES|PG_FILE_SETTINGS|PG_SETTINGS|SQLITE_MASTER|SQLITE_SCHEMA|SQLITE_TEMP_MASTER|PG_READ_FILE|PG_READ_BINARY_FILE|PG_LS_\w+|PG_STAT_\w+|PG_ADVISORY_\w+|PG_TRY_ADVISORY_\w+|PG_TERMINATE_BACKEND|PG_CANCEL_BACKEND|PG_RELOAD_CONF|PG_ROTATE_LOGFILE|PG_CREATE_RESTORE_POINT|PG_SWITCH_WAL|PG_START_BACKUP|PG_STOP_BACKUP|PG_SLEEP|SLEEP|BENCHMARK|RANDOMBLOB|ZEROBLOB|GENERATE_SERIES|REPEAT|LPAD|RPAD|DBMS_LOCK|LOAD_EXTENSION|DBLINK|DBLINK_\w+|LO_IMPORT|LO_EXPORT|LO_UNLINK|LO_GET|LO_PUT|LO_FROM_BYTEA|LOAD_FILE|QUERY_TO_XML|XMLTABLE|FOR\s+UPDATE|FOR\s+SHARE)\b",
        re.IGNORECASE,
    )
    FROM_CLAUSE_PATTERN = re.compile(
        r"\bFROM\s+(.*?)(?=\b(?:WHERE|GROUP\s+BY|HAVING|ORDER\s+BY|LIMIT|OFFSET|FETCH|WINDOW|JOIN|LEFT|RIGHT|INNER|OUTER|CROSS|FULL)\b|$)",
        re.IGNORECASE | re.DOTALL,
    )
    JOIN_TABLE_PATTERN = re.compile(
        r"\bJOIN\s+([A-Za-z_][A-Za-z0-9_.]*)",
        re.IGNORECASE,
    )
    CTE_NAME_PATTERN = re.compile(
        r"(?:\bWITH|,)\s*([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(",
        re.IGNORECASE,
    )

    def __init__(
        self,
        sql_tool_name: str = "sql_query",
        allowed_tables: frozenset[str] | None = None,
    ) -> None:
        self._tool = sql_tool_name
        self._allowed_tables = (
            frozenset(t.lower() for t in allowed_tables)
            if allowed_tables is not None
            else None
        )

    @classmethod
    def _scrub_sql(cls, raw_query: str) -> tuple[str | None, str | None, str | None]:
        """Devuelve (sql_sin_literales_ni_quoted_ids, sql_con_quoted_ids_desentrecomillados, error)."""
        if "/*!" in raw_query:
            return None, None, "FORBIDDEN_EXECUTABLE_SQL_COMMENT"
        if cls.DOLLAR_QUOTE_PATTERN.search(raw_query):
            return None, None, "FORBIDDEN_DOLLAR_QUOTING"

        keyword_scan_out: list[str] = []
        table_scan_out: list[str] = []
        i = 0
        n = len(raw_query)
        while i < n:
            ch = raw_query[i]
            nxt = raw_query[i + 1] if i + 1 < n else ""

            if ch == "'":
                keyword_scan_out.append("''")
                table_scan_out.append("''")
                i += 1
                closed = False
                while i < n:
                    if raw_query[i] == "\\":
                        return None, None, "FORBIDDEN_BACKSLASH_ESCAPE"
                    if raw_query[i] == "'":
                        if i + 1 < n and raw_query[i + 1] == "'":
                            i += 2
                            continue
                        i += 1
                        closed = True
                        break
                    i += 1
                if not closed:
                    return None, None, "UNCLOSED_SQL_STRING_LITERAL"
                continue

            if ch == '"':
                keyword_scan_out.append('""')
                i += 1
                ident_chars: list[str] = []
                closed = False
                while i < n:
                    if raw_query[i] == '"':
                        if i + 1 < n and raw_query[i + 1] == '"':
                            ident_chars.append('"')
                            i += 2
                            continue
                        i += 1
                        closed = True
                        break
                    ident_chars.append(raw_query[i])
                    i += 1
                if not closed:
                    return None, None, "UNCLOSED_SQL_QUOTED_IDENTIFIER"
                unquoted = "".join(ident_chars).strip()
                if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", unquoted):
                    return None, None, "FORBIDDEN_COMPLEX_QUOTED_IDENTIFIER"
                table_scan_out.append(unquoted)
                continue

            if ch == "-" and nxt == "-":
                keyword_scan_out.append(" ")
                table_scan_out.append(" ")
                i += 2
                while i < n and raw_query[i] != "\n":
                    i += 1
                continue

            if ch == "/" and nxt == "*":
                keyword_scan_out.append(" ")
                table_scan_out.append(" ")
                i += 2
                closed = False
                while i < n:
                    if raw_query[i] == "/" and i + 1 < n and raw_query[i + 1] == "*":
                        return None, None, "FORBIDDEN_NESTED_SQL_COMMENT"
                    if raw_query[i] == "*" and i + 1 < n and raw_query[i + 1] == "/":
                        i += 2
                        closed = True
                        break
                    i += 1
                if not closed:
                    return None, None, "UNCLOSED_SQL_BLOCK_COMMENT"
                continue

            keyword_scan_out.append(ch)
            table_scan_out.append(ch)
            i += 1

        return "".join(keyword_scan_out).strip(), "".join(table_scan_out).strip(), None

    @classmethod
    def _extract_referenced_tables(cls, unquoted_sql: str) -> set[str]:
        cte_names = {m.lower() for m in cls.CTE_NAME_PATTERN.findall(unquoted_sql)}
        tables: set[str] = set()

        for from_segment in cls.FROM_CLAUSE_PATTERN.findall(unquoted_sql):
            for item in from_segment.split(","):
                cleaned = item.strip()
                if not cleaned or cleaned.startswith("("):
                    continue
                first_tok = cleaned.split()[0]
                base_name = first_tok.split(".")[-1].lower()
                if base_name not in cte_names:
                    tables.add(first_tok)

        for join_tok in cls.JOIN_TABLE_PATTERN.findall(unquoted_sql):
            base_name = join_tok.split(".")[-1].lower()
            if base_name not in cte_names:
                tables.add(join_tok)

        return tables

    def check_plan(self, plan: AgentPlan) -> list[str]:
        errors: list[str] = []
        for idx, step in enumerate(plan.steps):
            if step.tool_name != self._tool:
                continue
            raw_query = str(step.arguments.get("query", ""))
            scrubbed, unquoted_sql, lex_err = self._scrub_sql(raw_query)
            if lex_err is not None:
                errors.append(f"STEP[{idx}] {lex_err}")
                continue
            if not scrubbed or not unquoted_sql:
                errors.append(f"STEP[{idx}] EMPTY_SQL_QUERY")
                continue

            without_trailing = scrubbed[:-1].strip() if scrubbed.endswith(";") else scrubbed
            unquoted_clean = (
                unquoted_sql[:-1].strip() if unquoted_sql.endswith(";") else unquoted_sql
            )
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
                continue

            if self._allowed_tables is not None:
                for tbl in self._extract_referenced_tables(unquoted_clean):
                    base_tbl = tbl.split(".")[-1].lower()
                    if base_tbl not in self._allowed_tables:
                        errors.append(
                            f"STEP[{idx}] FORBIDDEN_SQL_TABLE: '{tbl}'"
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
'''
pathlib.Path(repo, 'src/sfa_ai/guardrails.py').write_text(guardrails_py, encoding='utf-8')

# 4. Native Responses API json_schema Structured Outputs in adapters.py
.venv/bin/python - << 'EOF'
from pathlib import Path

adapters_p = Path("src/sfa_ai/adapters.py")
adapters_txt = adapters_p.read_text(encoding="utf-8")
if "use_structured_outputs" not in adapters_txt:
    adapters_txt = adapters_txt.replace(
        "    timeout_seconds: float = 30.0\n    system_prompt: str = (",
        "    timeout_seconds: float = 30.0\n    use_structured_outputs: bool = True\n    system_prompt: str = (",
    ).replace(
        '''        if self._config.api_mode == "responses":
            url = f"{base}/responses"
            payload: dict[str, object] = {
                "model": self._config.model,
                "reasoning": {"effort": self._config.reasoning_effort},
                "instructions": self._config.system_prompt,
                "input": user_prompt,
            }
            return url, payload''',
        '''        if self._config.api_mode == "responses":
            url = f"{base}/responses"
            payload: dict[str, object] = {
                "model": self._config.model,
                "reasoning": {"effort": self._config.reasoning_effort},
                "instructions": self._config.system_prompt,
                "input": user_prompt,
            }
            if self._config.use_structured_outputs:
                payload["text"] = {
                    "format": {
                        "type": "json_schema",
                        "name": "sfa_agent_plan",
                        "strict": True,
                        "schema": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["steps"],
                            "properties": {
                                "steps": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "additionalProperties": False,
                                        "required": ["tool_name", "arguments", "reasoning"],
                                        "properties": {
                                            "tool_name": {"type": "string"},
                                            "arguments": {
                                                "type": "object",
                                                "additionalProperties": True,
                                            },
                                            "reasoning": {"type": "string"},
                                        },
                                    },
                                }
                            },
                        },
                    }
                }
            return url, payload''',
    )
    adapters_p.write_text(adapters_txt, encoding="utf-8")
