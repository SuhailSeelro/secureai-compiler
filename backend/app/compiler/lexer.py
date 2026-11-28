"""Hand-written lexical analyser (scanner).

One scanner drives all supported languages; per-language configuration supplies the keyword set,
comment syntax and extra operators. Token classes:
KEYWORD, IDENTIFIER, OPERATOR, INT_LITERAL, FLOAT_LITERAL, STRING_LITERAL, CHAR_LITERAL,
DELIMITER, COMMENT, PREPROCESSOR, INVALID.

Python note: INDENT/DEDENT/NEWLINE tokens are not produced (indentation-sensitive tokenising is out of scope);
the scanner still classifies every other lexeme.
"""
from dataclasses import dataclass, asdict

C_OPS = ["<<=", ">>=", "...", "->", "++", "--", "+=", "-=", "*=", "/=", "%=", "==", "!=", "<=", ">=", "&&", "||",
         "<<", ">>", "&=", "|=", "^=", "::", "+", "-", "*", "/", "%", "=", "<", ">", "!", "&", "|", "^", "~", "?", ":"]
PY_OPS = ["**=", "//=", ">>=", "<<=", "->", ":=", "**", "//", "+=", "-=", "*=", "/=", "%=", "==", "!=", "<=", ">=",
          "<<", ">>", "&=", "|=", "^=", "+", "-", "*", "/", "%", "=", "<", ">", "&", "|", "^", "~", "@", ":"]
DELIMS = set("(){}[];,.")

LANGS = {
    "minic": dict(
        keywords={"int", "float", "bool", "string", "if", "else", "while", "for", "print", "true", "false"},
        ops=["&&", "||", "==", "!=", "<=", ">=", "+=", "-=", "*=", "/=", "%=", "++", "--",
             "+", "-", "*", "/", "%", "=", "<", ">", "!"],
        line_comment="//", block=("/*", "*/"), preproc=False, str_prefixes=""),
    "cpp": dict(
        keywords={"alignas", "alignof", "auto", "bool", "break", "case", "catch", "char", "class", "const", "constexpr",
                  "continue", "decltype", "default", "delete", "do", "double", "else", "enum", "explicit", "extern",
                  "false", "float", "for", "friend", "goto", "if", "inline", "int", "long", "namespace", "new",
                  "noexcept", "nullptr", "operator", "private", "protected", "public", "return", "short", "signed",
                  "sizeof", "static", "struct", "switch", "template", "this", "throw", "true", "try", "typedef",
                  "typename", "union", "unsigned", "using", "virtual", "void", "volatile", "while"},
        ops=C_OPS, line_comment="//", block=("/*", "*/"), preproc=True, str_prefixes="LuUR"),
    "java": dict(
        keywords={"abstract", "assert", "boolean", "break", "byte", "case", "catch", "char", "class", "const",
                  "continue", "default", "do", "double", "else", "enum", "extends", "final", "finally", "float", "for",
                  "goto", "if", "implements", "import", "instanceof", "int", "interface", "long", "native", "new",
                  "package", "private", "protected", "public", "return", "short", "static", "strictfp", "super",
                  "switch", "synchronized", "this", "throw", "throws", "transient", "try", "void", "volatile",
                  "while", "true", "false", "null", "var", "record"},
        ops=C_OPS + ["@", ">>>", ">>>="], line_comment="//", block=("/*", "*/"), preproc=False, str_prefixes=""),
    "python": dict(
        keywords={"False", "None", "True", "and", "as", "assert", "async", "await", "break", "class", "continue",
                  "def", "del", "elif", "else", "except", "finally", "for", "from", "global", "if", "import", "in",
                  "is", "lambda", "nonlocal", "not", "or", "pass", "raise", "return", "try", "while", "with", "yield",
                  "match", "case"},
        ops=PY_OPS, line_comment="#", block=None, preproc=False, str_prefixes="rbfuRBFU"),
}


@dataclass
class Token:
    type: str
    value: str
    line: int
    column: int

    def to_dict(self):
        return asdict(self)


def tokenize(source: str, language: str = "minic"):
    """Return (tokens, errors). Comments are kept as COMMENT tokens; invalid lexemes as INVALID + an error entry."""
    cfg = LANGS.get(language)
    if cfg is None:
        raise ValueError(f"Unsupported language for lexical analysis: {language}")
    ops = sorted(set(cfg["ops"]), key=len, reverse=True)
    toks: list[Token] = []
    errors: list[dict] = []
    i, n, line, col = 0, len(source), 1, 1

    def adv(count=1):
        nonlocal i, line, col
        for _ in range(count):
            if i < n and source[i] == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

    def emit(tp, start, sl, sc, msg=None):
        toks.append(Token(tp, source[start:i], sl, sc))
        if tp == "INVALID":
            errors.append({"line": sl, "column": sc, "message": msg or f"Invalid token '{source[start:i]}'"})

    at_line_start = True
    while i < n:
        c = source[i]
        if c in " \t\r\n":
            if c == "\n":
                at_line_start = True
            adv()
            continue
        sl, sc, start = line, col, i
        # comments
        if cfg["line_comment"] and source.startswith(cfg["line_comment"], i):
            while i < n and source[i] != "\n":
                adv()
            emit("COMMENT", start, sl, sc)
            continue
        if cfg["block"] and source.startswith(cfg["block"][0], i):
            adv(2)
            closed = False
            while i < n:
                if source.startswith(cfg["block"][1], i):
                    adv(2)
                    closed = True
                    break
                adv()
            emit("COMMENT" if closed else "INVALID", start, sl, sc, None if closed else "Unterminated block comment")
            continue
        # C/C++ preprocessor directive
        if cfg["preproc"] and c == "#" and at_line_start:
            while i < n and source[i] != "\n":
                adv()
            emit("PREPROCESSOR", start, sl, sc)
            continue
        at_line_start = False
        # identifiers / keywords / prefixed strings
        if c.isalpha() or c == "_":
            j = i
            while j < n and (source[j].isalnum() or source[j] == "_"):
                j += 1
            word = source[i:j]
            if j < n and source[j] in "\"'" and word and all(ch in cfg["str_prefixes"] for ch in word) and len(word) <= 2:
                adv(len(word))
                lex_string(source, i, n, adv, emit, start, sl, sc, cfg, language, lambda: i)
                continue
            adv(j - i)
            emit("KEYWORD" if word in cfg["keywords"] else "IDENTIFIER", start, sl, sc)
            continue
        # numbers
        if c.isdigit() or (c == "." and i + 1 < n and source[i + 1].isdigit()):
            j = i
            is_float = False
            if c == "0" and j + 1 < n and source[j + 1] in "xX":
                j += 2
                while j < n and (source[j] in "0123456789abcdefABCDEF" or source[j] == "_"):
                    j += 1
            else:
                while j < n and (source[j].isdigit() or source[j] == "_"):
                    j += 1
                if j < n and source[j] == "." and (j + 1 >= n or source[j + 1] != "."):
                    is_float = True
                    j += 1
                    while j < n and source[j].isdigit():
                        j += 1
                if j < n and source[j] in "eE":
                    k = j + 1
                    if k < n and source[k] in "+-":
                        k += 1
                    if k < n and source[k].isdigit():
                        is_float = True
                        j = k
                        while j < n and source[j].isdigit():
                            j += 1
            if language in ("cpp", "java"):
                while j < n and source[j] in "uUlLfFdD":
                    j += 1
            if j < n and (source[j].isalpha() or source[j] == "_"):
                while j < n and (source[j].isalnum() or source[j] == "_"):
                    j += 1
                adv(j - i)
                emit("INVALID", start, sl, sc, f"Malformed numeric literal '{source[start:i]}'")
                continue
            adv(j - i)
            emit("FLOAT_LITERAL" if is_float else "INT_LITERAL", start, sl, sc)
            continue
        # strings / chars
        if c in "\"'":
            if language == "minic" and c == "'":
                adv()
                emit("INVALID", start, sl, sc, "MiniC has no character literals; use a string")
                continue
            lex_string(source, i, n, adv, emit, start, sl, sc, cfg, language, lambda: i)
            continue
        # operators / delimiters
        matched = next((op for op in ops if source.startswith(op, i)), None)
        if matched:
            adv(len(matched))
            emit("OPERATOR", start, sl, sc)
            continue
        if c in DELIMS:
            adv()
            emit("DELIMITER", start, sl, sc)
            continue
        adv()
        emit("INVALID", start, sl, sc, f"Unexpected character {c!r}")
    return toks, errors


def lex_string(source, i, n, adv, emit, start, sl, sc, cfg, language, _pos):
    """Scan a string/char literal beginning at the opening quote (source[i])."""
    # NOTE: i is read via closure in the caller; we re-derive position from `start`/adv state using adv().
    quote = source[_pos()]
    triple = language in ("python", "java") and source.startswith(quote * 3, _pos())
    if triple:
        adv(3)
        end = quote * 3
        while _pos() < n:
            if source[_pos()] == "\\":
                adv(2)
                continue
            if source.startswith(end, _pos()):
                adv(3)
                emit("STRING_LITERAL", start, sl, sc)
                return
            adv()
        emit("INVALID", start, sl, sc, "Unterminated triple-quoted string")
        return
    adv()
    while _pos() < n:
        ch = source[_pos()]
        if ch == "\\":
            adv(2)
            continue
        if ch == "\n":
            break
        if ch == quote:
            adv()
            emit("CHAR_LITERAL" if (quote == "'" and language in ("cpp", "java")) else "STRING_LITERAL", start, sl, sc)
            return
        adv()
    emit("INVALID", start, sl, sc, "Unterminated string literal")
