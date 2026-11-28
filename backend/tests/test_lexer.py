from app.compiler.lexer import tokenize


def kinds(src, lang="minic"):
    toks, errs = tokenize(src, lang)
    return [(t.type, t.value) for t in toks], errs


def test_minic_token_classes():
    toks, errs = kinds('int x = 10; // note\nfloat y = 2.5e1; string s = "a\\n"; bool b = true;')
    assert not errs
    types = {t for t, _ in toks}
    assert {"KEYWORD", "IDENTIFIER", "OPERATOR", "INT_LITERAL", "FLOAT_LITERAL", "STRING_LITERAL", "DELIMITER", "COMMENT"} <= types
    assert ("COMMENT", "// note") in toks and ("FLOAT_LITERAL", "2.5e1") in toks


def test_positions():
    toks, _ = tokenize("int a;\n  int b;", "minic")
    b = [t for t in toks if t.value == "b"][0]
    assert (b.line, b.column) == (2, 7)


def test_longest_operator_match():
    toks, _ = kinds("a <= b && c != d += 1")
    ops = [v for t, v in toks if t == "OPERATOR"]
    assert ops == ["<=", "&&", "!=", "+="]


def test_invalid_tokens_reported():
    toks, errs = kinds('int 9a = @; string s = "open')
    msgs = " | ".join(e["message"] for e in errs)
    assert "Malformed numeric literal" in msgs and "Unexpected character" in msgs and "Unterminated string" in msgs
    assert all("line" in e and "column" in e for e in errs)


def test_unterminated_block_comment():
    _, errs = kinds("int a; /* never closed")
    assert errs and "Unterminated block comment" in errs[0]["message"]


def test_cpp_preprocessor_and_keywords():
    toks, errs = kinds('#include <iostream>\nint main() { return 0; }', "cpp")
    assert not errs and toks[0][0] == "PREPROCESSOR"
    assert ("KEYWORD", "return") in toks


def test_java_and_python_keywords():
    assert ("KEYWORD", "class") in kinds("public class A {}", "java")[0]
    toks, errs = kinds('def f(x):\n    return x ** 2  # sq\ns = f"hi {x}"', "python")
    assert not errs and ("OPERATOR", "**") in toks and ("COMMENT", "# sq") in toks and ("STRING_LITERAL", 'f"hi {x}"') in toks


def test_python_triple_quoted_string():
    toks, errs = kinds('x = """a\nb"""\ny = 1', "python")
    assert not errs and [v for t, v in toks if t == "STRING_LITERAL"] == ['"""a\nb"""']
    assert [t for t in tokenize('x = """a\nb"""\ny = 1', "python")[0] if t.value == "y"][0].line == 3
