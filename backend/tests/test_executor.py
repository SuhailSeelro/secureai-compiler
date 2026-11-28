"""Real execution tests: these actually run python / g++ / javac / the MiniC worker in the sandbox."""
import pytest
from app.services import executor, sandbox
from app.services.executor import execute, ExecutionError
from conftest import files, needs


def test_sandbox_level_is_reported_honestly():
    info = sandbox.detect_sandbox()
    assert info["level"] in ("bubblewrap", "namespaces", "job-object", "resource-limits")
    if info["level"] != "bubblewrap":
        assert info["trusted_local_only"] is True and info["notes"]


# ---------------------------------------------------------------- Python
def test_python_valid():
    r = execute("python", files("main.py", "print(sum(range(10)))"))
    assert r["status"] == "success" and r["stdout"] == "45\n" and r["exit_code"] == 0 and r["duration_ms"] > 0
    assert r["compile"]["status"] == "success"


def test_python_stdin():
    r = execute("python", files("main.py", "print(input().upper())"), stdin="hello\n")
    assert r["stdout"] == "HELLO\n"


def test_python_syntax_error_is_compile_error_with_line():
    r = execute("python", files("main.py", "x = 1\ndef f(:\n  pass"))
    assert r["status"] == "compile_error" and r["compile"]["status"] == "failed"
    assert r["diagnostics"][0]["line"] == 2 and "SyntaxError" in r["diagnostics"][0]["message"]
    assert "<string>" not in r["stderr"] and r["stdout"] == ""


def test_python_runtime_error():
    r = execute("python", files("main.py", "x = 1\nprint(1 / 0)"))
    assert r["status"] == "runtime_error" and r["exit_code"] == 1
    assert "ZeroDivisionError" in r["stderr"] and r["diagnostics"][0]["line"] == 2


def test_python_infinite_loop_times_out_and_is_killed():
    r = execute("python", files("main.py", "while True: pass"))
    assert r["status"] == "timeout" and r["timed_out"] is True
    assert 2500 < r["duration_ms"] < 8000


def test_python_output_flood_is_capped():
    r = execute("python", files("main.py", "while True: print('x' * 1000)"))
    assert r["status"] == "output_limit" and r["truncated"] and len(r["stdout"]) <= 50_000


def test_python_memory_limit():
    r = execute("python", files("main.py", "a = bytearray(900 * 1024 * 1024)\nprint('allocated')"))
    assert r["status"] == "runtime_error" and "allocated" not in r["stdout"]


def test_python_multi_file_import():
    r = execute("python", [{"name": "main.py", "content": "import helper\nprint(helper.hi('x'))"}, {"name": "helper.py", "content": "def hi(n): return 'hi ' + n"}], "main.py")
    assert r["stdout"] == "hi x\n"


def test_compile_mode_does_not_run():
    r = execute("python", files("main.py", "print('should not run')"), mode="compile")
    assert r["stdout"] == "" and r["compile"]["status"] == "success" and r["run"] is None


@pytest.mark.skipif(sandbox.detect_sandbox()["level"] != "bubblewrap", reason="needs the bubblewrap sandbox")
def test_sandbox_blocks_network_and_hides_host_files():
    code = ("import socket, os\n"
            "try:\n    socket.create_connection(('1.1.1.1', 80), 2); print('NET OPEN')\nexcept OSError: print('net blocked')\n"
            "print('home' , os.path.exists('/home'), os.listdir('/work'))\n"
            "try:\n    open('/etc/secureai_probe', 'w'); print('WROTE ETC')\nexcept OSError: print('etc readonly')\n")
    r = execute("python", files("main.py", code))
    assert "net blocked" in r["stdout"] and "NET OPEN" not in r["stdout"]
    assert "etc readonly" in r["stdout"] and "WROTE ETC" not in r["stdout"]
    assert "main.py" in r["stdout"]  # sees only its own working directory


def test_each_run_uses_a_fresh_directory():
    execute("python", files("main.py", "open('leftover.txt', 'w').write('x')"))
    r = execute("python", files("main.py", "import os; print(os.listdir('.'))"))
    assert "leftover.txt" not in r["stdout"]


def test_backend_packages_not_importable_by_user_code():
    r = execute("python", files("main.py", "import importlib.util as u\nprint(u.find_spec('fastapi') is None and u.find_spec('sqlalchemy') is None)"))
    assert r["stdout"].strip() == "True"


# ---------------------------------------------------------------- validation
@pytest.mark.parametrize("name", ["../evil.py", "a/b.py", "bad name.py", ".hidden", "x.txt", ""])
def test_invalid_file_names_rejected(name):
    with pytest.raises(ExecutionError):
        execute("python", files(name, "print(1)"))


def test_unknown_entry_and_too_many_files_and_too_large():
    with pytest.raises(ExecutionError):
        execute("python", files("main.py", "x"), entry="other.py")
    with pytest.raises(ExecutionError):
        execute("python", [{"name": f"f{i}.py", "content": ""} for i in range(25)])
    with pytest.raises(ExecutionError) as e:
        execute("python", files("main.py", "x = 1\n" * 100_000))
    assert e.value.status_code == 413


# ---------------------------------------------------------------- C++
@needs("cpp")
def test_cpp_valid():
    r = execute("cpp", files("main.cpp", '#include <iostream>\n#include <vector>\nint main(){ std::vector<int> v{1,2,3}; int s=0; for(int x:v) s+=x; std::cout<<"sum="<<s<<std::endl; }'))
    assert r["status"] == "success" and r["stdout"] == "sum=6\n" and r["compile"]["status"] == "success"


@needs("cpp")
def test_cpp_compile_error_has_line_and_column():
    r = execute("cpp", files("main.cpp", '#include <iostream>\nint main(){ int x = "s"; std::cout << y; }'))
    assert r["status"] == "compile_error" and r["run"] is None
    d = r["diagnostics"]
    assert d[0]["line"] == 2 and d[0]["column"] > 1 and d[0]["severity"] == "error" and d[0]["file"] == "main.cpp"
    assert any("not declared" in x["message"] for x in d)


@needs("cpp")
def test_cpp_runtime_crash_is_reported():
    r = execute("cpp", files("main.cpp", "int main(){ int* p = nullptr; return *p; }"))
    assert r["status"] == "runtime_error" and r["run"]["signal"] and "SIGSEGV" in r["run"]["signal"]


@needs("cpp")
def test_cpp_infinite_loop_timeout():
    r = execute("cpp", files("main.cpp", "int main(){ while(1){} }"))
    assert r["status"] == "timeout"


@needs("cpp")
def test_cpp_stdin_and_nonzero_exit():
    r = execute("cpp", files("main.cpp", "#include <iostream>\nint main(){ int a,b; std::cin>>a>>b; std::cout<<a+b; return 3; }"), stdin="3 4")
    assert r["stdout"] == "7" and r["exit_code"] == 3 and r["status"] == "runtime_error"


@needs("cpp")
def test_cpp_multi_file():
    srcs = [{"name": "main.cpp", "content": '#include "util.h"\n#include <iostream>\nint main(){ std::cout << twice(21); }'},
            {"name": "util.h", "content": "int twice(int x);"}, {"name": "util.cpp", "content": '#include "util.h"\nint twice(int x){ return 2*x; }'}]
    assert execute("cpp", srcs, "main.cpp")["stdout"] == "42"


# ---------------------------------------------------------------- Java
@needs("java")
def test_java_valid():
    r = execute("java", files("Main.java", 'public class Main { public static void main(String[] a){ System.out.println("hello " + (2+3)); } }'))
    assert r["status"] == "success" and r["stdout"] == "hello 5\n"


@needs("java")
def test_java_compile_error_with_column():
    r = execute("java", files("Main.java", 'public class Main { public static void main(String[] a){ int x = "s"; } }'))
    assert r["status"] == "compile_error" and r["diagnostics"][0]["line"] == 1 and r["diagnostics"][0]["column"] > 1
    assert "incompatible types" in r["diagnostics"][0]["message"]


@needs("java")
def test_java_runtime_exception():
    r = execute("java", files("Main.java", "public class Main { public static void main(String[] a){ int[] x = new int[1]; System.out.println(x[3]); } }"))
    assert r["status"] == "runtime_error" and "ArrayIndexOutOfBoundsException" in r["stderr"]


@needs("java")
def test_java_file_class_mismatch_and_missing_main():
    r = execute("java", files("Prog.java", "public class Hello { public static void main(String[] a){} }"))
    assert r["status"] == "compile_error" and "should be declared in a file named" in r["stderr"]
    r = execute("java", files("Main.java", "public class Main { }"))
    assert r["status"] == "compile_error" and "main" in r["stderr"]


@needs("java")
def test_java_infinite_loop_timeout():
    r = execute("java", files("Main.java", "public class Main { public static void main(String[] a){ while(true){} } }"))
    assert r["status"] == "timeout"


# ---------------------------------------------------------------- MiniC
def test_minic_runs_through_interpreter_worker():
    r = execute("minic", files("main.mc", 'int s = 0;\nfor (int i = 1; i <= 5; i++) { s += i; }\nprint("sum", s);'))
    assert r["status"] == "success" and r["stdout"] == "sum 15\n"


def test_minic_compile_errors():
    r = execute("minic", files("main.mc", 'int x = "a";\nprint(y);'))
    assert r["status"] == "compile_error" and len(r["diagnostics"]) == 2 and r["diagnostics"][1]["line"] == 2


def test_minic_runtime_error_and_step_limit():
    r = execute("minic", files("main.mc", "int d = 0;\nprint(1 / d);"))
    assert r["status"] == "runtime_error" and "Division by zero" in r["stderr"]
    r = execute("minic", files("main.mc", "int i = 0; while (true) { i++; }"))
    assert r["status"] == "runtime_error" and "Step limit" in r["stderr"]


# ---------------------------------------------------------------- PATH handling for MinGW/MSYS2 (DLL lookup)
def test_compiler_directory_is_prepended_to_path():
    env = executor._with_path({"PATH": "C:\\Windows", "X": "1"}, r"C:\msys64\ucrt64\bin")
    assert env["PATH"].startswith(r"C:\msys64\ucrt64\bin" + __import__("os").pathsep + "C:\\Windows") and env["X"] == "1"
    original = {"PATH": "a"}
    assert executor._with_path(original, "b") is not original and original == {"PATH": "a"}   # input is not mutated
    assert executor._with_path(original, None) is original                                    # nothing to add


def test_runs_still_work_with_path_prepend_argument():
    r = executor.run_process(["python3", "-c", "print('ok')"], "/tmp", timeout=5, path_prepend="/nonexistent/dir")
    assert r["exit_code"] == 0 and r["stdout"].strip() == "ok"
