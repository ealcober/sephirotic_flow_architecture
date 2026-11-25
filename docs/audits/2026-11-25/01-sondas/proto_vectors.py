import proto_guards  # noqa: F401  aplica el prototipo
from sfa_ai import AgentPlan, AstCodeSafetyGuard, SqlReadOnlyGuard, ToolCall

sg = SqlReadOnlyGuard(allowed_tables=frozenset({"users", "orders"}))
must_block = [
    "WITH x AS (TABLE secrets) SELECT * FROM x",
    "SELECT * FROM (secrets CROSS JOIN users)",
    "SELECT * FROM users STRAIGHT_JOIN secrets",
    "SELECT a FROM users #'\n, secrets -- '",
    "SELECT * FROM otherschema.users",
    "SELECT 1 --1 FROM secrets",
    "SELECT * FROM (secrets)",
    "SELECT * FROM users u JOIN orders o ON u.id = o.uid, secrets",
    "SELECT * FROM users WHERE id IN (SELECT uid FROM secrets)",
    "SELECT * FROM users, secrets",
]
must_pass = [
    "SELECT a, (b + 1) AS c FROM users",
    "SELECT extract(year FROM created_at) FROM orders",
    "SELECT trim(both ' ' FROM name) FROM users",
    "SELECT u.id, count(*) FROM users u LEFT JOIN orders o ON o.uid = u.id GROUP BY u.id ORDER BY 2",
    "WITH recent AS (SELECT * FROM orders) SELECT * FROM recent r JOIN users u ON u.id = r.uid",
    "SELECT * FROM users -- trailing comment\n",
    "SELECT id FROM users WHERE name = 'a#b--c'",
]
plan = lambda q: AgentPlan("t", (ToolCall("sql_query", {"query": q}),))
for q in must_block:
    print("BLOCK", bool(sg.check_plan(plan(q))), repr(q))
for q in must_pass:
    print("PASS ", not sg.check_plan(plan(q)), repr(q), sg.check_plan(plan(q)))
g = AstCodeSafetyGuard()
cp = lambda c: g.check_plan(AgentPlan("t", (ToolCall("python_exec", {"code": c}),)))
for c in ['x = "%999999999d" % 1', 'x = f"{1:>999999999}"', 'w = 9\nx = f"{1:>{w}}"', 'f = "%d"\nx = f % 3']:
    print("BLOCK", bool(cp(c)), repr(c))
for c in ['print("%.2f" % 3.14159)', 'x = 7\nprint(f"{x:>10}")', 'print(10 % 3)', 'n = 5\nprint(n % 2)']:
    print("PASS ", not cp(c), repr(c), cp(c))
