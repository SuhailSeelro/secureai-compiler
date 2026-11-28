import pytest
from app.compiler.parser import parse
from app.compiler.semantic import analyze
from app.compiler.ir import generate_ir
from app.compiler.ast_nodes import to_source
from app.compiler.pipeline import analyze_source


def front(src):
    tree, _, le, se = parse(src)
    assert tree is not None, (le, se)
    syms, diags = analyze(tree)
    return tree, syms, diags


def errors(diags):
    return [d["message"] for d in diags if d["severity"] == "error"]


def test_parse_print_roundtrip():
    src = 'int x = 2 + 3 * 4;\nif (x > 5 && x < 100) {\n    print("ok", x);\n} else {\n    x = -x;\n}\n'
    tree, *_ = front(src)
    again, *_ = front(to_source(tree))
    assert to_source(again) == to_source(tree)


def test_precedence_and_parentheses():
    tree, *_ = front("int a = (1 + 2) * 3 - 4 / 2;")
    assert to_source(tree).strip() == "int a = (1 + 2) * 3 - 4 / 2;"


def test_syntax_errors_with_position_and_recovery():
    tree, _, _, errs = parse("int a = ;\nint b = (1 + 2\nprint(\"x\");\nint c = 3;")
    assert tree is None and len(errs) >= 2
    assert errs[0]["line"] == 1 and errs[0]["column"] == 9 and "expression" in errs[0]["message"]
    assert all({"line", "column", "message"} <= e.keys() for e in errs)


def test_missing_semicolon_points_at_previous_token():
    _, _, _, errs = parse("int a = 1\nint b = 2;")
    assert errs[0]["line"] == 1 and errs[0]["column"] == 10 and "';'" in errs[0]["message"]


def test_unmatched_brace_and_unsupported_syntax():
    assert "Unmatched" in parse("int a = 1; }")[3][0]["message"]
    assert parse("int f() { return 1; }")[3]  # functions are documented as unsupported


def test_semantic_errors():
    _, _, d = front("int x = y;\nint z = 1;\nint z = 2;\nstring s = 5;\nint q = 4 / 0;\nbool b = 1 && 2;")
    e = " | ".join(errors(d))
    assert "undeclared variable 'y'" in e and "Duplicate declaration of 'z'" in e
    assert "cannot assign 'int' to variable 's'" in e and "Division by zero" in e and "cannot be applied" in e


def test_semantic_warnings_and_info():
    _, _, d = front("int unused = 1;\nint never;\nint a;\nint b = a + 1;\nprint(b);\n{ int b = 2; print(b); }\nfloat f = 1.5;\nint n = f;\nprint(n);")
    msgs = " | ".join(x["message"] for x in d)
    assert "'unused' is assigned but never read" in msgs and "'never' is declared but never used" in msgs
    assert "may be used before it is initialised" in msgs
    assert "shadows" in msgs and "narrowing" in msgs


def test_symbol_table_contents():
    _, syms, _ = front("int a = 2 + 3;\nint b = a * 2;\n{ float c = 1.5; print(c); }\nprint(b);")
    by = {s.name: s for s in syms}
    assert by["a"].type == "int" and by["a"].initial_value == "5" and by["a"].scope == "global" and by["a"].line == 1
    assert by["b"].initial_value is None and by["b"].init_expr == "a * 2"
    assert by["c"].type == "float" and by["c"].scope.startswith("global > block@L3")


def test_scoping_allows_reuse_in_sibling_blocks():
    _, _, d = front("{ int t = 1; print(t); }\n{ int t = 2; print(t); }")
    assert not errors(d)


def test_ir_generation_three_address_code():
    tree, syms, _ = front("int a = 1;\nint b = a * 2 + 3;\nwhile (b < 10) { b = b + 1; }\nprint(b);")
    ir = generate_ir(tree, syms).lines()
    assert ir[0] == "a = 1" and "t1 = a * 2" in ir and "b = t1 + 3" in ir
    assert any(l.startswith("ifFalse") for l in ir) and "goto L1" in ir and ir[-1] == "print b"


def test_ir_short_circuit_and_shadow_names():
    tree, syms, _ = front("int a = 1;\nbool ok = a > 0 && a < 5;\n{ int a = 2; print(a, ok); }")
    ir = generate_ir(tree, syms).lines()
    assert any("ifFalse" in l for l in ir) and "a_1 = 2" in ir


def test_pipeline_stage_gating():
    r = analyze_source("int x = ;", "minic")
    assert [s["status"] for s in r["stages"]] == ["ok", "error", "skipped", "skipped", "skipped"]
    r = analyze_source("int x = y;", "minic")
    assert [s["status"] for s in r["stages"]][2:] == ["error", "skipped", "skipped"]
    r = analyze_source("int x = 1 @ 2;", "minic")
    assert r["stages"][0]["status"] == "error" and r["stages"][1]["status"] == "skipped"
    r = analyze_source("int x = 1; print(x);", "minic")
    assert [s["status"] for s in r["stages"]] == ["ok"] * 5 and r["ast"]["kind"] == "Program"


@pytest.mark.parametrize("lang", ["python", "cpp", "java"])
def test_other_languages_are_honest_about_support(lang):
    r = analyze_source("x", lang)
    assert r["full_pipeline"] is False and r["stages"][0]["status"] == "ok"
    assert all(s["status"] == "unsupported" for s in r["stages"][1:]) and r["notes"]
