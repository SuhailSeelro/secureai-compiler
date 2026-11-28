"""Orchestrates the compiler-construction pipeline and returns a JSON-friendly report.

Stages: lexical -> syntax -> semantic (+symbol table) -> intermediate representation -> optimisation.
Full pipeline support: MiniC (educational C-like subset, see docs/COMPILER.md).
Python / C++ / Java: lexical analysis only; the other stages are reported as 'unsupported' (no pretending).
"""
from app.compiler.lexer import tokenize, LANGS
from app.compiler.parser import Parser
from app.compiler.semantic import analyze
from app.compiler.ir import generate_ir
from app.compiler.ast_nodes import to_dict, to_source
from app.optimizer.source_opt import optimize_source
from app.optimizer.ir_opt import optimize_ir

STAGES = [("lexical", "Lexical Analysis"), ("syntax", "Syntax Analysis (AST)"), ("semantic", "Semantic Analysis"),
          ("ir", "Intermediate Representation"), ("optimize", "Optimisation")]
UNSUPPORTED_NOTE = ("The full compiler pipeline (parser, semantic analysis, IR, optimiser) is implemented for the MiniC subset only. "
                    "For {lang}, only lexical analysis is available.")


def _stage(sid, name, status, summary=""):
    return {"id": sid, "name": name, "status": status, "summary": summary}


def analyze_source(code: str, language: str, optimize: bool = True) -> dict:
    lang = language if language in LANGS else None
    if lang is None:
        raise ValueError(f"Unsupported language: {language}")
    result = {"language": language, "full_pipeline": language == "minic", "stages": [], "tokens": [], "lex_errors": [],
              "syntax_errors": [], "ast": None, "symbols": [], "diagnostics": [], "ir": None, "optimization": None, "notes": []}
    tokens, lex_errors = tokenize(code, language)
    result["tokens"] = [t.to_dict() for t in tokens]
    result["lex_errors"] = lex_errors
    kinds = {}
    for t in tokens:
        kinds[t.type] = kinds.get(t.type, 0) + 1
    result["token_counts"] = kinds
    stages = result["stages"]
    stages.append(_stage("lexical", STAGES[0][1], "error" if lex_errors else "ok",
                         f"{len(tokens)} tokens" + (f", {len(lex_errors)} lexical error(s)" if lex_errors else "")))
    if language != "minic":
        result["notes"].append(UNSUPPORTED_NOTE.format(lang=language))
        for sid, name in STAGES[1:]:
            stages.append(_stage(sid, name, "unsupported", "Not implemented for this language"))
        return result
    if lex_errors:
        for sid, name in STAGES[1:]:
            stages.append(_stage(sid, name, "skipped", "Skipped because of lexical errors"))
        return result

    parser = Parser(tokens)
    tree = parser.parse()
    result["syntax_errors"] = parser.errors
    if parser.errors:
        stages.append(_stage("syntax", STAGES[1][1], "error", f"{len(parser.errors)} syntax error(s)"))
        for sid, name in STAGES[2:]:
            stages.append(_stage(sid, name, "skipped", "Skipped because of syntax errors"))
        return result
    result["ast"] = to_dict(tree)
    stages.append(_stage("syntax", STAGES[1][1], "ok", f"{tree.count()} AST nodes"))

    symbols, diags = analyze(tree)
    result["symbols"] = [s.to_dict() for s in symbols]
    result["diagnostics"] = diags
    result["ast"] = to_dict(tree)  # re-serialise with semantic annotations (types, resolved symbols)
    errs = [d for d in diags if d["severity"] == "error"]
    warns = [d for d in diags if d["severity"] == "warning"]
    stages.append(_stage("semantic", STAGES[2][1], "error" if errs else "ok",
                         f"{len(symbols)} symbols, {len(errs)} error(s), {len(warns)} warning(s)"))
    if errs:
        for sid, name in STAGES[3:]:
            stages.append(_stage(sid, name, "skipped", "Skipped because of semantic errors"))
        return result

    ir = generate_ir(tree, symbols)
    result["ir"] = {"lines": ir.lines(), "count": len(ir.instrs)}
    stages.append(_stage("ir", STAGES[3][1], "ok", f"{len(ir.instrs)} three-address instructions"))
    if not optimize:
        stages.append(_stage("optimize", STAGES[4][1], "skipped", "Not requested"))
        return result

    new_tree, src_changes = optimize_source(tree, symbols)
    new_ir, ir_changes = optimize_ir(ir)
    original_src, optimized_src = to_source(tree), to_source(new_tree)
    techniques = {}
    for c in src_changes + ir_changes:
        techniques[c["technique"]] = techniques.get(c["technique"], 0) + 1
    result["optimization"] = {
        "original_source": original_src, "optimized_source": optimized_src,
        "source_changed": original_src != optimized_src,
        "source_changes": src_changes, "ir_before": ir.lines(), "ir_after": new_ir.lines(), "ir_changes": ir_changes,
        "techniques": techniques,
        "metrics": {"source_lines": [len(original_src.splitlines()), len(optimized_src.splitlines())],
                    "ast_nodes": [tree.count(), new_tree.count()], "ir_instructions": [len(ir.instrs), len(new_ir.instrs)]},
        "note": "Metrics are structural counts only; no run-time speed-up is claimed because none was measured.",
    }
    stages.append(_stage("optimize", STAGES[4][1], "ok", f"{len(src_changes)} source rewrites, {len(ir_changes)} IR rewrites"))
    return result
