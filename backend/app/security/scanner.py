"""Static security analysis.

Evidence levels reported with every finding:
  ast        - structural match found by walking the Python AST (precise about *what* the code does)
  ast+taint  - AST match whose argument is derived from an input source (input(), sys.argv, request.*) by simple
               intra-file, flow-insensitive taint tracking
  heuristic  - regular-expression match on source text (can produce false positives and false negatives)
No finding is proof of exploitability, and the absence of findings does not mean the code is secure.
"""
import ast
import re
from app.security.rules import R, SEV_ORDER

DISCLAIMER = ("Findings are static-analysis indications, not confirmed exploits. 'ast' findings are structural matches; "
              "'heuristic' findings are pattern matches that may be false positives. Coverage is partial: "
              "no data-flow across files or functions, and no complete coverage of vulnerability classes is claimed.")

SECRET_RE = re.compile(r"(?i)(?:^|_)(?:pass(?:word|wd)?|pwd|secret|api_?key|apikey|token|auth_?key|private_?key|access_?key|credentials?)s?(?:$|_)")
EXCL_SUFFIX = ("_field", "_label", "_prompt", "_name", "_type", "_header", "_url", "_path", "_file", "_length", "_len", "_id",
               "_hash", "_hint", "_policy", "_regex", "_pattern", "_min", "_max", "_count", "_endpoint", "_expiry", "_ttl")
SQL_RE = re.compile(r"(?i)\b(select\b.+\bfrom|insert\s+into|update\s+\w+\s+set|delete\s+from|drop\s+(table|database)|alter\s+table|truncate\s+table)\b")
TAINT_PREFIX = ("sys.argv", "sys.stdin", "request.", "flask.request.", "self.request.")


def is_secret_name(name: str) -> bool:
    n = name.lower()
    return bool(SECRET_RE.search(n)) and not n.endswith(EXCL_SUFFIX) and not n.startswith(("is_", "has_", "use_", "get_", "set_"))


def make_finding(rule, line, col, snippet, severity=None, extra="", evidence="heuristic", confidence="medium"):
    name, sev, cwe, expl, fix = R[rule]
    return {"rule_id": rule, "name": name, "severity": severity or sev, "cwe": cwe, "line": line, "column": col,
            "snippet": snippet.strip()[:220], "explanation": expl + (" " + extra if extra else ""), "fix": fix,
            "evidence": evidence, "confidence": confidence}


def dotted(n):
    if isinstance(n, ast.Name):
        return n.id
    if isinstance(n, ast.Attribute):
        base = dotted(n.value)
        return f"{base}.{n.attr}" if base else None
    return None


class PyAnalyzer(ast.NodeVisitor):
    def __init__(self, lines, findings):
        self.lines, self.out = lines, findings
        self.tainted: set[str] = set()
        self.dynsql: set[str] = set()

    # ---- helpers
    def add(self, rule, node, severity=None, extra="", evidence="ast", confidence="high"):
        ln = getattr(node, "lineno", 1)
        self.out.append(make_finding(rule, ln, getattr(node, "col_offset", 0) + 1, self.lines[ln - 1] if ln <= len(self.lines) else "",
                                     severity, extra, evidence, confidence))

    def is_tainted(self, e):
        for s in ast.walk(e):
            if isinstance(s, ast.Name) and s.id in self.tainted:
                return True
            if isinstance(s, ast.Call) and dotted(s.func) in ("input", "raw_input"):
                return True
            if isinstance(s, ast.Attribute):
                d = dotted(s) or ""
                if d.startswith(TAINT_PREFIX) or d in ("sys.argv", "request"):
                    return True
        return False

    @staticmethod
    def is_const_str(e):
        return isinstance(e, ast.Constant) and isinstance(e.value, str)

    def is_dynamic_str(self, e):
        if isinstance(e, ast.JoinedStr):
            return any(isinstance(v, ast.FormattedValue) for v in e.values)
        if isinstance(e, ast.BinOp) and isinstance(e.op, (ast.Add, ast.Mod)):
            return not (self.is_const_str(e.left) and self.is_const_str(e.right))
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr == "format" and self.is_const_str(e.func.value):
            return True
        return False

    def dynamic_sql(self, e):
        if isinstance(e, ast.Name):
            return e.id in self.dynsql
        if not self.is_dynamic_str(e):
            return False
        return any(self.is_const_str(s) and SQL_RE.search(s.value) for s in ast.walk(e))

    def prepass(self, tree):
        for _ in range(4):
            for n in ast.walk(tree):
                if isinstance(n, (ast.Assign, ast.AnnAssign)) and n.value is not None:
                    targets = n.targets if isinstance(n, ast.Assign) else [n.target]
                    names = [t.id for tg in targets for t in ast.walk(tg) if isinstance(t, ast.Name)]
                    if self.is_tainted(n.value):
                        self.tainted.update(names)
                    if self.dynamic_sql(n.value):
                        self.dynsql.update(names)

    # ---- visitors
    def visit_Call(self, node):
        name = dotted(node.func) or ""
        last = name.split(".")[-1]
        args = node.args
        kw = {k.arg: k.value for k in node.keywords if k.arg}
        first = args[0] if args else None
        tainted = first is not None and self.is_tainted(first)
        dynamic = first is not None and not self.is_const_str(first)

        if name in ("eval", "exec", "compile") and first is not None:
            if tainted:
                self.add("PY-EVAL", node, "critical", "The evaluated value is derived from external input.", "ast+taint")
            elif dynamic:
                self.add("PY-EVAL", node, "high", "The evaluated value is not a constant.")
            else:
                self.add("PY-EVAL", node, "low", "The argument is a constant string, so this is low risk, but still avoidable.")
        elif name == "__import__" and dynamic:
            self.add("PY-EVAL", node, "medium", "A module is imported by a dynamic name.")
        elif name in ("os.system", "os.popen", "commands.getoutput") and first is not None:
            if tainted:
                self.add("PY-CMD", node, "critical", "The command is derived from external input.", "ast+taint")
            elif self.is_dynamic_str(first) or not self.is_const_str(first):
                self.add("PY-CMD", node, "high", "The command string is built dynamically.")
            else:
                self.add("PY-CMD", node, "low", "The command is a constant string.")
        elif name.startswith("subprocess.") and last in ("run", "call", "check_call", "check_output", "Popen", "getoutput", "getstatusoutput"):
            sh = kw.get("shell")
            if (isinstance(sh, ast.Constant) and sh.value is True) or last.startswith("get"):
                if tainted:
                    self.add("PY-SHELL-TRUE", node, "critical", "The command is derived from external input.", "ast+taint")
                elif first is not None and not self.is_const_str(first):
                    self.add("PY-SHELL-TRUE", node, "high", "The command is not a constant.")
                else:
                    self.add("PY-SHELL-TRUE", node, "medium", "The command is constant, but shell=True is still discouraged.")
        elif name in ("pickle.load", "pickle.loads", "pickle.Unpickler", "cPickle.load", "cPickle.loads", "marshal.load", "marshal.loads", "dill.load", "dill.loads"):
            self.add("DESER", node, "critical" if tainted else None, "The data is derived from external input." if tainted else "", "ast+taint" if tainted else "ast")
        elif name in ("yaml.load", "yaml.load_all"):
            loader = kw.get("Loader") or (args[1] if len(args) > 1 else None)
            ln = (dotted(loader) or "").split(".")[-1] if loader is not None else ""
            if ln not in ("SafeLoader", "CSafeLoader", "BaseLoader"):
                self.add("YAML-LOAD", node)
        elif name in ("hashlib.md5", "hashlib.sha1") or (name == "hashlib.new" and first is not None and self.is_const_str(first) and first.value.lower() in ("md5", "sha1")):
            ufs = kw.get("usedforsecurity")
            if not (isinstance(ufs, ast.Constant) and ufs.value is False):
                self.add("WEAK-HASH", node)
        elif last in ("new",) and name.split(".")[0] in ("DES", "DES3", "ARC4", "ARC2", "Blowfish", "CAST", "XOR"):
            self.add("WEAK-CRYPTO", node)
        elif last == "new" and name.startswith("AES") and any(isinstance(s, ast.Attribute) and s.attr == "MODE_ECB" for a in node.args + [k.value for k in node.keywords] for s in ast.walk(a)):
            self.add("WEAK-CRYPTO", node, extra="AES is used in ECB mode.")
        elif name == "ssl._create_unverified_context":
            self.add("TLS-VERIFY-OFF", node)
        elif name in ("jwt.decode", "jwt.api_jwt.decode"):
            opts = kw.get("options")
            off = isinstance(kw.get("verify"), ast.Constant) and kw["verify"].value is False
            if opts is not None and isinstance(opts, ast.Dict):
                off = off or any(isinstance(k, ast.Constant) and k.value == "verify_signature" and isinstance(v, ast.Constant) and v.value is False for k, v in zip(opts.keys, opts.values))
            if off:
                self.add("JWT-NOVERIFY", node)
        elif name in ("tempfile.mktemp",):
            self.add("TEMPFILE", node)
        elif last == "run" and name.endswith(("app.run", "application.run")) and isinstance(kw.get("debug"), ast.Constant) and kw["debug"].value is True:
            self.add("FLASK-DEBUG", node)
        elif name in ("render_template_string", "flask.render_template_string") and first is not None and not self.is_const_str(first):
            self.add("XSS-TEMPLATE", node, "critical" if tainted else None, "A template is built from a non-constant string.", "ast+taint" if tainted else "ast")
        elif name in ("Markup", "markupsafe.Markup", "mark_safe", "django.utils.safestring.mark_safe") and first is not None and not self.is_const_str(first):
            self.add("XSS-TEMPLATE", node, "high" if tainted else "medium", "Untrusted data may be marked safe.", "ast+taint" if tainted else "ast")
        elif name == "open" and first is not None and tainted:
            self.add("PATH-TRAVERSAL", node, evidence="ast+taint")

        # SQL execution
        if last in ("execute", "executemany", "executescript", "raw") and first is not None and self.dynamic_sql(first):
            if tainted or (isinstance(first, ast.Name) and first.id in self.tainted):
                self.add("SQLI", node, "critical", "The query text includes values derived from external input.", "ast+taint")
            else:
                self.add("SQLI", node)
        # verify=False on HTTP/TLS APIs
        if isinstance(kw.get("verify"), ast.Constant) and kw["verify"].value is False and not name.startswith("jwt"):
            self.add("TLS-VERIFY-OFF", node)
        # credential keyword arguments
        for k in node.keywords:
            if k.arg and is_secret_name(k.arg) and self.is_const_str(k.value) and k.value.value.strip():
                self.add("CRED-HARDCODED", k.value, extra=f"Keyword argument '{k.arg}' is a literal.")
        self.generic_visit(node)

    def check_secret_assign(self, target_names, value, node):
        if self.is_const_str(value) and value.value.strip() and any(is_secret_name(n) for n in target_names):
            self.add("CRED-HARDCODED", node, extra=f"Variable '{next(n for n in target_names if is_secret_name(n))}' is assigned a string literal.")
        elif isinstance(value, ast.Call) and (dotted(value.func) or "").startswith("random.") and any(is_secret_name(n) for n in target_names):
            self.add("INSECURE-RANDOM", node, extra="It is used to produce a value named like a secret/token.")

    def visit_Assign(self, node):
        names = []
        for t in node.targets:
            if isinstance(t, ast.Name):
                names.append(t.id)
            elif isinstance(t, ast.Attribute):
                names.append(t.attr)
                if t.attr == "check_hostname" and isinstance(node.value, ast.Constant) and node.value.value is False:
                    self.add("TLS-VERIFY-OFF", node, extra="check_hostname is set to False.")
                if t.attr == "verify_mode" and (dotted(node.value) or "").endswith("CERT_NONE"):
                    self.add("TLS-VERIFY-OFF", node, extra="verify_mode is CERT_NONE.")
            elif isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) and isinstance(t.slice.value, str):
                names.append(t.slice.value)
        self.check_secret_assign(names, node.value, node)
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        if node.value is not None and isinstance(node.target, ast.Name):
            self.check_secret_assign([node.target.id], node.value, node)
        self.generic_visit(node)

    def visit_Dict(self, node):
        for k, v in zip(node.keys, node.values):
            if isinstance(k, ast.Constant) and isinstance(k.value, str) and is_secret_name(k.value) and self.is_const_str(v) and v.value.strip():
                self.add("CRED-HARDCODED", v, extra=f"Dictionary key '{k.value}' holds a literal.")
        self.generic_visit(node)

    def visit_Compare(self, node):
        names = [n.id for n in [node.left] if isinstance(n, ast.Name)]
        if names and is_secret_name(names[0]) and len(node.comparators) == 1 and isinstance(node.ops[0], (ast.Eq, ast.NotEq)) \
                and self.is_const_str(node.comparators[0]) and node.comparators[0].value.strip():
            self.add("CRED-HARDCODED", node, extra=f"'{names[0]}' is compared with a literal password/secret.")
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if node.attr in ("PROTOCOL_SSLv2", "PROTOCOL_SSLv3", "PROTOCOL_TLSv1", "PROTOCOL_TLSv1_1") and (dotted(node) or "").startswith("ssl"):
            self.add("TLS-OLD-PROTO", node)
        self.generic_visit(node)


def scan_python_ast(code, lines, findings) -> bool:
    try:
        tree = ast.parse(code)
    except Exception:  # SyntaxError, ValueError (NUL bytes), RecursionError, MemoryError
        return False
    a = PyAnalyzer(lines, findings)
    a.prepass(tree)
    a.visit(tree)
    return True


# ------------------------------------------------------------------------------------------------ text heuristics
def lit_only(arg: str) -> bool:
    arg = arg.strip()
    return bool(re.fullmatch(r'L?"(?:[^"\\]|\\.)*"', arg))


def _t(rule, pattern, langs, sev=None, check=None, conf="medium", extra=""):
    return (rule, re.compile(pattern), set(langs), sev, check, conf, extra)


ALL = {"python", "cpp", "java", "minic"}
CC = {"cpp"}
J = {"java"}
NOT_PY = {"cpp", "java", "minic"}

TEXT_RULES = [
    _t("SECRET-AWS", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", ALL, conf="high"),
    _t("SECRET-PRIVKEY", r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY", ALL, conf="high"),
    _t("XSS-DOM", r"\.(?:innerHTML|outerHTML)\s*\+?=(?!=)", ALL, conf="medium"),
    _t("XSS-DOM", r"\bdocument\.write(?:ln)?\s*\(|\binsertAdjacentHTML\s*\(|dangerouslySetInnerHTML", ALL, conf="medium"),
    _t("DYN-EVAL", r"(?<![\w.])eval\s*\(|new\s+Function\s*\(", NOT_PY, conf="low"),
    # C / C++
    _t("C-GETS", r"(?<![\w.])gets\s*\(", CC, conf="high"),
    _t("C-STRCPY", r"(?<![\w.])(?:strcpy|wcscpy|stpcpy|strcat|wcscat|lstrcpy|lstrcat)\s*\(", CC, conf="high"),
    _t("C-SPRINTF", r"(?<![\w.])(?:sprintf|vsprintf|swprintf)\s*\(", CC, conf="high"),
    _t("C-SCANF-S", r'(?<![\w.])(?:scanf|fscanf|sscanf)\s*\([^;]*"[^"]*%s', CC, conf="high"),
    _t("C-FORMAT-STRING", r"(?<![\w.])printf\s*\(\s*[A-Za-z_][\w\[\]\.>-]*\s*\)|(?<![\w.])fprintf\s*\(\s*\w+\s*,\s*[A-Za-z_][\w\[\]\.>-]*\s*\)", CC, conf="medium"),
    _t("C-STRNCPY", r"(?<![\w.])strncpy\s*\(", CC, conf="low"),
    _t("C-MEMCPY", r"(?<![\w.])(?:memcpy|memmove)\s*\(\s*[^,]+,[^,]+,\s*(?!\s*(?:sizeof|\d))[A-Za-z_]", CC, conf="low"),
    _t("C-ATOI", r"(?<![\w.])(?:atoi|atol|atoll|atof)\s*\(", CC, conf="low"),
    _t("C-STRTOK", r"(?<![\w.])strtok\s*\(", CC, conf="medium"),
    _t("TEMPFILE", r"(?<![\w.])(?:mktemp|tmpnam|tempnam)\s*\(", CC, conf="high"),
    _t("C-DLOPEN", r"(?<![\w.])(?:dlopen|LoadLibrary[AW]?)\s*\(", CC, conf="low"),
    _t("INSECURE-RANDOM", r"(?<![\w.])rand\s*\(\s*\)|(?<![\w.])srand\s*\(", CC, conf="low"),
    _t("WEAK-HASH", r"\b(?:EVP_md5|EVP_sha1|MD5_Init|MD5_Update|SHA1_Init|SHA1_Update|MD5\s*\()", CC, conf="medium"),
    _t("WEAK-CRYPTO", r"\b(?:EVP_des_\w+|EVP_rc4|EVP_rc2\w*|DES_ecb_encrypt|EVP_\w*_ecb)\b", CC, conf="medium"),
    _t("TLS-C", r"SSL_VERIFY_NONE|CURLOPT_SSL_VERIFY(?:PEER|HOST)\s*,\s*0|\b(?:SSLv2|SSLv3|TLSv1|TLSv1_1)_(?:client_|server_)?method\b", CC, conf="high"),
    # Java
    _t("CMD-JAVA", r"Runtime\s*\.\s*getRuntime\s*\(\s*\)\s*\.\s*exec\s*\(|new\s+ProcessBuilder\s*\(", J, conf="medium"),
    _t("JAVA-DESER", r"\bnew\s+ObjectInputStream\s*\(|\.readObject\s*\(|\bnew\s+XMLDecoder\s*\(", J, conf="medium"),
    _t("JAVA-EVAL", r"\bScriptEngine\b[^;]*|\bGroovyShell\b|\.eval\s*\(|Class\s*\.\s*forName\s*\(\s*[A-Za-z_]", J, conf="low"),
    _t("WEAK-HASH", r'MessageDigest\s*\.\s*getInstance\s*\(\s*"(?:MD2|MD5|SHA-?1)"', J, conf="high"),
    _t("WEAK-CRYPTO", r'Cipher\s*\.\s*getInstance\s*\(\s*"(?:DES|DESede|RC2|RC4|Blowfish|AES|[^"]*/ECB/[^"]*)"', J, conf="high"),
    _t("INSECURE-RANDOM", r"\bnew\s+(?:java\.util\.)?Random\s*\(|Math\s*\.\s*random\s*\(", J, conf="low"),
    _t("TLS-C", r"NoopHostnameVerifier|ALLOW_ALL_HOSTNAME_VERIFIER|setHostnameVerifier\s*\([^;]*->\s*true|TrustAllCerts|"
                r'SSLContext\s*\.\s*getInstance\s*\(\s*"(?:SSL|SSLv2|SSLv3|TLSv1|TLSv1\.1)"', J, conf="high"),
    _t("XSS-SERVLET", r"(?:out|writer|getWriter\s*\(\s*\))\s*\.\s*(?:print|println|write|append)\s*\([^;]*getParameter\s*\(", J, conf="medium"),
    _t("JAVA-STACKTRACE", r"\.printStackTrace\s*\(\s*\)", J, conf="high"),
]

CRED_TEXT = re.compile(r'(?i)\b([A-Za-z_]\w*)\s*(?:=|:)\s*(?:L|u8)?"([^"\n]+)"')
SQL_TEXT_SQL = re.compile(r"""(?i)["'][^"'\n]*\b(select\s.+\sfrom|insert\s+into|update\s+\w+\s+set|delete\s+from|drop\s+table)\b""")
SQL_TEXT_DYN = re.compile(r"""["']\s*\+|\+\s*["']|String\.format|\bsprintf\s*\(|\bsnprintf\s*\(|\.format\(|%s|\$\{|\+\s*\w+\s*\+""")
CMD_C = re.compile(r"(?<![\w.])(system|popen|_popen|_wsystem)\s*\(\s*([^;]*)")


def strip_comments(line: str, language: str, state: dict) -> str:
    """Blank out comments (string-aware) while preserving column positions. `state['block']` carries /* */ across lines."""
    out, i, n, quote = [], 0, len(line), None
    while i < n:
        c = line[i]
        if state["block"]:
            j = line.find("*/", i)
            if j == -1:
                out.append(" " * (n - i))
                break
            out.append(" " * (j + 2 - i))
            i, state["block"] = j + 2, False
            continue
        if quote:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(line[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c in "\"'":
            quote = c
        elif language != "python" and line.startswith("/*", i):
            state["block"] = True
            out.append("  ")
            i += 2
            continue
        elif (language == "python" and c == "#") or (language != "python" and line.startswith("//", i)):
            out.append(" " * (n - i))
            break
        out.append(c)
        i += 1
    return "".join(out)


def scan_text(code: str, language: str, lines, findings, ast_ok: bool):
    char_arrays = set(re.findall(r"\bchar\s+(\w+)\s*\[", code)) if language == "cpp" else set()
    state = {"block": False}
    for i, raw in enumerate(lines, 1):
        line = strip_comments(raw, language, state)
        if not line.strip():
            continue
        for rule, rx, langs, sev, check, conf, extra in TEXT_RULES:
            if language not in langs:
                continue
            m = rx.search(line)
            if m:
                findings.append(make_finding(rule, i, m.start() + 1, raw, sev, extra, "heuristic", conf))
        if language == "java" or language == "cpp":
            m = CMD_C.search(line) if language == "cpp" else None
            if m:
                arg = m.group(2).split(")")[0] if lit_only(m.group(2).split(")")[0]) else m.group(2)
                findings.append(make_finding("CMD-C", i, m.start() + 1, raw, "low" if lit_only(arg) else "high",
                                             "The command is a literal string." if lit_only(arg) else "The command is not a plain literal.", "heuristic", "medium"))
            if language == "java" and re.search(r"""["'](?:sh\s+-c|bash\s+-c|cmd(?:\.exe)?\s+/c|powershell)""", line):
                findings.append(make_finding("CMD-JAVA", i, 1, raw, "high", "A shell interpreter is invoked with a command string.", "heuristic", "medium"))
        if char_arrays:
            m = re.search(r"\bcin\s*>>\s*(\w+)\b", line)
            if m and m.group(1) in char_arrays and "setw" not in line:
                findings.append(make_finding("C-CIN-BUFFER", i, m.start() + 1, raw, None, f"Buffer '{m.group(1)}' is a char array.", "heuristic", "medium"))
        if language != "python" and SQL_TEXT_SQL.search(line) and SQL_TEXT_DYN.search(line):
            findings.append(make_finding("SQLI", i, 1, raw, None, "", "heuristic", "medium"))
        if language != "python" and re.search(r"\.(?:executeQuery|executeUpdate|execute)\s*\(\s*[^\")]*\+", line):
            findings.append(make_finding("SQLI", i, 1, raw, None, "The statement passed to execute is built with '+'.", "heuristic", "medium"))
        if not (language == "python" and ast_ok):
            for m in CRED_TEXT.finditer(line):
                name, val = m.group(1), m.group(2)
                if is_secret_name(name) and val.strip() and not re.fullmatch(r"%[sdif]|\{\w*\}|\$\{?\w+\}?", val):
                    findings.append(make_finding("CRED-HARDCODED", i, m.start() + 1, raw, None, f"'{name}' is assigned a string literal.", "heuristic", "medium"))
                    break


def scan_code(code: str, language: str) -> dict:
    if language not in ALL:
        raise ValueError(f"Unsupported language: {language}")
    lines = code.splitlines()
    findings: list[dict] = []
    ast_ok = True
    if language == "python":
        ast_ok = scan_python_ast(code, lines, findings)
        if not ast_ok:
            findings.append(make_finding("AST-UNAVAILABLE", 1, 1, lines[0] if lines else "", None, "", "heuristic", "high"))
    scan_text(code, language, lines, findings, ast_ok)
    seen, uniq = set(), []
    for f in findings:
        key = (f["rule_id"], f["line"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(f)
    uniq.sort(key=lambda f: (SEV_ORDER[f["severity"]], f["line"]))
    for idx, f in enumerate(uniq, 1):
        f["id"] = idx
    counts = {s: 0 for s in SEV_ORDER}
    for f in uniq:
        counts[f["severity"]] += 1
    return {"language": language, "total": len(uniq), "counts": counts, "findings": uniq, "disclaimer": DISCLAIMER,
            "analysis": {"ast": language == "python" and ast_ok, "heuristics": True}}
