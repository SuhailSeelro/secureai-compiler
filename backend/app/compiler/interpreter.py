"""Tree-walking interpreter for MiniC (used to *execute* MiniC programs, inside the sandboxed worker process).
Safety: step limit against infinite loops; integer overflow, division by zero and float overflow raise run-time errors.
"""
from app.compiler.ast_nodes import Node, lit_text
from app.compiler.consts import fold_binary, fold_unary, NOT_CONST, INT_MIN, INT_MAX

ZERO = {"int": 0, "float": 0.0, "bool": False, "string": ""}


class MiniRuntimeError(Exception):
    def __init__(self, msg, line):
        super().__init__(msg)
        self.msg, self.line = msg, line


def fmt(v):
    return v if isinstance(v, str) else lit_text(v)


class Interpreter:
    def __init__(self, program: Node, symbols, write, max_steps=2_000_000):
        self.prog, self.write, self.max_steps, self.steps = program, write, max_steps, 0
        self.types = {s.id: s.type for s in symbols}
        self.env: dict[int, object] = {}

    def tick(self, n):
        self.steps += 1
        if self.steps > self.max_steps:
            raise MiniRuntimeError(f"Step limit of {self.max_steps:,} exceeded (possible infinite loop)", n.line)

    def run(self):
        for s in self.prog.body:
            self.exec(s)

    def store(self, sym, v, n):
        t = self.types[sym]
        if t == "float" and isinstance(v, int) and not isinstance(v, bool):
            v = float(v)
        elif t == "int" and isinstance(v, float):
            v = int(v)
            if not INT_MIN <= v <= INT_MAX:
                raise MiniRuntimeError("Integer overflow in conversion from float", n.line)
        self.env[sym] = v

    def exec(self, n: Node):
        self.tick(n)
        k = n.kind
        if k == "VarDecl":
            sym = n.attrs["sym"]
            self.store(sym, self.eval(n.init) if n.init is not None else ZERO[n.vtype], n)
        elif k == "Assign":
            self.store(n.attrs["sym"], self.eval(n.expr), n)
        elif k == "Print":
            self.write(" ".join(fmt(self.eval(a)) for a in n.args) + "\n")
        elif k == "Block":
            for s in n.stmts:
                self.exec(s)
        elif k == "If":
            if self.eval(n.cond):
                self.exec(n.then)
            elif n.els is not None:
                self.exec(n.els)
        elif k == "While":
            while self.eval(n.cond):
                self.exec(n.body)
                self.tick(n)
        elif k == "For":
            if n.init is not None:
                self.exec(n.init)
            while n.cond is None or self.eval(n.cond):
                self.exec(n.body)
                if n.update is not None:
                    self.exec(n.update)
                self.tick(n)

    def eval(self, e: Node):
        self.tick(e)
        k = e.kind
        if k == "Literal":
            return e.value
        if k == "Var":
            sym = e.attrs["sym"]
            return self.env.get(sym, ZERO[self.types[sym]])
        if k == "Unary":
            v = fold_unary(e.op, self.eval(e.operand))
            if v is NOT_CONST:
                raise MiniRuntimeError("Integer overflow", e.line)
            return v
        if e.op == "&&":
            return bool(self.eval(e.left)) and bool(self.eval(e.right))
        if e.op == "||":
            return bool(self.eval(e.left)) or bool(self.eval(e.right))
        a, b = self.eval(e.left), self.eval(e.right)
        if e.op in ("/", "%") and b == 0 and not isinstance(b, bool):
            raise MiniRuntimeError("Division by zero", e.line)
        v = fold_binary(e.op, a, b)
        if v is NOT_CONST:
            raise MiniRuntimeError("Arithmetic overflow", e.line)
        return v
