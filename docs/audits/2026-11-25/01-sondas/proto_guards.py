"""Prototipo en memoria de los puntos 10 y 11; se carga como plugin de pytest (-p proto_guards)."""
from __future__ import annotations

import ast
import re

from sfa_ai import guardrails as G

S = G.SqlReadOnlyGuard
S.ALWAYS_FORBIDDEN_KEYWORDS = re.compile(
    S.ALWAYS_FORBIDDEN_KEYWORDS.pattern.replace(r"\b(DROP|", r"\b(TABLE|DROP|"), re.IGNORECASE)
S.TOKEN_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_.$]*|''|[(),;]|\S")
S.FROM_MODIFIERS = frozenset({"natural", "left", "right", "full", "inner", "outer", "cross", "lateral", "only", "as", "on", "using"})
S.CLAUSE_BREAKERS = frozenset({"select", "where", "group", "having", "order", "limit", "offset", "fetch",
                               "window", "union", "intersect", "except", "qualify", "returning", "values"})
S.FROM_ARG_FUNCTIONS = frozenset({"extract", "substring", "trim", "position", "overlay"})


def _extract(cls, unquoted_sql: str) -> list[str]:  # type: ignore[no-untyped-def]
    cte_names = {m.lower() for m in cls.CTE_NAME_PATTERN.findall(unquoted_sql)}
    tables: list[str] = []
    stack: list[list[bool]] = [[False, False, True]]  # [in_from, expecting_table, from_allowed]
    prev = ""
    for tok in cls.TOKEN_PATTERN.findall(unquoted_sql):
        frame = stack[-1]
        low = tok.lower()
        if tok == "(":
            stack.append([frame[1], frame[1], prev not in cls.FROM_ARG_FUNCTIONS])
            frame[1] = False
        elif tok == ")":
            if len(stack) > 1:
                stack.pop()
        elif tok == ",":
            frame[1] = frame[0]
        elif (low == "from" or low.endswith("join")) and frame[2]:
            frame[0] = frame[1] = True
        elif low in cls.FROM_MODIFIERS:
            if low in {"on", "using"}:
                frame[1] = False
        elif low in cls.CLAUSE_BREAKERS:
            frame[0] = frame[1] = False
        elif frame[1] and re.match(r"^[A-Za-z_]", tok):
            if "." in tok or low not in cte_names:
                tables.append(tok)
            frame[1] = False
        prev = low
    return tables


S._extract_referenced_tables = classmethod(_extract)  # type: ignore[assignment]

_orig_scrub = S._scrub_sql.__func__  # type: ignore[attr-defined]


def _scrub(cls, raw_query: str, allow_backslash: bool = False):  # type: ignore[no-untyped-def]
    out = _orig_scrub(cls, raw_query, allow_backslash)
    if out[2] is not None:
        return out
    # Repasa el texto fuera de literales/identificadores: '#' y '--' sin espacio son ambiguos
    i, n, q = 0, len(raw_query), None
    while i < n:
        ch = raw_query[i]
        if q:
            if ch == q:
                q = None
        elif ch in "'\"`":
            q = ch
        elif ch == "[":
            q = "]"
        elif ch == "#":
            return None, None, "FORBIDDEN_HASH_TOKEN"
        elif ch == "-" and raw_query[i + 1:i + 2] == "-":
            if i + 2 < n and not raw_query[i + 2].isspace():
                return None, None, "FORBIDDEN_AMBIGUOUS_LINE_COMMENT"
            j = raw_query.find("\n", i)
            i = n if j == -1 else j
            continue
        elif ch == "/" and raw_query[i + 1:i + 2] == "*":
            j = raw_query.find("*/", i + 2)
            i = n if j == -1 else j + 2
            continue
        i += 1
    return out


S._scrub_sql = classmethod(_scrub)  # type: ignore[assignment]

_orig_check = S.check_plan


def _check(self, plan):  # type: ignore[no-untyped-def]
    # comparacion por nombre completo: se simula envolviendo allowed_tables
    errors = _orig_check(self, plan)
    if self._allowed_tables is None:
        return errors
    for idx, step in enumerate(plan.steps):
        if step.tool_name != self._tool:
            continue
        sc = self._scrub_sql(str(step.arguments.get("query", "")), self._allow_backslash)
        if sc[1] is None:
            continue
        uq = sc[1][:-1].strip() if sc[1].endswith(";") else sc[1]
        for tbl in self._extract_referenced_tables(uq):
            if tbl.lower() not in self._allowed_tables:
                msg = f"STEP[{idx}] FORBIDDEN_SQL_TABLE: '{tbl}'"
                if msg not in errors:
                    errors.append(msg)
    return errors


S.check_plan = _check  # type: ignore[method-assign]

A = G.AstCodeSafetyGuard
_orig_inspect = A._inspect_ast
WIDTH = re.compile(r"%[-+ #0]*(\*|\d+)?(?:\.(\*|\d+))?")


def _inspect(self, code: str, step_idx: int) -> list[str]:  # type: ignore[no-untyped-def]
    v = _orig_inspect(self, code, step_idx)
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return v
    seq_vars = self._collect_sequence_vars(tree)
    cap = self.MAX_STRING_LITERAL_LEN
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and self._is_sequence_expr(node.left, seq_vars):
            if isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
                for m in WIDTH.finditer(node.left.value):
                    if any(g == "*" or (g and int(g) > cap) for g in m.groups()):
                        v.append(f"STEP[{step_idx}] FORBIDDEN_FORMAT_WIDTH")
            else:
                v.append(f"STEP[{step_idx}] FORBIDDEN_DYNAMIC_FORMAT_STRING")
        elif isinstance(node, ast.FormattedValue) and node.format_spec is not None:
            for sub in ast.walk(node.format_spec):
                if isinstance(sub, ast.FormattedValue):
                    v.append(f"STEP[{step_idx}] FORBIDDEN_DYNAMIC_FORMAT_SPEC")
                elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    if any(int(d) > cap for d in re.findall(r"\d+", sub.value)):
                        v.append(f"STEP[{step_idx}] FORBIDDEN_FORMAT_WIDTH")
    return v


A._inspect_ast = _inspect  # type: ignore[method-assign]
