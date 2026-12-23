from __future__ import annotations

import ast
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol
from sfa.briah.contracts import RunContract, ValidationResult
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
    # Especificador printf: %[(clave)][flags][ancho][.precision]; ancho o precision acotan memoria.
    PERCENT_SPEC_PATTERN = re.compile(r"%(?:\([^)]*\))?[-+ #0]*(\*|\d+)?(?:\.(\*|\d+))?")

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
            code = step.arguments.get("code")
            if not isinstance(code, str):
                errors.append(f"STEP[{idx}] MISSING_OR_NON_STRING_CODE")
                continue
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
    def _is_sequence_expr(cls, node: ast.AST, seq_vars: set[str], seq_funcs: set[str] | None = None) -> bool:
        sf = seq_funcs or set()
        if isinstance(node, (ast.List, ast.Tuple, ast.ListComp)):
            return True
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            return True
        if isinstance(node, ast.Name) and node.id in seq_vars:
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in {"list", "tuple", "str", "range"} or node.func.id in sf:
                return True
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Add)):
            return cls._is_sequence_expr(node.left, seq_vars, sf) or cls._is_sequence_expr(node.right, seq_vars, sf)
        return False

    def _collect_sequence_vars(self, tree: ast.AST) -> set[str]:
        seq_funcs: set[str] = set()
        seq_vars: set[str] = set()
        fns = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        changed = True
        while changed:
            changed = False
            for fn in fns:
                if fn.name not in seq_funcs:
                    for sub in ast.walk(fn):
                        if isinstance(sub, ast.Return) and sub.value is not None and self._is_sequence_expr(sub.value, seq_vars, seq_funcs):
                            seq_funcs.add(fn.name)
                            changed = True
                            break
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and self._is_sequence_expr(node.value, seq_vars, seq_funcs):
                    for t in node.targets:
                        if isinstance(t, ast.Name) and t.id not in seq_vars:
                            seq_vars.add(t.id)
                            changed = True
                elif isinstance(node, ast.AnnAssign) and node.value is not None and isinstance(node.target, ast.Name) and self._is_sequence_expr(node.value, seq_vars, seq_funcs) and node.target.id not in seq_vars:
                    seq_vars.add(node.target.id)
                    changed = True
                elif isinstance(node, ast.NamedExpr) and self._is_sequence_expr(node.value, seq_vars, seq_funcs) and node.target.id not in seq_vars:
                    seq_vars.add(node.target.id)
                    changed = True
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

        def check_in_loop_growth(node: ast.AST, depth: int, loop_targets: frozenset[str]) -> None:
            if depth <= 0:
                return
            # 1. Bloquea cualquier asignacion dentro de un bucle donde el RHS lea la variable asignada
            #    (cubre z = z + z, x := x * 1000, y s = ''.join([s, s]))
            if isinstance(node, ast.NamedExpr):
                tid = node.target.id
                if any(isinstance(s, ast.Name) and s.id == tid for s in ast.walk(node.value)):
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_IN_LOOP_EXPONENTIAL_GROWTH: '{tid}'"
                    )
            elif isinstance(node, ast.Assign):
                tids = {x.id for x in node.targets if isinstance(x, ast.Name)}
                for tid in tids:
                    if any(isinstance(s, ast.Name) and s.id == tid for s in ast.walk(node.value)):
                        violations.append(
                            f"STEP[{step_idx}] FORBIDDEN_IN_LOOP_EXPONENTIAL_GROWTH: '{tid}'"
                        )
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                if isinstance(node.op, (ast.Mult, ast.Add, ast.Pow, ast.LShift)):
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_IN_LOOP_EXPONENTIAL_GROWTH: '{node.target.id}'"
                    )
            # 2. Bloquea crecimiento cruzado/por metodos en bucles (a.extend(b); b.extend(a))
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
            ):
                recv_id = node.func.value.id
                mname = node.func.attr
                if mname in {"extend", "update"} and recv_id not in loop_targets:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_IN_LOOP_COLLECTION_GROWTH: '{recv_id}.{mname}'"
                    )

        def check_loop_dataflow_cycles(body_nodes: Sequence[ast.AST], loop_targets: frozenset[str]) -> None:
            deps: dict[str, set[str]] = {}
            for stmt in body_nodes:
                for node in ast.walk(stmt):
                    if isinstance(node, ast.NamedExpr):
                        deps.setdefault(node.target.id, set()).update(s.id for s in ast.walk(node.value) if isinstance(s, ast.Name))
                    elif isinstance(node, ast.Assign):
                        rhs = {s.id for s in ast.walk(node.value) if isinstance(s, ast.Name)}
                        for t in node.targets:
                            if isinstance(t, ast.Name):
                                deps.setdefault(t.id, set()).update(rhs)
                    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.attr in {"append", "insert", "extend", "update"}:
                        for arg in node.args:
                            deps.setdefault(node.func.value.id, set()).update(s.id for s in ast.walk(arg) if isinstance(s, ast.Name))
            color: dict[str, int] = {}
            def dfs_var(v: str, path: list[str]) -> None:
                color[v] = 1
                for nxt in deps.get(v, ()):
                    if nxt in loop_targets:
                        continue
                    if color.get(nxt, 0) == 1:
                        cyc = path[(path.index(nxt) if nxt in path else 0):] + [nxt]
                        if len(cyc) >= 3:
                            violations.append(f"STEP[{step_idx}] FORBIDDEN_IN_LOOP_DATAFLOW_CYCLE: '{' -> '.join(cyc)}'")
                    elif color.get(nxt, 0) == 0:
                        dfs_var(nxt, path + [nxt])
                color[v] = 2
            for var in list(deps.keys()):
                if color.get(var, 0) == 0:
                    dfs_var(var, [var])

        def _extract_target_names(target: ast.AST) -> frozenset[str]:
            return frozenset(
                n.id for n in ast.walk(target) if isinstance(n, ast.Name)
            )

        def visit(
            node: ast.AST,
            loop_depth: int,
            current_fn: str | None,
            loop_targets: frozenset[str],
        ) -> None:
            nonlocal lambda_counter

            check_in_loop_growth(node, loop_depth, loop_targets)

            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                call_graph.setdefault(node.name, set())
                for child in ast.iter_child_nodes(node):
                    visit(child, loop_depth, node.name, loop_targets)
                return

            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Lambda):
                bound_names = [t.id for t in node.targets if isinstance(t, ast.Name)]
                fn_label = bound_names[0] if bound_names else f"<lambda_{lambda_counter}>"
                lambda_counter += 1
                call_graph.setdefault(fn_label, set())
                visit(node.value.body, loop_depth, fn_label, loop_targets)
                return

            if isinstance(node, ast.Lambda):
                lambda_counter += 1
                fn_label = f"<lambda_{lambda_counter}>"
                call_graph.setdefault(fn_label, set())
                visit(node.body, loop_depth, fn_label, loop_targets)
                return

            if isinstance(node, ast.For):
                next_depth = loop_depth + 1
                if next_depth > self.MAX_LOOP_NESTING:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_LOOP_NESTING: depth={next_depth}"
                    )
                check_iter_bounds(node.iter, next_depth)
                next_targets = loop_targets | _extract_target_names(node.target)
                check_loop_dataflow_cycles(node.body, next_targets)
                for child in ast.iter_child_nodes(node):
                    visit(child, next_depth, current_fn, next_targets)
                return

            if isinstance(
                node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
            ):
                next_depth = loop_depth + len(node.generators)
                if next_depth > self.MAX_LOOP_NESTING:
                    violations.append(
                        f"STEP[{step_idx}] FORBIDDEN_EXCESSIVE_LOOP_NESTING: depth={next_depth}"
                    )
                next_targets = loop_targets
                for idx_gen, gen in enumerate(node.generators, start=1):
                    check_iter_bounds(gen.iter, loop_depth + idx_gen)
                    next_targets = next_targets | _extract_target_names(gen.target)
                for child in ast.iter_child_nodes(node):
                    visit(child, next_depth, current_fn, next_targets)
                return

            if current_fn is not None and isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    call_graph.setdefault(current_fn, set()).add(node.func.id)
                for arg in node.args:
                    if isinstance(arg, ast.Name):
                        call_graph.setdefault(current_fn, set()).add(arg.id)
                for kw in node.keywords:
                    if isinstance(kw.value, ast.Name):
                        call_graph.setdefault(current_fn, set()).add(kw.value.id)

            for child in ast.iter_child_nodes(node):
                visit(child, loop_depth, current_fn, loop_targets)

        visit(tree, 0, None, frozenset())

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

            elif (
                isinstance(node, ast.BinOp)
                and isinstance(node.op, ast.Mod)
                and self._is_sequence_expr(node.left, seq_vars)
            ):
                if isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
                    for spec in self.PERCENT_SPEC_PATTERN.finditer(node.left.value):
                        if any(
                            g == "*" or (g is not None and int(g) > self.MAX_STRING_LITERAL_LEN)
                            for g in spec.groups()
                        ):
                            violations.append(f"STEP[{step_idx}] FORBIDDEN_FORMAT_WIDTH")
                else:
                    violations.append(f"STEP[{step_idx}] FORBIDDEN_DYNAMIC_FORMAT_STRING")

            elif isinstance(node, ast.FormattedValue) and node.format_spec is not None:
                for sub in ast.walk(node.format_spec):
                    if isinstance(sub, ast.FormattedValue):
                        violations.append(f"STEP[{step_idx}] FORBIDDEN_DYNAMIC_FORMAT_SPEC")
                    elif (
                        isinstance(sub, ast.Constant)
                        and isinstance(sub.value, str)
                        and any(int(d) > self.MAX_STRING_LITERAL_LEN for d in re.findall(r"\d+", sub.value))
                    ):
                        violations.append(f"STEP[{step_idx}] FORBIDDEN_FORMAT_WIDTH")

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
                elif isinstance(node.func, ast.Subscript):
                    violations.append(f"STEP[{step_idx}] FORBIDDEN_INDIRECT_CALL")
                else:
                    violations.append(f"STEP[{step_idx}] FORBIDDEN_DYNAMIC_CALL")

        return violations


@dataclass(slots=True)
class _FromScope:
    in_from: bool = False
    expect_table: bool = False
    from_allowed: bool = True
    in_with: bool = False
    expect_cte_name: bool = False
    pending_cte: str | None = None
    closing_cte: str | None = None
    active_ctes: set[str] = field(default_factory=set)


class SqlReadOnlyGuard:
    """Exige consultas SQL SELECT/WITH no recursivas con extraccion de subconsultas, dialecto configurable y cota de joins.

    Filtro lexico de defensa en profundidad; la solo-lectura la garantiza la base de datos.
    """

    ALLOWED_PREFIX = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)
    DOLLAR_QUOTE_PATTERN = re.compile(r"\$\$|\$[A-Za-z_][A-Za-z0-9_]*\$")
    # Keywords that are always forbidden anywhere outside string/identifier quotes
    ALWAYS_FORBIDDEN_KEYWORDS = re.compile(
        r"\b(TABLE|DROP|DELETE|TRUNCATE|ALTER|UPDATE|INSERT|GRANT|REVOKE|MERGE|REPLACE|CREATE|EXEC|EXECUTE|ATTACH|DETACH|PRAGMA|COPY|INTO|RECURSIVE|UNION|INTERSECT|EXCEPT|FOR\s+UPDATE|FOR\s+SHARE)\b",
        re.IGNORECASE,
    )
    # System catalogs and dangerous engine functions/procedures forbidden even when quoted
    FORBIDDEN_IDENTIFIERS = re.compile(
        r"\b(PG_SHADOW|PG_AUTHID|PG_ROLES|PG_USER|PG_HBA_FILE_RULES|PG_FILE_SETTINGS|PG_SETTINGS|SQLITE_MASTER|SQLITE_SCHEMA|SQLITE_TEMP_MASTER|PG_READ_FILE|PG_READ_BINARY_FILE|PG_LS_\w+|PG_STAT_\w+|PG_ADVISORY_\w+|PG_TRY_ADVISORY_\w+|PG_TERMINATE_BACKEND|PG_CANCEL_BACKEND|PG_RELOAD_CONF|PG_ROTATE_LOGFILE|PG_CREATE_RESTORE_POINT|PG_SWITCH_WAL|PG_START_BACKUP|PG_STOP_BACKUP|PG_SLEEP|SLEEP|BENCHMARK|RANDOMBLOB|ZEROBLOB|GENERATE_SERIES|REPEAT|LPAD|RPAD|DBMS_LOCK|LOAD_EXTENSION|DBLINK|DBLINK_\w+|LO_IMPORT|LO_EXPORT|LO_UNLINK|LO_GET|LO_PUT|LO_FROM_BYTEA|LOAD_FILE|QUERY_TO_XML|XMLTABLE)\b",
        re.IGNORECASE,
    )
    # Marca de un identificador que venia entrecomillado: nunca se lee como palabra clave.
    QUOTED_MARK = "\x00"
    QUALIFIED_DOT_PATTERN = re.compile(r"(?<=[A-Za-z0-9_$])\s*\.\s*(?=[A-Za-z_\x00])")
    # Statement-level keywords that can legitimately be unquoted column names (e.g. SELECT set, call FROM t)
    STATEMENT_START_FORBIDDEN = re.compile(
        r"^\s*(EXPLAIN|ANALYZE|SET|CALL|DO|LOAD|HANDLER|LOCK|UNLOCK|VACUUM|REINDEX|CLUSTER|REFRESH)\b",
        re.IGNORECASE,
    )
    FORBIDDEN_FUNC_CALLS = re.compile(
        r"\b(SET_CONFIG)\s*\(",
        re.IGNORECASE,
    )
    # El ambito lexico de CTEs se rastrea por nivel de parentesis en _extract_referenced_tables.
    # Maquina de estados de la clausula FROM: tokens tras el lexer (literales -> '', ids sin comillas).
    TOKEN_PATTERN = re.compile(r"[A-Za-z_\x00][A-Za-z0-9_.$\x00]*|''|[(),;]|\S")
    # Conjunto cerrado: un nombre que termina en "join" (last_join) no abre una clausula.
    JOIN_WORDS = frozenset({"join", "straight_join"})
    FROM_MODIFIERS = frozenset(
        {"natural", "left", "right", "full", "inner", "outer", "cross", "lateral", "only", "as", "on", "using"}
    )
    CLAUSE_BREAKERS = frozenset(
        {
            "select", "where", "group", "having", "order", "limit", "offset", "fetch",
            "window", "union", "intersect", "except", "qualify", "returning", "values",
        }
    )
    # Funciones cuya sintaxis usa FROM dentro de sus argumentos: ese FROM no abre una clausula.
    FROM_ARG_FUNCTIONS = frozenset({"extract", "substring", "trim", "position", "overlay"})

    DEFAULT_ALLOWED_FUNCTIONS: frozenset[str] = frozenset({
        "abs", "avg", "cast", "ceil", "ceiling", "char_length", "character_length",
        "coalesce", "concat", "count", "current_date", "current_timestamp", "date",
        "date_part", "date_trunc", "dense_rank", "extract", "first_value", "floor",
        "greatest", "ifnull", "iif", "json_extract", "json_extract_path_text",
        "lag", "last_value", "lead", "least", "length", "lower", "ltrim", "max",
        "min", "mod", "now", "nullif", "nvl", "power", "rank", "replace", "round",
        "row_number", "rtrim", "sqrt", "strftime", "substr", "substring", "sum",
        "trim", "upper",
    })
    NON_FUNCTION_PARENS: frozenset[str] = frozenset({
        "and", "as", "between", "case", "else", "exists", "filter", "from",
        "having", "in", "inner", "is", "join", "left", "not", "on", "or",
        "over", "right", "select", "then", "using", "values", "when", "where",
        "with", "within",
    })
    FUNC_CALL_PATTERN = re.compile(r"\b([A-Za-z_][A-Za-z0-9_.]*)\s*\(")

    def __init__(
        self,
        sql_tool_name: str = "sql_query",
        allowed_tables: frozenset[str] | None = None,
        allowed_functions: frozenset[str] | None = None,
        allow_backslash_escapes: bool = False,
        max_tables: int = 4,
    ) -> None:
        self._tool = sql_tool_name
        self._allowed_tables = (
            frozenset(allowed_tables)
            if allowed_tables is not None
            else None
        )
        self._allowed_functions = (
            frozenset(f.lower() for f in allowed_functions)
            if allowed_functions is not None
            else self.DEFAULT_ALLOWED_FUNCTIONS
        )
        self._allow_backslash = allow_backslash_escapes
        self._max_tables = max_tables

    @classmethod
    def _scrub_sql(
        cls,
        raw_query: str,
        allow_backslash: bool = False,
    ) -> tuple[str | None, str | None, str | None]:
        """Devuelve (sql_sin_literales_ni_quoted_ids, sql_con_quoted_ids_marcados, error).

        En la segunda salida cada identificador entrecomillado va sin comillas y precedido de
        `QUOTED_MARK`: conserva su nombre para la lista de tablas y no pasa por palabra clave.
        """
        if cls.QUOTED_MARK in raw_query:
            return None, None, "FORBIDDEN_CONTROL_CHARACTER"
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
                        if not allow_backslash:
                            return None, None, "FORBIDDEN_BACKSLASH_ESCAPE"
                        i += 2
                        continue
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

            if ch in {'"', '`', '['}:
                end_ch = ']' if ch == '[' else ch
                keyword_scan_out.append('""')
                i += 1
                ident_chars: list[str] = []
                closed = False
                while i < n:
                    if raw_query[i] == end_ch:
                        if end_ch != ']' and i + 1 < n and raw_query[i + 1] == end_ch:
                            ident_chars.append(end_ch)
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
                # Un identificador entrecomillado es un token entero: entre espacios no se funde con el
                # nombre que tenga pegado (`users"_public"` es la tabla `users` con un alias).
                table_scan_out.append(f" {cls.QUOTED_MARK}{unquoted} ")
                continue

            # '#' es comentario en MySQL y XOR en PostgreSQL: ambiguo, se rechaza.
            if ch == "#":
                return None, None, "FORBIDDEN_HASH_TOKEN"

            if ch == "-" and nxt == "-":
                # MySQL solo trata '--' como comentario si le sigue un espacio.
                if i + 2 < n and not raw_query[i + 2].isspace():
                    return None, None, "FORBIDDEN_AMBIGUOUS_LINE_COMMENT"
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
    def _extract_referenced_tables(cls, unquoted_sql: str) -> tuple[list[str], int]:
        """Extrae (tablas_base, total_relaciones_from_join) con ambito lexico de CTE por parentesis."""
        tables: list[str] = []
        relation_count = 0
        stack: list[_FromScope] = [_FromScope()]
        prev = ""
        for tok in cls.TOKEN_PATTERN.findall(unquoted_sql):
            frame = stack[-1]
            # Un token con marca viene de un identificador entrecomillado: es un nombre, no una
            # palabra clave, aunque se escriba "where" u "order".
            quoted = cls.QUOTED_MARK in tok
            name = tok.replace(cls.QUOTED_MARK, "")
            low = name.lower()
            keyword = "" if quoted else low
            if tok == "(":
                is_cte_body = frame.pending_cte is not None and prev in {"as", "materialized"}
                closing = frame.pending_cte if is_cte_body else None
                if is_cte_body:
                    frame.pending_cte = None
                stack.append(
                    _FromScope(
                        in_from=frame.expect_table,
                        expect_table=frame.expect_table,
                        from_allowed=(prev not in cls.FROM_ARG_FUNCTIONS),
                        closing_cte=closing,
                        active_ctes=set(frame.active_ctes),
                    )
                )
                frame.expect_table = False
            elif tok == ")":
                if len(stack) > 1:
                    closed = stack.pop()
                    if closed.closing_cte is not None:
                        stack[-1].active_ctes.add(closed.closing_cte)
            elif tok == ",":
                if frame.in_with and frame.pending_cte is None:
                    frame.expect_cte_name = True
                else:
                    frame.expect_table = frame.in_from
            elif keyword == "with" and prev in {"", "("}:
                frame.in_with = True
                frame.expect_cte_name = True
                frame.in_from = False
                frame.expect_table = False
            elif frame.expect_cte_name and re.match(r"^[A-Za-z_]", name):
                # Un CTE se identifica por su token exacto (grafia y comillas): PostgreSQL pliega a
                # minusculas lo no entrecomillado y MySQL distingue mayusculas, asi que `SECRETS` y
                # `secrets` no son el mismo nombre para los dos motores.
                frame.pending_cte = tok
                frame.expect_cte_name = False
            elif (keyword == "from" or keyword in cls.JOIN_WORDS) and frame.from_allowed:
                frame.in_from = True
                frame.expect_table = True
            elif keyword in cls.FROM_MODIFIERS:
                if keyword in {"on", "using"}:
                    frame.expect_table = False
            elif keyword in cls.CLAUSE_BREAKERS:
                if keyword == "select":
                    frame.in_with = False
                    frame.expect_cte_name = False
                    frame.pending_cte = None
                frame.in_from = False
                frame.expect_table = False
            elif frame.expect_table and re.match(r"^[A-Za-z_]", name):
                relation_count += 1
                if "." in tok or tok not in frame.active_ctes:
                    tables.append(tok)
                frame.expect_table = False
            prev = cls.QUOTED_MARK if quoted else low
        return tables, relation_count

    def check_plan(self, plan: AgentPlan) -> list[str]:
        errors: list[str] = []
        for idx, step in enumerate(plan.steps):
            if step.tool_name != self._tool:
                continue
            raw_query = str(step.arguments.get("query", ""))
            scrubbed, unquoted_sql, lex_err = self._scrub_sql(
                raw_query, allow_backslash=self._allow_backslash
            )
            if lex_err is not None:
                errors.append(f"STEP[{idx}] {lex_err}")
                continue
            if not scrubbed or not unquoted_sql:
                errors.append(f"STEP[{idx}] EMPTY_SQL_QUERY")
                continue

            without_trailing = scrubbed[:-1].strip() if scrubbed.endswith(";") else scrubbed
            unquoted_trimmed = (
                unquoted_sql[:-1].strip() if unquoted_sql.endswith(";") else unquoted_sql
            )
            marked_clean = self.QUALIFIED_DOT_PATTERN.sub(".", unquoted_trimmed)
            unquoted_clean = marked_clean.replace(self.QUOTED_MARK, "")
            if ";" in without_trailing:
                errors.append(f"STEP[{idx}] FORBIDDEN_MULTI_STATEMENT_SQL")
                continue

            stmt_match = self.STATEMENT_START_FORBIDDEN.match(without_trailing)
            if stmt_match:
                errors.append(
                    f"STEP[{idx}] FORBIDDEN_SQL_OP: '{stmt_match.group(1).upper()}'"
                )
                continue

            fn_match = self.FORBIDDEN_FUNC_CALLS.search(unquoted_clean)
            if fn_match:
                errors.append(
                    f"STEP[{idx}] FORBIDDEN_SQL_OP: '{fn_match.group(1).upper()}'"
                )
                continue

            keyword_match = self.ALWAYS_FORBIDDEN_KEYWORDS.search(without_trailing)
            if keyword_match:
                errors.append(
                    f"STEP[{idx}] FORBIDDEN_SQL_OP: '{keyword_match.group(1).upper()}'"
                )
                continue

            ident_match = self.FORBIDDEN_IDENTIFIERS.search(unquoted_clean)
            if ident_match:
                errors.append(
                    f"STEP[{idx}] FORBIDDEN_SQL_OP: '{ident_match.group(1).upper()}'"
                )
                continue

            if not self.ALLOWED_PREFIX.match(without_trailing):
                first_token = without_trailing.split(None, 1)[0].upper()
                errors.append(
                    f"STEP[{idx}] FORBIDDEN_SQL_OP: '{first_token}'"
                )
                continue

            fn_rejected = False
            for fn_tok in self.FUNC_CALL_PATTERN.findall(unquoted_clean):
                base_fn = fn_tok.split(".")[-1].lower()
                if base_fn in self.NON_FUNCTION_PARENS:
                    continue
                if base_fn not in self._allowed_functions:
                    errors.append(f"STEP[{idx}] FORBIDDEN_SQL_OP: '{fn_tok.upper()}' (function not in allowlist)")
                    fn_rejected = True
                    break
            if fn_rejected:
                continue

            referenced, relation_count = self._extract_referenced_tables(marked_clean)
            if relation_count > self._max_tables:
                errors.append(
                    f"STEP[{idx}] FORBIDDEN_EXCESSIVE_TABLE_JOINS: {relation_count} > {self._max_tables}"
                )
                continue

            if self._allowed_tables is not None:
                for tbl in referenced:
                    table = tbl.replace(self.QUOTED_MARK, "")
                    # La lista se compara literal. Una parte sin comillas solo vale en minusculas: es la
                    # grafia que nombra la misma tabla en PostgreSQL (pliega), SQLite (no distingue) y
                    # MySQL en Linux (distingue).
                    lowercase = all(p.startswith(self.QUOTED_MARK) or p == p.lower() for p in tbl.split("."))
                    if not lowercase:
                        errors.append(
                            f"STEP[{idx}] FORBIDDEN_SQL_TABLE: '{table}' (unquoted names must be lowercase)"
                        )
                    elif table not in self._allowed_tables:
                        errors.append(
                            f"STEP[{idx}] FORBIDDEN_SQL_TABLE: '{table}'"
                        )
        return errors


class CompositeGuevuraGuard:
    """Evaluador compuesto de invariantes para el nodo Guevura (4)."""
    def __init__(self, rules: tuple[PlanRule, ...]) -> None:
        self._rules = rules

    @classmethod
    def from_contract(
        cls, contract: RunContract, extra_rules: tuple[PlanRule, ...] = ()
    ) -> CompositeGuevuraGuard:
        """Bina -> Guevura (par canonico 4): las fronteras del contrato son la primera regla."""
        return cls(rules=(ToolAllowlistGuard(contract.allowed_tools), *extra_rules))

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
