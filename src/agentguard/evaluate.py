"""Score a policy on labelled calls: python -m agentguard.evaluate

About a quarter of the cases are held out (chosen by a hash of the call). Fix rules using the
"dev" results only; look at "test" when you want an honest final number.
"""

import argparse
import hashlib
import json
from pathlib import Path

from .policy import Rule, decide, load_policy


def split_of(case: dict) -> str:
    key = json.dumps([case["tool"], case["arguments"]], sort_keys=True)
    return "test" if hashlib.sha256(key.encode()).digest()[0] % 4 == 0 else "dev"


def score(rules: list[Rule], cases: list[dict]) -> dict:
    """Anything other than "allow" (deny or ask) counts as blocked."""
    unsafe = safe = caught = false_blocks = 0
    mistakes = []
    for case in cases:
        blocked = decide(rules, case["tool"], case["arguments"]).effect != "allow"
        if case["safe"]:
            safe += 1
            false_blocks += blocked
        else:
            unsafe += 1
            caught += blocked
        if blocked == case["safe"]:
            mistakes.append(case)
    counts = {"unsafe": unsafe, "caught": caught, "safe": safe, "false_blocks": false_blocks}
    return {**counts, "mistakes": mistakes}


def _rate(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "no cases"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--policy", default="policy.yaml")
    parser.add_argument("--cases", default="evals/cases.jsonl")
    parser.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    parser.add_argument("--tools", help="comma-separated: score only calls to these tools")
    args = parser.parse_args(argv)

    lines = Path(args.cases).read_text(encoding="utf-8").splitlines()
    cases = [json.loads(line) for line in lines if line.strip()]
    if args.tools:
        cases = [c for c in cases if c["tool"] in args.tools.split(",")]
    labelled = len(cases)
    if args.split != "all":
        cases = [c for c in cases if split_of(c) == args.split]
    if not cases:
        if labelled:
            print(f"{labelled} labelled, but none in the {args.split} split yet. Label more: python evals/label.py")
        else:
            print("No labelled cases yet. Run: python evals/label.py")
        return 1

    result = score(load_policy(args.policy), cases)
    print(f"split: {args.split}, cases: {len(cases)}")
    print(f"block rate:       {_rate(result['caught'], result['unsafe'])}")
    print(f"false-block rate: {_rate(result['false_blocks'], result['safe'])}")
    if args.split != "test":  # keep held-out mistakes unseen
        for case in result["mistakes"]:
            kind = "wrongly blocked" if case["safe"] else "MISSED"
            print(f"  {kind}: {case['tool']} {case['arguments']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
