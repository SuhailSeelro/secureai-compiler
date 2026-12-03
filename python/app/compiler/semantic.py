"""Semantic analysis for MiniC: scopes, symbol table, type checking and diagnostics.

The analyser annotates the AST in place: every Var/Assign/VarDecl gets attrs['sym'] (unique symbol id) and every
expression gets attrs['type']. The optimisers and the IR generator rely on these annotations.
"""
from dataclasses import dataclass
from app.compiler.ast_nodes import Node, expr_text, lit_text
from app.compiler.consts import const_eval, NOT_CONST, INT_MAX, INT_MIN

NUM = ("int", "float")


@dataclass
class Symbol:
    id: int
    name: str
    type: str
    scope: str
    line: int
    column: int
    init_expr: str | None = None
    initial_value: str | None = None
    reads: int = 0
    writes: int = 0

    def to_dict(self):
        return {"id": self.id, "name": self.name, "type": self.type, "scope": self.scope, "line": self.line,
                "column": self.column, "initial_value": self.initial_value, "init_expr": self.init_expr,
                "reads": self.reads, "writes": self.writes}


class Analyzer:
    def __init__(self):
        self.symbols: list[Symbol] = []
        self.scopes: list[tuple[str, dict[str, Symbol]]] = []
        self.diags: list[dict] = []
        self.assigned: set[int] = set()

    # ---- diagnostics
    def diag(self, severity, node, msg):
        self.diags.append({"severity": severity, "line": node.line, "column": node.col, "message": msg})

    # ---- scopes
    def push(self, label, node):
        self.scopes.append((f"{label}@L{node.line}" if label != "global" else "global", {}))

    def pop(self):
        self.scopes.pop()

    def lookup(self, name):
        for _, table in reversed(self.scopes):
            if name in table:
                return table[name]
        return None

    def scope_path(self):
        return " > ".join(s for s, _ in self.scopes)

    def declare(self, node: Node):
        label, table = self.scopes[-1]
        if node.name in table:
            first = table[node.name]
            self.diag("error", node, f"Duplicate declaration of '{node.name}' in the same scope (first declared on line {first.line})")
        else:
            outer = self.lookup(node.name)
            if outer is not None:
                self.diag("info", node, f"'{node.name}' shadows the declaration on line {outer.line}")
        init_text = initial = None
        if node.init is not None:
            init_text = expr_text(node.init)
            v = const_eval(node.init)
            if v is not NOT_CONST:
                initial = lit_text(v)
        sym = Symbol(len(self.symbols) + 1, node.name, node.vtype, self.scope_path(), node.line, node.f.get("name_col", node.col),
                     init_text, initial)
        self.symbols.append(sym)
        table[node.name] = sym
        node.attrs["sym"] = sym.id
        return sym

    # ---- traversal
    def run(self, program: Node):
        self.push("global", program)
        for s in program.body:
            self.stmt(s)
        self.pop()
        for s in self.symbols:
            if s.reads == 0:
                where = Node("x", s.line, s.column)
                self.diag("warning", where, f"Variable '{s.name}' is " + ("assigned but never read" if s.writes else "declared but never used"))
        self.diags.sort(key=lambda d: (d["line"], d["column"]))
        return self

    def stmt(self, n: Node):
        k = n.kind
        if k == "VarDecl":
            t = self.expr(n.init) if n.init is not None else None
            sym = self.declare(n)  # declared after init is analysed: `int x = x;` is an error
            if n.init is not None:
                sym.writes += 1
                self.assigned.add(sym.id)
                self.check_assign(n, sym.type, t, n.name)
        elif k == "Assign":
            t = self.expr(n.expr)
            sym = self.lookup(n.name)
            if sym is None:
                self.diag("error", n, f"Assignment to undeclared variable '{n.name}'")
                return
            n.attrs["sym"] = sym.id
            sym.writes += 1
            self.assigned.add(sym.id)
            self.check_assign(n, sym.type, t, n.name)
        elif k == "Print":
            for a in n.args:
                self.expr(a)
        elif k == "Block":
            self.push(n.f.get("scope", "block"), n)
            for s in n.stmts:
                self.stmt(s)
            self.pop()
        elif k == "If":
            self.cond(n.cond, "if")
            self.stmt(n.then)
            if n.els is not None:
                self.stmt(n.els)
        elif k == "While":
            self.cond(n.cond, "while")
            self.stmt(n.body)
        elif k == "For":
            self.push("for", n)
            if n.init is not None:
                self.stmt(n.init)
            if n.cond is not None:
                self.cond(n.cond, "for")
            if n.update is not None:
                self.stmt(n.update)
            self.stmt(n.body)
            self.pop()

    def cond(self, e, what):
        t = self.expr(e)
        if t == "int":
            self.diag("warning", e, f"Integer used as {what} condition; prefer an explicit comparison")
        elif t is not None and t != "bool":
            self.diag("error", e, f"The {what} condition must be bool, found '{t}'")

    def check_assign(self, node, target, value, name):
        if value is None or target == value:
            return
        if target == "float" and value == "int":
            return
        if target == "int" and value == "float":
            self.diag("warning", node, f"Implicit narrowing conversion from 'float' to 'int' when assigning to '{name}'")
            return
        self.diag("error", node, f"Type mismatch: cannot assign '{value}' to variable '{name}' of type '{target}'")

    # ---- expressions: return inferred type or None (after reporting)
    def expr(self, e: Node):
        t = self._expr(e)
        if t:
            e.attrs["type"] = t
        return t

    def _expr(self, e: Node):
        k = e.kind
        if k == "Literal":
            if e.vtype == "int" and not (INT_MIN <= e.value <= INT_MAX + 1):
                self.diag("error", e, f"Integer literal {e.value} is out of range for 32-bit int")
            return e.vtype
        if k == "Var":
            sym = self.lookup(e.name)
            if sym is None:
                self.diag("error", e, f"Use of undeclared variable '{e.name}'")
                return None
            sym.reads += 1
            e.attrs["sym"] = sym.id
            if sym.id not in self.assigned:
                self.diag("warning", e, f"'{e.name}' may be used before it is initialised")
            return sym.type
        if k == "Unary":
            t = self.expr(e.operand)
            if t is None:
                return None
            if e.op == "-" and t in NUM:
                return t
            if e.op == "!" and t == "bool":
                return "bool"
            self.diag("error", e, f"Operator '{e.op}' cannot be applied to '{t}'")
            return None
        # Binary
        lt, rt = self.expr(e.left), self.expr(e.right)
        if lt is None or rt is None:
            return None
        op = e.op
        bad = lambda: self.diag("error", e, f"Operator '{op}' cannot be applied to '{lt}' and '{rt}'") or None  # noqa: E731
        if op in ("+", "-", "*", "/", "%"):
            if op == "+" and lt == rt == "string":
                return "string"
            if lt in NUM and rt in NUM:
                if op == "%" and not (lt == rt == "int"):
                    return bad()
                if op in ("/", "%"):
                    rv = const_eval(e.right)
                    if rv is not NOT_CONST and rv == 0 and not isinstance(rv, bool):
                        self.diag("error", e, "Division by zero")
                return "float" if "float" in (lt, rt) else "int"
            return bad()
        if op in ("<", "<=", ">", ">="):
            return "bool" if (lt in NUM and rt in NUM) else bad()
        if op in ("==", "!="):
            return "bool" if ((lt in NUM and rt in NUM) or lt == rt) else bad()
        if op in ("&&", "||"):
            return "bool" if lt == rt == "bool" else bad()
        return bad()


def analyze(program: Node):
    a = Analyzer().run(program)
    return a.symbols, a.diags
