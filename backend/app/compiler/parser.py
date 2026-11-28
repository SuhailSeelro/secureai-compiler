"""Recursive-descent parser for MiniC (an educational C-like subset) producing an AST.

Grammar (EBNF):
  program   := statement* EOF
  statement := decl ';' | assign ';' | 'print' '(' expr {',' expr} ')' ';'
             | 'if' '(' expr ')' body ['else' (if-stmt | body)]
             | 'while' '(' expr ')' body
             | 'for' '(' [decl | assign] ';' [expr] ';' [assign] ')' body
             | block
  decl      := ('int'|'float'|'bool'|'string') IDENT ['=' expr]
  assign    := IDENT ('='|'+='|'-='|'*='|'/='|'%=') expr | IDENT ('++'|'--')
  body      := block | statement
  block     := '{' statement* '}'
  expr      := or ; or := and {'||' and} ; and := eq {'&&' eq} ; eq := rel {('=='|'!=') rel}
  rel       := add {('<'|'<='|'>'|'>=') add} ; add := mul {('+'|'-') mul} ; mul := unary {('*'|'/'|'%') unary}
  unary     := ('-'|'!') unary | primary ; primary := INT | FLOAT | STRING | 'true' | 'false' | IDENT | '(' expr ')'

Compound assignments and ++/-- are desugared to `x = x op e` (documented in docs/COMPILER.md).
Not supported (reported as syntax errors): functions, arrays, pointers, structs/classes, switch, do-while,
break/continue/return, multiple declarators per statement, character literals.
"""
from app.compiler.ast_nodes import Node
from app.compiler.lexer import Token, tokenize

TYPES = {"int", "float", "bool", "string"}
STMT_START = TYPES | {"if", "while", "for", "print"}
ASSIGN_OPS = {"=", "+=", "-=", "*=", "/=", "%="}
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", '"': '"'}


class ParseError(Exception):
    def __init__(self, msg, line, col):
        super().__init__(msg)
        self.msg, self.line, self.col = msg, line, col


def unescape(raw: str) -> str:
    body, out, i = raw[1:-1], [], 0
    while i < len(body):
        if body[i] == "\\" and i + 1 < len(body):
            out.append(ESCAPES.get(body[i + 1], body[i + 1]))
            i += 2
        else:
            out.append(body[i])
            i += 1
    return "".join(out)


class Parser:
    def __init__(self, tokens: list[Token]):
        self.toks = [t for t in tokens if t.type != "COMMENT"]
        last = self.toks[-1] if self.toks else Token("EOF", "", 1, 1)
        self.toks.append(Token("EOF", "", last.line, last.column + len(last.value)))
        self.pos = 0
        self.errors: list[dict] = []

    # ---- helpers
    def peek(self, k=0):
        return self.toks[min(self.pos + k, len(self.toks) - 1)]

    def prev(self):
        return self.toks[max(self.pos - 1, 0)]

    def at(self, value):
        t = self.peek()
        return t.value == value and t.type in ("KEYWORD", "OPERATOR", "DELIMITER")

    def eof(self):
        return self.peek().type == "EOF"

    def advance(self):
        t = self.peek()
        if t.type != "EOF":
            self.pos += 1
        return t

    def match(self, *values):
        if any(self.at(v) for v in values):
            return self.advance()
        return None

    def error_here(self, msg):
        t = self.peek()
        return ParseError(msg, t.line, t.column)

    def expect(self, value, what=None):
        if self.at(value):
            return self.advance()
        found = "end of file" if self.eof() else f"'{self.peek().value}'"
        if value in (";", ")") and self.pos > 0:  # report where the missing token should have been
            p = self.prev()
            raise ParseError(f"Expected '{value}'{what or ''} but found {found}", p.line, p.column + len(p.value))
        raise self.error_here(f"Expected '{value}'{what or ''} but found {found}")

    # ---- entry point
    def parse(self) -> Node:
        stmts = []
        while not self.eof():
            if self.at("}"):
                self.errors.append({"line": self.peek().line, "column": self.peek().column, "message": "Unmatched '}'"})
                self.advance()
                continue
            s = self.safe_statement()
            if s is not None:
                stmts.append(s)
        return Node("Program", 1, 1, body=stmts)

    def safe_statement(self):
        start = self.pos
        try:
            return self.statement()
        except RecursionError:
            self.errors.append({"line": self.peek().line, "column": self.peek().column, "message": "Expression or block nested too deeply"})
            self.pos = len(self.toks) - 1
        except ParseError as e:
            self.errors.append({"line": e.line, "column": e.col, "message": e.msg})
            self.synchronize()
            if self.pos == start and not self.eof():
                self.advance()
        return None

    def synchronize(self):
        while not self.eof():
            if self.prev().value == ";" and self.prev().type == "DELIMITER":
                return
            if self.at("}") or (self.peek().type == "KEYWORD" and self.peek().value in STMT_START):
                return
            self.advance()

    # ---- statements
    def statement(self):
        t = self.peek()
        if t.type == "KEYWORD":
            v = t.value
            if v in TYPES:
                n = self.decl()
                self.expect(";")
                return n
            if v == "print":
                return self.print_stmt()
            if v == "if":
                return self.if_stmt()
            if v == "while":
                self.advance()
                self.expect("(")
                cond = self.expr()
                self.expect(")")
                return Node("While", t.line, t.column, cond=cond, body=self.body("while"))
            if v == "for":
                return self.for_stmt()
            raise self.error_here(f"Unexpected keyword '{v}'; expected a statement")
        if t.type == "DELIMITER" and t.value == "{":
            return self.block("block")
        if t.type == "IDENTIFIER":
            n = self.assign()
            self.expect(";")
            return n
        if t.type == "EOF":
            raise self.error_here("Unexpected end of file")
        raise self.error_here(f"Unexpected token '{t.value}'; expected a statement")

    def decl(self):
        ty = self.advance()
        name = self.peek()
        if name.type != "IDENTIFIER":
            raise self.error_here(f"Expected a variable name after '{ty.value}' but found '{name.value}'")
        self.advance()
        init = None
        if self.match("="):
            init = self.expr()
        if self.at(","):
            raise self.error_here("Multiple declarators per statement are not supported in MiniC")
        return Node("VarDecl", ty.line, ty.column, vtype=ty.value, name=name.value, init=init, name_col=name.column)

    def assign(self):
        name = self.advance()
        t = self.peek()
        if t.type == "OPERATOR" and t.value in ("++", "--"):
            self.advance()
            op = t.value[0]
            rhs = Node("Binary", t.line, t.column, op=op, left=Node("Var", name.line, name.column, name=name.value),
                       right=Node("Literal", t.line, t.column, value=1, vtype="int"))
            return Node("Assign", name.line, name.column, name=name.value, expr=rhs)
        if t.type == "OPERATOR" and t.value in ASSIGN_OPS:
            self.advance()
            rhs = self.expr()
            if t.value != "=":
                rhs = Node("Binary", t.line, t.column, op=t.value[0], left=Node("Var", name.line, name.column, name=name.value), right=rhs)
            return Node("Assign", name.line, name.column, name=name.value, expr=rhs)
        found = "end of file" if self.eof() else f"'{t.value}'"
        raise self.error_here(f"Expected an assignment operator after '{name.value}' but found {found}")

    def print_stmt(self):
        t = self.advance()
        self.expect("(")
        args = [self.expr()]
        while self.match(","):
            args.append(self.expr())
        self.expect(")")
        self.expect(";")
        return Node("Print", t.line, t.column, args=args)

    def if_stmt(self):
        t = self.advance()
        self.expect("(")
        cond = self.expr()
        self.expect(")")
        then = self.body("if")
        els = None
        if self.match("else"):
            els = self.if_stmt() if self.at("if") else self.body("else")
        return Node("If", t.line, t.column, cond=cond, then=then, els=els)

    def for_stmt(self):
        t = self.advance()
        self.expect("(")
        init = None
        if not self.at(";"):
            init = self.decl() if (self.peek().type == "KEYWORD" and self.peek().value in TYPES) else self.assign()
        self.expect(";")
        cond = None if self.at(";") else self.expr()
        self.expect(";")
        update = None if self.at(")") else self.assign()
        self.expect(")")
        return Node("For", t.line, t.column, init=init, cond=cond, update=update, body=self.body("for-body"))

    def body(self, label):
        if self.at("{"):
            return self.block(label)
        s = self.statement()  # single statement body is wrapped in an implicit block
        return Node("Block", s.line, s.col, stmts=[s], implicit=True, scope=label)

    def block(self, label):
        open_ = self.expect("{")
        stmts = []
        while not self.at("}") and not self.eof():
            s = self.safe_statement()
            if s is not None:
                stmts.append(s)
        if self.eof():
            raise ParseError("Missing closing '}' for block opened here", open_.line, open_.column)
        self.advance()
        return Node("Block", open_.line, open_.column, stmts=stmts, scope=label)

    # ---- expressions
    def binary_level(self, sub, ops):
        left = sub()
        while self.peek().type == "OPERATOR" and self.peek().value in ops:
            op = self.advance()
            left = Node("Binary", op.line, op.column, op=op.value, left=left, right=sub())
        return left

    def expr(self):
        return self.binary_level(self.and_, {"||"})

    def and_(self):
        return self.binary_level(self.eq, {"&&"})

    def eq(self):
        return self.binary_level(self.rel, {"==", "!="})

    def rel(self):
        return self.binary_level(self.add, {"<", "<=", ">", ">="})

    def add(self):
        return self.binary_level(self.mul, {"+", "-"})

    def mul(self):
        return self.binary_level(self.unary, {"*", "/", "%"})

    def unary(self):
        t = self.peek()
        if t.type == "OPERATOR" and t.value in ("-", "!"):
            self.advance()
            return Node("Unary", t.line, t.column, op=t.value, operand=self.unary())
        return self.primary()

    def primary(self):
        t = self.peek()
        if t.type == "INT_LITERAL":
            self.advance()
            v = t.value.replace("_", "")
            return Node("Literal", t.line, t.column, value=int(v, 16) if v[:2].lower() == "0x" else int(v), vtype="int")
        if t.type == "FLOAT_LITERAL":
            self.advance()
            return Node("Literal", t.line, t.column, value=float(t.value.replace("_", "")), vtype="float")
        if t.type == "STRING_LITERAL":
            self.advance()
            return Node("Literal", t.line, t.column, value=unescape(t.value), vtype="string")
        if t.type == "KEYWORD" and t.value in ("true", "false"):
            self.advance()
            return Node("Literal", t.line, t.column, value=(t.value == "true"), vtype="bool")
        if t.type == "IDENTIFIER":
            self.advance()
            return Node("Var", t.line, t.column, name=t.value)
        if self.match("("):
            e = self.expr()
            self.expect(")")
            return e
        found = "end of file" if self.eof() else f"'{t.value}'"
        raise self.error_here(f"Expected an expression but found {found}")


def parse(source: str):
    """Lex + parse. Returns (ast|None, tokens, lex_errors, syntax_errors)."""
    tokens, lex_errors = tokenize(source, "minic")
    if lex_errors:
        return None, tokens, lex_errors, []
    p = Parser(tokens)
    tree = p.parse()
    return (tree if not p.errors else None), tokens, [], p.errors
