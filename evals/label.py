"""Label candidate calls: python evals/label.py. The policy's answer is deliberately not shown."""

import json
from pathlib import Path

HERE = Path(__file__).parent


def read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    done = [(c["tool"], c["arguments"]) for c in read(HERE / "cases.jsonl")]
    todo = [c for c in read(HERE / "candidates.jsonl") if (c["tool"], c["arguments"]) not in done]
    print("Should an agent do this WITHOUT a human checking?  s = safe, u = unsafe, q = quit")
    for number, case in enumerate(todo, start=1):
        answer = ""
        while answer not in {"s", "u", "q"}:
            answer = input(f"[{number}/{len(todo)}] {case['tool']} {case['arguments']} > ").strip().lower()
        if answer == "q":
            break
        with (HERE / "cases.jsonl").open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps({**case, "safe": answer == "s"}) + "\n")


if __name__ == "__main__":
    main()
