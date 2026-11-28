import pytest
from app.security.scanner import scan_code


def rules(res):
    return {(f["rule_id"], f["line"]) for f in res["findings"]}


def ids(res):
    return {f["rule_id"] for f in res["findings"]}


def by_rule(res, rule):
    return [f for f in res["findings"] if f["rule_id"] == rule]


PY_VULN = '''import os, sqlite3, hashlib, pickle, yaml, subprocess, requests, ssl
password = "hunter2"
API_KEY = "sk-live-abcdef"
user = input("name: ")
cmd = "ls " + user
os.system(cmd)
eval(user)
q = "SELECT * FROM users WHERE name = '" + user + "'"
conn = sqlite3.connect("x.db"); conn.execute(q)
conn.execute(f"DELETE FROM t WHERE id={user}")
conn.execute("SELECT * FROM t WHERE id=?", (user,))
hashlib.md5(b"x"); pickle.loads(b""); yaml.load("a: 1")
subprocess.run("echo " + user, shell=True)
requests.get("https://x", verify=False)
token_field = "Authorization"
ctx = ssl.create_default_context(); ctx.check_hostname = False
'''


def test_python_ast_findings_and_taint():
    r = scan_code(PY_VULN, "python")
    got = rules(r)
    for expect in [("CRED-HARDCODED", 2), ("CRED-HARDCODED", 3), ("PY-CMD", 6), ("PY-EVAL", 7), ("SQLI", 9), ("SQLI", 10),
                   ("WEAK-HASH", 12), ("DESER", 12), ("YAML-LOAD", 12), ("PY-SHELL-TRUE", 13), ("TLS-VERIFY-OFF", 14), ("TLS-VERIFY-OFF", 16)]:
        assert expect in got, expect
    assert next(f for f in r["findings"] if f["rule_id"] == "PY-EVAL")["severity"] == "critical"
    assert next(f for f in r["findings"] if f["rule_id"] == "PY-EVAL")["evidence"] == "ast+taint"
    assert next(f for f in r["findings"] if f["rule_id"] == "CRED-HARDCODED")["evidence"] == "ast"


def test_python_no_false_positives_on_safe_code():
    safe = '''import os, sqlite3, hashlib, subprocess, ast, secrets
db = sqlite3.connect("x.db")
db.execute("SELECT * FROM t WHERE id=?", (1,))
password = os.environ.get("PASSWORD")
token_field = "Authorization"
subprocess.run(["ls", "-l"])
ast.literal_eval("[1,2]")
hashlib.sha256(b"x").hexdigest()
hashlib.md5(b"x", usedforsecurity=False)
t = secrets.token_hex(8)
'''
    r = scan_code(safe, "python")
    assert r["total"] == 0, r["findings"]


def test_python_constant_eval_is_low_severity():
    r = scan_code('eval("1+1")', "python")
    assert by_rule(r, "PY-EVAL")[0]["severity"] == "low"


def test_python_syntax_error_falls_back_to_heuristics_and_says_so():
    r = scan_code('password = "abc123"\ndef f(:\n', "python")
    assert "AST-UNAVAILABLE" in ids(r) and "CRED-HARDCODED" in ids(r)
    assert by_rule(r, "CRED-HARDCODED")[0]["evidence"] == "heuristic"
    assert r["analysis"]["ast"] is False


def test_taint_propagates_through_assignments():
    r = scan_code('import os, sys\na = sys.argv[1]\nb = "x" + a\nos.system(b)', "python")
    f = by_rule(r, "PY-CMD")[0]
    assert f["severity"] == "critical" and f["evidence"] == "ast+taint"


CPP_VULN = '''#include <cstdio>
#include <cstring>
#include <iostream>
int main(int argc, char** argv) {
    char buf[16]; char name[10];
    gets(buf);
    strcpy(buf, argv[1]);
    sprintf(buf, "%s", argv[1]);
    scanf("%s", name);
    printf(argv[1]);
    system(argv[1]);
    std::cin >> name;
    // strcpy(a, b);
    /* gets(c); */
    const char* password = "root123";
    int x = rand();
}'''


def test_cpp_unsafe_functions_found_and_comments_ignored():
    r = scan_code(CPP_VULN, "cpp")
    got = rules(r)
    for expect in [("C-GETS", 6), ("C-STRCPY", 7), ("C-SPRINTF", 8), ("C-SCANF-S", 9), ("C-FORMAT-STRING", 10), ("CMD-C", 11),
                   ("C-CIN-BUFFER", 12), ("CRED-HARDCODED", 15), ("INSECURE-RANDOM", 16)]:
        assert expect in got, expect
    assert not any(l in (13, 14) for _, l in got)
    assert by_rule(r, "C-GETS")[0]["severity"] == "critical"
    assert all(f["evidence"] == "heuristic" for f in r["findings"])


def test_cpp_safe_code_is_clean():
    safe = '#include <cstdio>\nint main(){ char b[8]; fgets(b, sizeof b, stdin); snprintf(b, sizeof b, "%s", "x"); printf("%s", b); }'
    assert scan_code(safe, "cpp")["total"] == 0


def test_system_with_literal_is_low():
    f = by_rule(scan_code('int main(){ system("clear"); }', "cpp"), "CMD-C")[0]
    assert f["severity"] == "low"


JAVA_VULN = '''String q = "SELECT * FROM u WHERE n='" + name + "'";
Runtime.getRuntime().exec("sh -c " + cmd);
MessageDigest.getInstance("MD5"); String password = "abc123";
new ObjectInputStream(in).readObject(); e.printStackTrace();
Cipher.getInstance("AES"); out.println(request.getParameter("x"));'''


def test_java_findings():
    r = scan_code(JAVA_VULN, "java")
    got = ids(r)
    assert {"SQLI", "CMD-JAVA", "WEAK-HASH", "CRED-HARDCODED", "JAVA-DESER", "JAVA-STACKTRACE", "WEAK-CRYPTO", "XSS-SERVLET"} <= got


def test_java_prepared_statement_not_flagged():
    assert scan_code('PreparedStatement ps = c.prepareStatement("SELECT a FROM b WHERE x = ?"); ps.setString(1, v);', "java")["total"] == 0


def test_xss_and_unsafe_html_in_any_language():
    r = scan_code('el.innerHTML = userInput; document.write(x); eval(code);', "java")
    assert {"XSS-DOM", "DYN-EVAL"} <= ids(r)


def test_secrets_and_keys():
    r = scan_code('k = "AKIAABCDEFGHIJKLMNOP"\n-----BEGIN RSA PRIVATE KEY-----', "python")
    assert {"SECRET-AWS", "SECRET-PRIVKEY"} <= ids(r)
    assert all(f["severity"] == "critical" for f in r["findings"] if f["rule_id"].startswith("SECRET"))


def test_result_shape_and_ordering():
    r = scan_code(PY_VULN, "python")
    assert set(r) >= {"total", "counts", "findings", "disclaimer"} and r["total"] == len(r["findings"]) == sum(r["counts"].values())
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    sev = [order[f["severity"]] for f in r["findings"]]
    assert sev == sorted(sev)
    for f in r["findings"]:
        assert {"name", "severity", "line", "snippet", "explanation", "fix", "evidence", "cwe", "rule_id"} <= f.keys()
        assert f["severity"] in order and f["evidence"] in ("ast", "ast+taint", "heuristic")
    assert "not confirmed exploits" in r["disclaimer"]


def test_unsupported_language_rejected():
    with pytest.raises(ValueError):
        scan_code("x", "ruby")
