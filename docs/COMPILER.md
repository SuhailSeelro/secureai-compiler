# Compiler-construction module (MiniC)

The pipeline is implemented from scratch (no parser generators, no use of Python's `ast`/`tokenize` for MiniC).
Code: `backend/app/compiler/` and `backend/app/optimizer/`.

| Stage | File | Output |
|---|---|---|
| Lexical analysis | `lexer.py` | tokens `(type, value, line, column)`; invalid lexemes reported (malformed numbers, unknown characters, unterminated strings/comments) |
| Syntax analysis | `parser.py` | AST; errors with line/column; panic-mode recovery so several errors are reported at once |
| Semantic analysis | `semantic.py` | symbol table, type inference/checking, diagnostics, annotated AST |
| Intermediate representation | `ir.py` | three-address code with labels and jumps |
| Optimisation | `optimizer/source_opt.py`, `optimizer/ir_opt.py` | optimised source and optimised IR, with a change log |
| Execution | `interpreter.py`, `runner.py` | tree-walking interpreter in a sandboxed worker (step limit against infinite loops) |

Later stages are skipped (and reported as such) when an earlier stage fails. The lexer is shared by Python, C++, Java and MiniC (per-language keyword/operator/comment tables); **only MiniC has the later stages**.

## Language

Types: `int` (32-bit signed), `float`, `bool`, `string`. Statements: declaration, assignment (`= += -= *= /= %=`), `x++`/`x--`, `print(a, b, ...)`, `if/else if/else`, `while`, `for`, blocks with lexical scope.
Operators (low → high precedence): `||`, `&&`, `== !=`, `< <= > >=`, `+ -`, `* / %`, unary `- !`.

```
program   := statement* EOF
statement := decl ';' | assign ';' | print | if | while | for | block
decl      := type IDENT ['=' expr]
assign    := IDENT ('='|'+='|'-='|'*='|'/='|'%=') expr | IDENT ('++'|'--')
print     := 'print' '(' expr {',' expr} ')' ';'
if        := 'if' '(' expr ')' body ['else' (if | body)]
while     := 'while' '(' expr ')' body
for       := 'for' '(' [decl|assign] ';' [expr] ';' [assign] ')' body
```

Compound assignments and `++/--` are **desugared** by the parser to `x = x op e` (the AST and printed source show the desugared form).

**Not supported** (reported as syntax errors, not silently ignored): functions, `return`, arrays, pointers, structs/classes, `switch`, `do-while`, `break/continue`, several declarators in one statement, character literals, user input.

Semantics follow C where relevant: integer `/` truncates toward zero, `%` takes the sign of the dividend, 32-bit overflow and division by zero are **run-time errors** (and are never constant-folded), `int` is implicitly widened to `float`, narrowing float→int is a warning.

## Semantic diagnostics
errors: undeclared variable, duplicate declaration in the same scope, type mismatch, bad operand types, non-bool condition (non-int), division by constant zero, integer literal out of range.
warnings: unused variable ("assigned but never read" / "declared but never used"), possible use before initialisation (textual order, flow-insensitive), narrowing conversion, int used as condition.  info: shadowing.

## Optimisations

| Technique | Level | Notes |
|---|---|---|
| Constant folding | source + IR | well-defined results only; overflow/div-by-zero never folded |
| Constant propagation | source + IR | source level is flow-aware (branches merged, loop-modified variables killed); IR level is per basic block |
| Algebraic simplification | source + IR | `x+0, x*1, x-x, x*0 (int), x&&true, !!x ...`; guarded by types so `int*1.0` stays float; no removal of expressions that could trap |
| Unreachable code | source + IR | constant `if`/`while`/`for` conditions; code after unconditional jumps |
| Dead code elimination | source + IR | never-read variables, dead stores (iterated to a fixed point) |
| Common subexpression elimination | IR | local value numbering, invalidated when operands change |

Safety net: the test-suite runs original and optimised programs through the interpreter and requires identical output, including programs that must fail at run time.
Not implemented: copy propagation, loop optimisations, strength reduction, inlining.
