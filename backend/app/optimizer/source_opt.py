"""Source-level (AST) optimiser for MiniC.

Passes (iterated to a fixed point):
  constant propagation, constant folding, algebraic simplification,
  unreachable-code elimination (constant conditions), dead-code elimination (never-read variables).
Every rewrite is recorded with technique, line, before/after text and an explanation.
All MiniC expressions are side-effect free, so removing unread computations is safe; expressions that could
trap at run time (`/`, `%`) are never deleted, only folded when the result is well defined.
The input tree must already have passed semantic analysis (symbol/type annotations).
"""
from app.compiler.ast_nodes import Node, expr_text, to_source
from app.compiler.consts import const_eval, NOT_CONST, type_of_value, INT_MIN, INT_MAX


def lit(value, line, col):
    n = Node("Literal", line, col, value=value, vtype=type_of_value(value))
    n.attrs["type"] = n.vtype
    return n


def can_trap(e: Node) -> bool:
    if e.kind == "Binary" and e.op in ("/", "%"):
        return True
    return any(can_trap(c) for _, c in e.children())


def coerce(ty, v):
    if ty == "float" and type_of_value(v) == "int":
        return float(v)
    if ty == "int" and type_of_value(v) == "float":
        i = int(v)
        return i if INT_MIN <= i <= INT_MAX else NOT_CONST
    return v


def assigned_syms(n: Node, out=None):
    out = set() if out is None else out
    if n.kind in ("Assign", "VarDecl") and "sym" in n.attrs:
        out.add(n.attrs["sym"])
    for _, c in n.children():
        assigned_syms(c, out)
    return out


def count_reads(n: Node, counts=None):
    counts = {} if counts is None else counts
    if n.kind == "Var" and "sym" in n.attrs:
        counts[n.attrs["sym"]] = counts.get(n.attrs["sym"], 0) + 1
    for _, c in n.children():
        count_reads(c, counts)
    return counts


class SourceOptimizer:
    def __init__(self, program: Node, symbols):
        self.prog = program.clone()
        self.symtype = {s.id: s.type for s in symbols}
        self.changes: list[dict] = []
        self.dirty = False

    def record(self, technique, line, before, after, why):
        self.changes.append({"technique": technique, "line": line, "before": before, "after": after, "explanation": why})
        self.dirty = True

    # ------------------------------------------------------------------ expressions
    def simplify(self, e: Node) -> Node:
        if e.kind == "Binary":
            e.f["left"], e.f["right"] = self.simplify(e.left), self.simplify(e.right)
        elif e.kind == "Unary":
            e.f["operand"] = self.simplify(e.operand)
        else:
            return e
        v = const_eval(e) if all(c.kind == "Literal" for _, c in e.children()) else NOT_CONST
        if v is not NOT_CONST:
            new = lit(v, e.line, e.col)
            self.record("Constant folding", e.line, expr_text(e), expr_text(new),
                        "All operands are compile-time constants, so the expression is evaluated by the compiler.")
            return new
        return self.algebra(e)

    def algebra(self, e: Node) -> Node:
        ty = e.attrs.get("type")
        same = lambda x: x.attrs.get("type") == ty  # noqa: E731  (replacement must keep the expression's type)

        def num(n, val):
            return n.kind == "Literal" and n.vtype in ("int", "float") and n.value == val

        def boolean(n, val):
            return n.kind == "Literal" and n.vtype == "bool" and n.value is val

        def done(new, why, rule):
            self.record("Algebraic simplification", e.line, expr_text(e), expr_text(new), f"{rule}: {why}")
            return new

        if e.kind == "Unary":
            o = e.operand
            if o.kind == "Unary" and o.op == e.op and same(o.operand):
                return done(o.operand, "applying the same unary operator twice cancels out", f"{e.op}{e.op}x -> x")
            return e
        l, r, op = e.left, e.right, e.op
        if op == "+":
            if num(r, 0) and same(l):
                return done(l, "adding zero does not change the value", "x + 0 -> x")
            if num(l, 0) and same(r):
                return done(r, "adding zero does not change the value", "0 + x -> x")
        elif op == "-":
            if num(r, 0) and same(l):
                return done(l, "subtracting zero does not change the value", "x - 0 -> x")
            if l.kind == "Var" and r.kind == "Var" and l.attrs.get("sym") == r.attrs.get("sym") and ty == "int":
                return done(lit(0, e.line, e.col), "a value minus itself is zero", "x - x -> 0")
        elif op == "*":
            if num(r, 1) and same(l):
                return done(l, "multiplying by one does not change the value", "x * 1 -> x")
            if num(l, 1) and same(r):
                return done(r, "multiplying by one does not change the value", "1 * x -> x")
            if ty == "int" and ((num(r, 0) and r.vtype == "int" and not can_trap(l)) or (num(l, 0) and l.vtype == "int" and not can_trap(r))):
                return done(lit(0, e.line, e.col), "multiplying an integer by zero gives zero", "x * 0 -> 0")
        elif op == "/":
            if num(r, 1) and same(l):
                return done(l, "dividing by one does not change the value", "x / 1 -> x")
        elif op == "&&":
            if boolean(r, True):
                return done(l, "'and true' does not change the value", "x && true -> x")
            if boolean(l, True):
                return done(r, "'true and' does not change the value", "true && x -> x")
            if boolean(l, False) or (boolean(r, False) and not can_trap(l)):
                return done(lit(False, e.line, e.col), "'and false' is always false", "x && false -> false")
        elif op == "||":
            if boolean(r, False):
                return done(l, "'or false' does not change the value", "x || false -> x")
            if boolean(l, False):
                return done(r, "'false or' does not change the value", "false || x -> x")
            if boolean(l, True) or (boolean(r, True) and not can_trap(l)):
                return done(lit(True, e.line, e.col), "'or true' is always true", "x || true -> true")
        return e

    def subst(self, e: Node, env: dict) -> Node:
        if e.kind == "Var":
            c = env.get(e.attrs.get("sym"))
            if c is not None:
                new = lit(c.value, e.line, e.col)
                self.record("Constant propagation", e.line, e.name, expr_text(new),
                            f"'{e.name}' always holds this constant at this point, so its value is substituted.")
                return new
            return e
        for k, c in list(e.children()):
            if "[" not in k:
                e.f[k] = self.subst(c, env)
        return e

    def rewrite(self, e: Node, env: dict) -> Node:
        return self.simplify(self.subst(e, env))

    # ------------------------------------------------------------------ propagation over statements
    def prop_list(self, stmts, env):
        for s in stmts:
            self.prop_stmt(s, env)

    def set_const(self, sym, expr, env):
        v = const_eval(expr) if expr is not None else NOT_CONST
        v = coerce(self.symtype.get(sym), v) if v is not NOT_CONST else v
        if v is NOT_CONST:
            env.pop(sym, None)
        else:
            env[sym] = lit(v, expr.line, expr.col)

    def prop_stmt(self, s: Node, env: dict):
        k = s.kind
        if k in ("VarDecl", "Assign"):
            sym = s.attrs["sym"]
            slot = "init" if k == "VarDecl" else "expr"
            if s.f.get(slot) is not None:
                s.f[slot] = self.rewrite(s.f[slot], env)
            self.set_const(sym, s.f.get(slot), env)
        elif k == "Print":
            s.f["args"] = [self.rewrite(a, env) for a in s.args]
        elif k == "Block":
            self.prop_list(s.stmts, env)
        elif k == "If":
            s.f["cond"] = self.rewrite(s.cond, env)
            e1, e2 = dict(env), dict(env)
            self.prop_stmt(s.then, e1)
            if s.els is not None:
                self.prop_stmt(s.els, e2)
            env.clear()
            env.update({a: v for a, v in e1.items() if a in e2 and e2[a].value == v.value and type(e2[a].value) is type(v.value)})
        elif k in ("While", "For"):
            if k == "For" and s.init is not None:
                self.prop_stmt(s.init, env)
            for a in assigned_syms(s):
                env.pop(a, None)
            if s.cond is not None:
                s.f["cond"] = self.rewrite(s.cond, env)
            inner = dict(env)
            self.prop_stmt(s.body, inner)
            if k == "For" and s.update is not None:
                self.prop_stmt(s.update, dict(env))

    # ------------------------------------------------------------------ dead / unreachable code
    def dce_list(self, stmts: list) -> list:
        out = []
        for s in stmts:
            out.extend(self.dce_stmt(s))
        return out

    def dce_block(self, block: Node, label: str) -> Node:
        """Process a loop/branch body; an emptied body stays as an empty block (the statement owns it)."""
        r = self.dce_stmt(block)
        return r[0] if r else Node("Block", block.line, block.col, stmts=[], scope=label)

    def splice(self, block: Node):
        stmts = self.dce_list(block.stmts)
        if any(x.kind == "VarDecl" for x in stmts):  # keep the scope so declarations cannot clash with outer names
            return [Node("Block", block.line, block.col, stmts=stmts, scope="block")]
        return stmts

    @staticmethod
    def is_bool_lit(n, value=None):
        return n is not None and n.kind == "Literal" and n.vtype == "bool" and (value is None or n.value is value)

    def dce_stmt(self, s: Node) -> list:
        k = s.kind
        if k == "Block":
            s.f["stmts"] = self.dce_list(s.stmts)
            return [s] if s.stmts else []
        if k == "If":
            c = s.cond
            if self.is_bool_lit(c):
                taken = s.then if c.value else s.els
                self.record("Unreachable code elimination", s.line, f"if ({expr_text(c)}) ...",
                            "taken branch only" if taken is not None else "(removed)",
                            f"The condition is the constant {expr_text(c)}, so the {'else' if c.value else 'then'} path can never run.")
                if taken is None:
                    return []
                return self.dce_stmt(taken) if taken.kind == "If" else self.splice(taken)
            s.f["then"] = self.dce_block(s.then, "if")
            if s.els is not None:
                r = self.dce_stmt(s.els)
                s.f["els"] = r[0] if r else None
            if not s.then.stmts and s.els is None and not can_trap(s.cond):
                self.record("Dead code elimination", s.line, f"if ({expr_text(s.cond)}) {{ }}", "(removed)",
                            "The statement has an empty body and no side effects.")
                return []
            return [s]
        if k == "While":
            if self.is_bool_lit(s.cond, False):
                self.record("Unreachable code elimination", s.line, "while (false) { ... }", "(removed)",
                            "The loop condition is constant false, so the body can never execute.")
                return []
            s.f["body"] = self.dce_block(s.body, "while")
            return [s]
        if k == "For":
            if self.is_bool_lit(s.cond, False):
                self.record("Unreachable code elimination", s.line, "for (...; false; ...) { ... }", "(removed)",
                            "The loop condition is constant false, so the body never executes (the loop variable is scoped to the loop).")
                return []
            s.f["body"] = self.dce_block(s.body, "for-body")
            return [s]
        return [s]

    def remove_unused(self) -> bool:
        reads = count_reads(self.prog)
        dead = {sid for sid in self.symtype if reads.get(sid, 0) == 0}
        before = len(self.changes)

        def removable(n):
            e = n.f.get("init" if n.kind == "VarDecl" else "expr")
            return n.attrs.get("sym") in dead and (e is None or not can_trap(e))

        def drop(n, what):
            self.record("Dead code elimination", n.line, to_source(n).strip(), "(removed)",
                        f"'{n.name}' is never read, so {what} has no observable effect.")

        def clean_list(stmts):
            out = []
            for s in stmts:
                if s.kind in ("VarDecl", "Assign") and removable(s):
                    drop(s, "computing and storing it")
                    continue
                clean_inside(s)
                out.append(s)
            return out

        def clean_inside(s):
            if s.kind == "Block":
                s.f["stmts"] = clean_list(s.stmts)
            elif s.kind == "If":
                clean_inside(s.then)
                if s.els is not None:
                    clean_inside(s.els)
            elif s.kind == "While":
                clean_inside(s.body)
            elif s.kind == "For":
                for key in ("init", "update"):
                    n = s.f.get(key)
                    if n is not None and removable(n):
                        drop(n, "this part of the loop header")
                        s.f[key] = None
                clean_inside(s.body)

        self.prog.f["body"] = clean_list(self.prog.body)
        return len(self.changes) > before

    # ------------------------------------------------------------------ driver
    def run(self, max_rounds=12):
        for _ in range(max_rounds):
            self.dirty = False
            self.prop_list(self.prog.body, {})
            self.prog.f["body"] = self.dce_list(self.prog.body)
            self.remove_unused()
            if not self.dirty:
                break
        return self.prog, self.changes


def optimize_source(program: Node, symbols):
    opt = SourceOptimizer(program, symbols)
    tree, changes = opt.run()
    return tree, changes
