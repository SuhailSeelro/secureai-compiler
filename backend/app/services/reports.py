"""PDF report generation (reportlab). The report re-runs the analyses on the supplied code."""
import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, XPreformatted, PageBreak
from app.compiler.pipeline import analyze_source
from app.security.scanner import scan_code

SEV_COL = {"critical": "#B00020", "high": "#D9480F", "medium": "#B7791F", "low": "#2B6CB0", "info": "#4A5568"}


def _safe(t):
    return escape(str(t)).encode("latin-1", "replace").decode("latin-1")


def build_report(title, language, code, file_name, sections) -> bytes:
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=body, fontSize=8, leading=10)
    code_style = ParagraphStyle("c", parent=ss["Code"], fontSize=7.5, leading=9.5)
    h1, h2 = ss["Heading1"], ss["Heading2"]
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title=title)
    W = A4[0] - 32 * mm
    st = [Paragraph(_safe(title), h1),
          Paragraph(f"SecureAI Compiler report | language: {_safe(language)} | file: {_safe(file_name or '(unsaved)')} | generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", small),
          Spacer(1, 6)]

    def table(rows, widths, head=True):
        cells = [[Paragraph(_safe(c), small) for c in r] for r in rows]
        t = Table(cells, colWidths=widths, repeatRows=1 if head else 0)
        style = [("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#999999")), ("VALIGN", (0, 0), (-1, -1), "TOP")]
        if head:
            style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE3F5")))
        t.setStyle(TableStyle(style))
        return t

    rep = analyze_source(code, language, optimize="optimization" in sections)
    if "source" in sections:
        st += [Paragraph("1. Source code", h2)]
        lines = code.splitlines()[:400]
        st.append(XPreformatted(_safe("\n".join(f"{i:>4}  {l}" for i, l in enumerate(lines, 1))), code_style))
        if len(code.splitlines()) > 400:
            st.append(Paragraph("(truncated to 400 lines)", small))
    if "pipeline" in sections:
        st += [Paragraph("2. Compiler pipeline", h2)]
        st.append(table([["Stage", "Status", "Summary"]] + [[s["name"], s["status"], s["summary"]] for s in rep["stages"]], [W * .35, W * .15, W * .5]))
        for n in rep["notes"]:
            st.append(Paragraph(_safe(n), small))
        st.append(Spacer(1, 6))
        st.append(Paragraph("Token counts: " + _safe(", ".join(f"{k}={v}" for k, v in rep.get("token_counts", {}).items())), small))
        errs = [("Lexical", e) for e in rep["lex_errors"]] + [("Syntax", e) for e in rep["syntax_errors"]] + [(d["severity"].title(), d) for d in rep["diagnostics"]]
        if errs:
            st += [Spacer(1, 6), table([["Kind", "Line:Col", "Message"]] + [[k, f"{e['line']}:{e['column']}", e["message"]] for k, e in errs[:80]], [W * .15, W * .15, W * .7])]
        if rep["symbols"]:
            st += [Spacer(1, 6), Paragraph("Symbol table", ParagraphStyle("x", parent=body, fontName="Helvetica-Bold"))]
            st.append(table([["Name", "Type", "Scope", "Line", "Initial value"]] + [[s["name"], s["type"], s["scope"], s["line"], s["initial_value"] or "-"] for s in rep["symbols"][:80]],
                            [W * .2, W * .12, W * .3, W * .1, W * .28]))
        if rep["ir"]:
            st += [Spacer(1, 6), Paragraph("Three-address code", ParagraphStyle("x", parent=body, fontName="Helvetica-Bold")), XPreformatted(_safe("\n".join(rep["ir"]["lines"][:200])), code_style)]
    if "security" in sections:
        st += [Paragraph("3. Security analysis", h2)]
        sc = scan_code(code, language)
        st.append(Paragraph("Counts: " + ", ".join(f"{k}: {v}" for k, v in sc["counts"].items()), body))
        st.append(Paragraph(_safe(sc["disclaimer"]), small))
        for f in sc["findings"][:60]:
            st.append(Spacer(1, 4))
            st.append(Paragraph(f'<font color="{SEV_COL[f["severity"]]}"><b>[{f["severity"].upper()}]</b></font> {_safe(f["name"])} (line {f["line"]}, {_safe(f["cwe"])}, evidence: {_safe(f["evidence"])})', body))
            st.append(XPreformatted(_safe(f["snippet"]), code_style))
            st.append(Paragraph("<b>Why:</b> " + _safe(f["explanation"]), small))
            st.append(Paragraph("<b>Fix:</b> " + _safe(f["fix"]), small))
        if not sc["findings"]:
            st.append(Paragraph("No findings from the implemented rules. This does not prove the code is secure.", body))
    if "optimization" in sections:
        st += [PageBreak(), Paragraph("4. Optimisation", h2)]
        opt = rep.get("optimization")
        if not opt:
            st.append(Paragraph("The optimiser is available for MiniC only, and requires error-free code.", body))
        else:
            st.append(Paragraph(_safe(opt["note"]), small))
            st.append(table([["Metric", "Before", "After"]] + [[k.replace("_", " "), v[0], v[1]] for k, v in opt["metrics"].items()], [W * .5, W * .25, W * .25]))
            st += [Spacer(1, 6), Paragraph("Original source", body), XPreformatted(_safe(opt["original_source"]), code_style),
                   Paragraph("Optimised source", body), XPreformatted(_safe(opt["optimized_source"]), code_style)]
            st += [Spacer(1, 6), table([["Technique", "Line", "Before", "After"]] + [[c["technique"], c["line"] or "-", c["before"], c["after"]] for c in opt["source_changes"][:80]],
                                        [W * .3, W * .08, W * .31, W * .31])]
    doc.build(st)
    return buf.getvalue()
