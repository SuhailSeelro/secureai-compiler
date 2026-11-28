"""Optimiser over three-address code.

Passes (iterated to a fixed point):
  1. block-local constant propagation, constant folding, algebraic simplification, branch folding
  2. block-local common-subexpression elimination (value numbering on (op, a, b))
  3. control-flow clean-up: unreachable code, redundant jumps, unused labels
  4. dead-code elimination (assignments whose target is never read anywhere)
Basic blocks are delimited by labels, which conservatively reset all facts (sound for loops).
"""
from dataclasses import replace
from app.compiler.ir import Instr, IRProgram, C, opnd_text
from app.compiler.consts import fold_binary, fold_unary, NOT_CONST, type_of_value

COMMUTATIVE = {"+", "*", "==", "!=", "&&", "||"}


def coerce_const(ty, c):
    v = c[2]
    if ty == "float" and c[1] == "int":
        return C(float(v))
    return c


class IROptimizer:
    def __init__(self, prog: IRProgram):
        self.types = dict(prog.types)
        self.instrs = [replace(i, args=list(i.args) if i.args else None) for i in prog.instrs]
        self.changes: list[dict] = []

    def rec(self, technique, before, after, why, line=None):
        self.changes.append({"technique": technique, "line": line, "before": before, "after": after, "explanation": why})

    def ty(self, o):
        return o[1] if o[0] == "c" else self.types.get(o[1])

    # ---------------------------------------------------------------- pass 1
    def local_opt(self):
        out, consts, dead = [], {}, False
        for ins in self.instrs:
            if ins.op == "label":
                consts.clear()
                out.append(ins)
                continue
            before = ins.text()

            def sub(o):
                if o is not None and o[0] == "v" and o[1] in consts:
                    return consts[o[1]]
                return o
            if ins.op in ("copy", "bin", "un", "iffalse", "iftrue"):
                na, nb = sub(ins.a), sub(ins.b) if ins.b is not None else None
                if (na, nb) != (ins.a, ins.b):
                    ins = replace(ins, a=na, b=nb)
                    self.rec("Constant propagation", before, ins.text(), "A variable known to hold a constant in this basic block is replaced by that constant.", ins.line)
                    before = ins.text()
            elif ins.op == "print":
                nargs = [sub(a) for a in ins.args]
                if nargs != ins.args:
                    ins = replace(ins, args=nargs)
                    self.rec("Constant propagation", before, ins.text(), "A variable known to hold a constant in this basic block is replaced by that constant.", ins.line)
            # folding / algebra
            if ins.op == "bin":
                if ins.a[0] == "c" and ins.b[0] == "c":
                    v = fold_binary(ins.opr, ins.a[2], ins.b[2])
                    if v is not NOT_CONST:
                        ins = replace(ins, op="copy", a=coerce_const(self.types.get(ins.dest), C(v)), b=None, opr=None)
                        self.rec("Constant folding", before, ins.text(), "Both operands are constants, so the operation is computed at compile time.", ins.line)
                else:
                    alg = self.algebra(ins)
                    if alg is not None:
                        self.rec("Algebraic simplification", before, alg.text(), alg_reason(ins), ins.line)
                        ins = alg
            elif ins.op == "un" and ins.a[0] == "c":
                v = fold_unary(ins.opr, ins.a[2])
                if v is not NOT_CONST:
                    ins = replace(ins, op="copy", a=coerce_const(self.types.get(ins.dest), C(v)), opr=None)
                    self.rec("Constant folding", before, ins.text(), "The operand is a constant, so the operation is computed at compile time.", ins.line)
            elif ins.op in ("iffalse", "iftrue") and ins.a[0] == "c" and isinstance(ins.a[2], bool):
                taken = (ins.a[2] is False) == (ins.op == "iffalse")
                if taken:
                    ins2 = Instr("goto", dest=ins.dest, line=ins.line)
                    self.rec("Branch folding", before, ins2.text(), "The branch condition is constant and the jump is always taken.", ins.line)
                    ins = ins2
                else:
                    self.rec("Branch folding", before, "(removed)", "The branch condition is constant and the jump is never taken.", ins.line)
                    continue
            # update facts
            if ins.op in ("copy", "bin", "un"):
                if ins.op == "copy" and ins.a[0] == "c":
                    consts[ins.dest] = ins.a
                else:
                    consts.pop(ins.dest, None)
            out.append(ins)
        self.instrs = out

    def algebra(self, ins):
        a, b, op = ins.a, ins.b, ins.opr
        rt = self.types.get(ins.dest)
        isc = lambda o, v: o[0] == "c" and o[1] in ("int", "float") and o[2] == v  # noqa: E731
        keep = lambda o: self.ty(o) == rt  # noqa: E731
        cp = lambda o: replace(ins, op="copy", a=o, b=None, opr=None)  # noqa: E731
        zero = lambda: replace(ins, op="copy", a=C(0), b=None, opr=None)  # noqa: E731
        if op == "+":
            if isc(b, 0) and keep(a):
                return cp(a)
            if isc(a, 0) and keep(b):
                return cp(b)
        elif op == "-":
            if isc(b, 0) and keep(a):
                return cp(a)
            if a[0] == "v" and a == b and rt == "int":
                return zero()
        elif op == "*":
            if isc(b, 1) and keep(a):
                return cp(a)
            if isc(a, 1) and keep(b):
                return cp(b)
            if rt == "int" and ((isc(b, 0) and b[1] == "int") or (isc(a, 0) and a[1] == "int")):
                return zero()
        elif op == "/" and isc(b, 1) and keep(a):
            return cp(a)
        return None

    # ---------------------------------------------------------------- pass 2
    def cse(self):
        out, avail = [], {}

        def kill(name):
            for key in [k for k, holder in avail.items() if holder == name or any(o == ("v", name) for o in k[1:] if isinstance(o, tuple))]:
                del avail[key]

        for ins in self.instrs:
            if ins.op == "label":
                avail.clear()
            elif ins.op in ("bin", "un"):
                a, b = ins.a, ins.b
                if ins.op == "bin" and ins.opr in COMMUTATIVE and repr(a) > repr(b):
                    a, b = b, a
                key = (ins.opr, a, b)
                holder = avail.get(key)
                if holder is not None and holder != ins.dest:
                    new = replace(ins, op="copy", a=("v", holder), b=None, opr=None)
                    self.rec("Common subexpression elimination", ins.text(), new.text(),
                             f"The same expression was already computed into '{holder}' in this basic block and its operands have not changed.", ins.line)
                    kill(ins.dest)
                    out.append(new)
                    continue
                kill(ins.dest)
                if all(o != ("v", ins.dest) for o in (ins.a, ins.b)):
                    avail[key] = ins.dest
            elif ins.op == "copy":
                kill(ins.dest)
            out.append(ins)
        self.instrs = out

    # ---------------------------------------------------------------- pass 3
    def cleanup_flow(self):
        out, unreachable = [], False
        for ins in self.instrs:
            if ins.op == "label":
                unreachable = False
            elif unreachable:
                self.rec("Unreachable code elimination", ins.text(), "(removed)", "No path of control reaches this instruction (it follows an unconditional jump with no label in between).", ins.line)
                continue
            if ins.op == "goto":
                unreachable = True
            out.append(ins)
        res = []
        for idx, ins in enumerate(out):
            if ins.op == "goto":
                j = idx + 1
                while j < len(out) and out[j].op == "label":
                    if out[j].dest == ins.dest:
                        self.rec("Redundant jump elimination", ins.text(), "(removed)", "The jump targets the very next instruction.", ins.line)
                        break
                    j += 1
                else:
                    res.append(ins)
                    continue
                continue
            res.append(ins)
        targets = {i.dest for i in res if i.op in ("goto", "iffalse", "iftrue")}
        self.instrs = [i for i in res if not (i.op == "label" and i.dest not in targets)]

    # ---------------------------------------------------------------- pass 4
    def dce(self):
        while True:
            used = {n for i in self.instrs for n in i.reads()}
            keep = []
            for ins in self.instrs:
                if ins.op in ("copy", "bin", "un") and ins.dest not in used:
                    self.rec("Dead code elimination", ins.text(), "(removed)", f"'{ins.dest}' is never read, so the assignment has no effect.", ins.line)
                    continue
                keep.append(ins)
            if len(keep) == len(self.instrs):
                break
            self.instrs = keep

    def run(self, max_rounds=10):
        for _ in range(max_rounds):
            n = len(self.changes)
            self.local_opt()
            self.cse()
            self.cleanup_flow()
            self.dce()
            if len(self.changes) == n:
                break
        return IRProgram(self.instrs, self.types), self.changes


def alg_reason(ins):
    return {"+": "Adding zero does not change a value.", "-": "Subtracting zero (or a value from itself) has a known result.",
            "*": "Multiplying by one (or an int by zero) has a known result.", "/": "Dividing by one does not change a value."}.get(ins.opr, "Identity simplification.")


def optimize_ir(prog: IRProgram):
    return IROptimizer(prog).run()
