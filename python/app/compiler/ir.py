"""Three-address-code (TAC) generation for MiniC.

Operands are tuples: ("v", name) for variables/temporaries and ("c", type, value) for constants.
Instructions:  copy | bin | un | label | goto | iffalse | iftrue | print
`&&` and `||` are lowered with short-circuit jumps so that IR semantics match the interpreter.
"""
from dataclasses import dataclass, field
from app.compiler.ast_nodes import Node, lit_text
from app.compiler.consts import type_of_value


def V(name):
    return ("v", name)


def C(value):
    return ("c", type_of_value(value), value)


def opnd_text(o):
    return o[1] if o[0] == "v" else lit_text(o[2])


@dataclass
class Instr:
    op: str                      # copy | bin | un | label | goto | iffalse | iftrue | print
    dest: str | None = None      # variable/temp written (copy/bin/un) or label name (label/goto/jumps)
    a: tuple | None = None
    b: tuple | None = None
    opr: str | None = None       # operator for bin/un
    args: list | None = None     # print arguments
    line: int | None = None      # originating source line

    def text(self):
        if self.op == "copy":
            return f"{self.dest} = {opnd_text(self.a)}"
        if self.op == "bin":
            return f"{self.dest} = {opnd_text(self.a)} {self.opr} {opnd_text(self.b)}"
        if self.op == "un":
            return f"{self.dest} = {self.opr}{opnd_text(self.a)}"
        if self.op == "label":
            return f"{self.dest}:"
        if self.op == "goto":
            return f"goto {self.dest}"
        if self.op in ("iffalse", "iftrue"):
            return f"{'ifFalse' if self.op == 'iffalse' else 'ifTrue'} {opnd_text(self.a)} goto {self.dest}"
        if self.op == "print":
            return "print " + ", ".join(opnd_text(x) for x in self.args)
        raise ValueError(self.op)

    def reads(self):
        out = [x for x in (self.a, self.b) if x is not None]
        if self.args:
            out += self.args
        return [o[1] for o in out if o[0] == "v"]

    def to_dict(self):
        return {"text": self.text(), "op": self.op, "line": self.line}


@dataclass
class IRProgram:
    instrs: list[Instr] = field(default_factory=list)
    types: dict[str, str] = field(default_factory=dict)  # variable/temporary -> MiniC type

    def lines(self):
        return [i.text() for i in self.instrs]


class Generator:
    def __init__(self, symbols):
        self.p = IRProgram()
        self.nt = self.nl = 0
        self.names: dict[int, str] = {}
        seen: dict[str, int] = {}
        for s in symbols:  # unique IR names for shadowed variables: x, x_1, x_2 ...
            k = seen.get(s.name, 0)
            seen[s.name] = k + 1
            self.names[s.id] = s.name if k == 0 else f"{s.name}_{k}"
            self.p.types[self.names[s.id]] = s.type

    def temp(self, ty):
        self.nt += 1
        name = f"t{self.nt}"
        self.p.types[name] = ty
        return name

    def label(self):
        self.nl += 1
        return f"L{self.nl}"

    def emit(self, op, line=None, **kw):
        self.p.instrs.append(Instr(op, line=line, **kw))

    def expr(self, e: Node, dest=None):
        k = e.kind
        if k == "Literal":
            return C(e.value)
        if k == "Var":
            return V(self.names[e.attrs["sym"]])
        ty = e.attrs.get("type", "int")
        if k == "Unary":
            a = self.expr(e.operand)
            d = dest or self.temp(ty)
            self.emit("un", e.line, dest=d, a=a, opr=e.op)
            return V(d)
        if e.op in ("&&", "||"):
            t = self.temp("bool")
            self.assign_into(t, e.left, e.line)
            end = self.label()
            self.emit("iffalse" if e.op == "&&" else "iftrue", e.line, dest=end, a=V(t))
            self.assign_into(t, e.right, e.line)
            self.emit("label", e.line, dest=end)
            return V(t)
        a, b = self.expr(e.left), self.expr(e.right)
        d = dest or self.temp(ty)
        self.emit("bin", e.line, dest=d, a=a, b=b, opr=e.op)
        return V(d)

    def assign_into(self, name, e, line):
        if e.kind in ("Unary", "Binary") and not (e.kind == "Binary" and e.op in ("&&", "||")):
            self.expr(e, dest=name)
        else:
            self.emit("copy", line, dest=name, a=self.expr(e))

    def stmt(self, n: Node):
        k = n.kind
        if k == "VarDecl":
            if n.init is not None:
                self.assign_into(self.names[n.attrs["sym"]], n.init, n.line)
        elif k == "Assign":
            self.assign_into(self.names[n.attrs["sym"]], n.expr, n.line)
        elif k == "Print":
            self.emit("print", n.line, args=[self.expr(a) for a in n.args])
        elif k == "Block":
            for s in n.stmts:
                self.stmt(s)
        elif k == "If":
            c = self.expr(n.cond)
            else_l = self.label()
            self.emit("iffalse", n.line, dest=else_l, a=c)
            self.stmt(n.then)
            if n.els is not None:
                end = self.label()
                self.emit("goto", n.line, dest=end)
                self.emit("label", dest=else_l)
                self.stmt(n.els)
                self.emit("label", dest=end)
            else:
                self.emit("label", dest=else_l)
        elif k == "While":
            top, end = self.label(), self.label()
            self.emit("label", dest=top)
            self.emit("iffalse", n.line, dest=end, a=self.expr(n.cond))
            self.stmt(n.body)
            self.emit("goto", n.line, dest=top)
            self.emit("label", dest=end)
        elif k == "For":
            if n.init is not None:
                self.stmt(n.init)
            top, end = self.label(), self.label()
            self.emit("label", dest=top)
            if n.cond is not None:
                self.emit("iffalse", n.line, dest=end, a=self.expr(n.cond))
            self.stmt(n.body)
            if n.update is not None:
                self.stmt(n.update)
            self.emit("goto", n.line, dest=top)
            self.emit("label", dest=end)


def generate_ir(program: Node, symbols) -> IRProgram:
    g = Generator(symbols)
    for s in program.body:
        g.stmt(s)
    return g.p
