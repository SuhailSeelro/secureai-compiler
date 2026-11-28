import pytest
from app.compiler.parser import parse
from app.compiler.semantic import analyze
from app.compiler.ir import generate_ir
from app.compiler.ast_nodes import to_source
from app.compiler.interpreter import Interpreter, MiniRuntimeError
from app.optimizer.source_opt import optimize_source
from app.optimizer.ir_opt import optimize_ir


def build(src):
    tree, _, le, se = parse(src)
    assert tree is not None, (le, se)
    syms, diags = analyze(tree)
    assert not [d for d in diags if d["severity"] == "error"], diags
    return tree, syms


def run(tree, syms, steps=200_000):
    out = []
    try:
        Interpreter(tree, syms, out.append, steps).run()
    except MiniRuntimeError as e:
        out.append("ERR:" + e.msg)
    return "".join(out)


def opt(src):
    tree, syms = build(src)
    new, changes = optimize_source(tree, syms)
    return tree, new, syms, changes


def techniques(changes):
    return {c["technique"] for c in changes}


def test_constant_folding():
    _, new, _, ch = opt("print(2 * 3 + 4, 10 / 4, 7 % 3, 1.5 + 1, \"a\" + \"b\", 3 < 4);")
    assert to_source(new).strip() == 'print(10, 2, 1, 2.5, "ab", true);'
    assert "Constant folding" in techniques(ch)


def test_constant_propagation_then_dead_variable_removal():
    _, new, _, ch = opt("int a = 5;\nint b = a * 2;\nprint(b);")
    assert to_source(new).strip() == "print(10);"
    assert {"Constant propagation", "Constant folding", "Dead code elimination"} <= techniques(ch)


def test_propagation_not_applied_to_loop_modified_variable():
    tree, new, syms, _ = opt("int s = 0;\nfor (int i = 0; i < 4; i++) { s = s + i; }\nprint(s);")
    assert "s = s + i" in to_source(new) and run(new, syms) == "6\n"


def test_propagation_through_branches_merges_conservatively():
    tree, new, syms, _ = opt("int x = 1;\nbool c = 3 > 2;\nif (c) { x = 2; }\nprint(x);")
    assert run(tree, syms) == run(new, syms) == "2\n"
    tree, new, syms, _ = opt("int n = 0;\nint k = 7;\nif (k > n) { n = 1; } else { n = 2; }\nprint(n);")
    assert run(tree, syms) == run(new, syms)


def test_algebraic_simplification():
    _, new, _, ch = opt("int x = 0;\nfor (int i = 0; i < 3; i++) { x = x + i * 1 + 0; }\nint y = x - x;\nprint(x, y, x * 1);")
    src = to_source(new)
    assert "* 1" not in src and "+ 0" not in src and "x - x" not in src
    assert "Algebraic simplification" in techniques(ch)


def test_algebra_respects_types():
    # int * 1.0 must stay float; int + 0.0 must not be reduced to int
    tree, new, syms, _ = opt("int n = 0;\nfor (int i = 0; i < 2; i++) { n = n + 1; }\nfloat f = n * 1.0;\nprint(f);")
    assert run(tree, syms) == run(new, syms) == "2.0\n"


def test_unreachable_branch_and_loop_removed():
    _, new, _, ch = opt('bool dbg = false;\nif (dbg) { print("never"); } else { print("always"); }\nwhile (false) { print("x"); }')
    assert to_source(new).strip() == 'print("always");'
    assert "Unreachable code elimination" in techniques(ch)


def test_declaration_inside_taken_branch_keeps_scope():
    tree, new, syms, _ = opt("int a = 1;\nif (true) { int a = 2; print(a); }\nprint(a);")
    again, *_ = parse(to_source(new))  # still valid source
    assert again is not None and run(tree, syms) == run(new, syms) == "2\n1\n"


def test_dead_variable_chain_removed():
    _, new, _, _ = opt("int a = 1;\nint b = a + 1;\nint c = b + 1;\nprint(7);")
    assert to_source(new).strip() == "print(7);"


def test_potentially_trapping_expression_is_not_removed():
    tree, new, syms, _ = opt("int z = 0;\nint unused = 10 / z;\nprint(1);")
    assert run(tree, syms) == run(new, syms) == "ERR:Division by zero" or run(new, syms).endswith("Division by zero")


def test_optimizer_does_not_mutate_input_tree():
    tree, syms = build("int a = 2 + 3;\nprint(a);")
    before = to_source(tree)
    optimize_source(tree, syms)
    assert to_source(tree) == before


@pytest.mark.parametrize("src", [
    "int s = 0; int n = 3; for (int i = 1; i <= 5; i++) { int p = i * n + i; int q = i * n + i; s = s + p + q; n = n + 2; } print(s, n);",
    "int a = 7; float f = a / 2; float g = a / 2.0; print(a / 2, a % 3, -a % 3, f, g, a / -2);",
    'string s = "x"; for (int i = 0; i < 3; i++) { s = s + "y"; } print(s, s == "xyyy");',
    "int x = 5; bool b = x > 3 && x < 10 || false; if (!b) print(\"no\"); else print(\"yes\", b); int i = 0; while (i < 3) i++; print(i);",
    "int d = 0; print(1); print(10 / d);",
    "int big = 2147483647; print(big + 1);",
    "int i = 0; while (true) { i++; }",
    "float f = 1; int k = 2; f += k * 0.5; print(f, f * 2);",
    "int a = 3; int b = 4; bool c = a < b; bool d = !c; print(c, d, c && !d, c || d);",
])
def test_optimized_program_behaves_identically(src):
    tree, syms = build(src)
    new, _ = optimize_source(tree, syms)
    assert run(tree, syms) == run(new, syms)


# ---- IR level
def ir_of(src):
    tree, syms = build(src)
    return generate_ir(tree, syms)


def test_ir_constant_propagation_and_folding():
    new, ch = optimize_ir(ir_of("int a = 2; int b = a * 3 + 1; print(b);"))
    assert new.lines() == ["print 7"]
    assert {"Constant propagation", "Constant folding", "Dead code elimination"} <= techniques(ch)


def test_ir_cse():
    prog = ir_of("int n = 0; int s = 0;\nfor (int i = 1; i < 6; i++) { int p = i * n + i; int q = i * n + i; s = s + p + q; n = n + 2; }\nprint(s);")
    new, ch = optimize_ir(prog)
    cse = [c for c in ch if c["technique"] == "Common subexpression elimination"]
    assert cse and cse[0]["after"].endswith("= t2")
    assert len(new.instrs) < len(prog.instrs) or any("t3 = t2" == l for l in new.lines())


def test_ir_cse_invalidated_when_operand_changes():
    prog = ir_of("int a = 0;\nfor (int i = 1; i < 4; i++) { int x = a * i; a = a + 1; int y = a * i; print(x, y); }")
    _, ch = optimize_ir(prog)
    assert "Common subexpression elimination" not in techniques(ch)


def test_ir_branch_folding_and_unreachable():
    new, ch = optimize_ir(ir_of('bool d = false;\nif (d) { print("never"); }\nprint("end");'))
    assert new.lines() == ['print "end"']
    assert {"Branch folding", "Unreachable code elimination"} <= techniques(ch)


def test_ir_algebra_typed():
    new, ch = optimize_ir(ir_of("int a = 0;\nfor (int i = 0; i < 2; i++) { a = i + 0; print(a * 1); }"))
    assert "Algebraic simplification" in techniques(ch)
