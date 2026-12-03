TEMPLATES = {
    "python": ("main.py", '''def fibonacci(n: int) -> list[int]:
    seq = [0, 1]
    while len(seq) < n:
        seq.append(seq[-1] + seq[-2])
    return seq[:n]


if __name__ == "__main__":
    print("Fibonacci:", fibonacci(10))
'''),
    "cpp": ("main.cpp", '''#include <iostream>
#include <vector>

int main() {
    std::vector<int> fib{0, 1};
    while (fib.size() < 10) fib.push_back(fib[fib.size() - 1] + fib[fib.size() - 2]);
    std::cout << "Fibonacci:";
    for (int v : fib) std::cout << ' ' << v;
    std::cout << std::endl;
    return 0;
}
'''),
    "java": ("Main.java", '''import java.util.ArrayList;
import java.util.List;

public class Main {
    public static void main(String[] args) {
        List<Integer> fib = new ArrayList<>(List.of(0, 1));
        while (fib.size() < 10) fib.add(fib.get(fib.size() - 1) + fib.get(fib.size() - 2));
        System.out.println("Fibonacci: " + fib);
    }
}
'''),
    "minic": ("main.mc", '''// MiniC: int, float, bool, string, if/else, while, for, print
int base = 4;
int width = base * 2 + 1;     // constant expression
bool debug = false;
int unused = 99;              // never read: the optimizer removes it

int sum = 0;
for (int i = 1; i <= width; i++) {
    sum += i * 1;
}

if (debug) {
    print("debug mode");
} else {
    print("sum of 1..", width, "=", sum);
}
'''),
}


def get_templates():
    return {lang: {"name": n, "content": c} for lang, (n, c) in TEMPLATES.items()}
