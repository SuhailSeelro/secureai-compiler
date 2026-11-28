"""Compile-time constant evaluation shared by the semantic analyser and the optimisers.
Integer semantics follow C: 32-bit signed, division truncates toward zero. Anything that would overflow,
divide by zero or is otherwise unsafe is simply *not folded* (returns NOT_CONST)."""

INT_MIN, INT_MAX = -(2 ** 31), 2 ** 31 - 1


class _NotConst:
    def __repr__(self):
        return "NOT_CONST"


NOT_CONST = _NotConst()


def type_of_value(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    return "string"


def fold_unary(op, v):
    if op == "-" and isinstance(v, (int, float)) and not isinstance(v, bool):
        r = -v
        return r if not isinstance(r, int) or INT_MIN <= r <= INT_MAX else NOT_CONST
    if op == "!" and isinstance(v, bool):
        return not v
    return NOT_CONST


def fold_binary(op, a, b):
    ta, tb = type_of_value(a), type_of_value(b)
    num = {"int", "float"}
    try:
        if op in ("&&", "||"):
            if ta == tb == "bool":
                return (a and b) if op == "&&" else (a or b)
            return NOT_CONST
        if op in ("==", "!="):
            if (ta in num and tb in num) or ta == tb:
                return (a == b) if op == "==" else (a != b)
            return NOT_CONST
        if op in ("<", "<=", ">", ">="):
            if ta in num and tb in num:
                return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
            return NOT_CONST
        if op == "+" and ta == tb == "string":
            return a + b
        if ta not in num or tb not in num:
            return NOT_CONST
        both_int = ta == tb == "int"
        if op == "+":
            r = a + b
        elif op == "-":
            r = a - b
        elif op == "*":
            r = a * b
        elif op == "/":
            if b == 0:
                return NOT_CONST
            if both_int:
                q = abs(a) // abs(b)
                r = q if (a >= 0) == (b >= 0) else -q
            else:
                r = a / b
        elif op == "%":
            if not both_int or b == 0:
                return NOT_CONST
            q = abs(a) // abs(b)
            q = q if (a >= 0) == (b >= 0) else -q
            r = a - b * q
        else:
            return NOT_CONST
        if isinstance(r, int) and not (INT_MIN <= r <= INT_MAX):
            return NOT_CONST
        if isinstance(r, float) and (r != r or r in (float("inf"), float("-inf"))):
            return NOT_CONST
        return r
    except (OverflowError, ZeroDivisionError):
        return NOT_CONST


def const_eval(node):
    """Evaluate an expression Node made only of literals; NOT_CONST otherwise."""
    if node.kind == "Literal":
        return node.value
    if node.kind == "Unary":
        v = const_eval(node.operand)
        return NOT_CONST if v is NOT_CONST else fold_unary(node.op, v)
    if node.kind == "Binary":
        a = const_eval(node.left)
        if a is NOT_CONST:
            return NOT_CONST
        b = const_eval(node.right)
        return NOT_CONST if b is NOT_CONST else fold_binary(node.op, a, b)
    return NOT_CONST
