"""AST node type, JSON serialisation and the source pretty-printer for the MiniC pipeline language."""
import copy

PREC = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, "<=": 4, ">": 4, ">=": 4, "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}
UNARY_PREC = 7


class Node:
    """Generic AST node. `f` holds fields (child Nodes, lists of Nodes, scalars). `attrs` holds analysis annotations
    (resolved symbol id, inferred type, scope label)."""
    __slots__ = ("kind", "line", "col", "f", "attrs")

    def __init__(self, kind, line, col, **fields):
        self.kind, self.line, self.col, self.f, self.attrs = kind, line, col, fields, {}

    def __getattr__(self, name):  # convenient field access: node.left
        try:
            return object.__getattribute__(self, "f")[name]
        except KeyError:
            raise AttributeError(name)

    def clone(self):
        return copy.deepcopy(self)

    def children(self):
        for k, v in self.f.items():
            if isinstance(v, Node):
                yield k, v
            elif isinstance(v, list):
                for i, x in enumerate(v):
                    yield f"{k}[{i}]", x

    def count(self):
        return 1 + sum(c.count() for _, c in self.children())


def to_dict(n: Node) -> dict:
    attrs = {k: v for k, v in n.f.items() if not isinstance(v, (Node, list)) and v is not None}
    for k in ("type", "sym"):
        if k in n.attrs:
            attrs["resolved_" + k if k == "sym" else k] = n.attrs[k]
    return {"kind": n.kind, "line": n.line, "column": n.col, "attrs": attrs,
            "children": [{"label": lbl, "node": to_dict(c)} for lbl, c in n.children()]}


def lit_text(value, vtype=None):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        r = repr(value)
        return r if any(ch in r for ch in ".en") else r + ".0"
    esc = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r")
    return f'"{esc}"'


def expr_text(n: Node, parent_prec=0, right=False) -> str:
    k = n.kind
    if k == "Literal":
        return lit_text(n.value)
    if k == "Var":
        return n.name
    if k == "Unary":
        return n.op + expr_text(n.operand, UNARY_PREC)
    if k == "Binary":
        p = PREC[n.op]
        s = f"{expr_text(n.left, p)} {n.op} {expr_text(n.right, p, True)}"
        return f"({s})" if (p < parent_prec or (right and p == parent_prec)) else s
    raise ValueError(k)


def to_source(n: Node, indent=0) -> str:
    return "\n".join(_stmt_lines(n, indent)) + ("\n" if n.kind == "Program" else "")


def _simple(n: Node) -> str:
    if n.kind == "VarDecl":
        return f"{n.vtype} {n.name}" + (f" = {expr_text(n.init)}" if n.init is not None else "")
    if n.kind == "Assign":
        return f"{n.name} = {expr_text(n.expr)}"
    raise ValueError(n.kind)


def _stmt_lines(n: Node, ind: int) -> list[str]:
    pad = "    " * ind
    k = n.kind
    if k == "Program":
        out = []
        for s in n.body:
            out += _stmt_lines(s, 0)
        return out
    if k in ("VarDecl", "Assign"):
        return [pad + _simple(n) + ";"]
    if k == "Print":
        return [pad + "print(" + ", ".join(expr_text(a) for a in n.args) + ");"]
    if k == "Block":
        out = [pad + "{"]
        for s in n.stmts:
            out += _stmt_lines(s, ind + 1)
        return out + [pad + "}"]
    if k == "If":
        out = _head(pad, f"if ({expr_text(n.cond)})", n.then, ind)
        e = n.els
        while e is not None:
            if e.kind == "If":
                out[-1] += f" else if ({expr_text(e.cond)}) {{"
                for s in e.then.stmts:
                    out += _stmt_lines(s, ind + 1)
                out.append(pad + "}")
                e = e.els
            else:
                out[-1] += " else {"
                for s in e.stmts:
                    out += _stmt_lines(s, ind + 1)
                out.append(pad + "}")
                e = None
        return out
    if k == "While":
        return _head(pad, f"while ({expr_text(n.cond)})", n.body, ind)
    if k == "For":
        init = _simple(n.init) if n.init is not None else ""
        cond = expr_text(n.cond) if n.cond is not None else ""
        upd = _simple(n.update) if n.update is not None else ""
        return _head(pad, f"for ({init}; {cond}; {upd})", n.body, ind)
    raise ValueError(k)


def _head(pad, head, block, ind):
    out = [pad + head + " {"]
    for s in block.stmts:
        out += _stmt_lines(s, ind + 1)
    out.append(pad + "}")
    return out
