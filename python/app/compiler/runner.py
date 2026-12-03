"""Worker entry point: executes a MiniC program read from stdin. Launched in a sandboxed subprocess by the executor."""
import sys
from app.compiler.parser import parse
from app.compiler.semantic import analyze
from app.compiler.interpreter import Interpreter, MiniRuntimeError


def main():
    source = sys.stdin.read()
    tree, _, lex_errors, syn_errors = parse(source)
    errs = [("Lexical", e) for e in lex_errors] + [("Syntax", e) for e in syn_errors]
    if tree is not None:
        symbols, diags = analyze(tree)
        errs += [("Semantic", d) for d in diags if d["severity"] == "error"]
    for kind, e in errs:
        sys.stderr.write(f"{kind} error at {e['line']}:{e['column']}: {e['message']}\n")
    if errs:
        sys.exit(2)
    try:
        Interpreter(tree, symbols, sys.stdout.write).run()
    except MiniRuntimeError as e:
        sys.stdout.flush()
        sys.stderr.write(f"Runtime error at line {e.line}: {e.msg}\n")
        sys.exit(1)
    sys.stdout.flush()


if __name__ == "__main__":
    main()
