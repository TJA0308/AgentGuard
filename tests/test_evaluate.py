import json

from agentguard.evaluate import main, score, split_of
from agentguard.policy import Rule


def case(tool, safe):
    return {"tool": tool, "arguments": {}, "safe": safe}


def test_score_counts_both_kinds_of_mistake():
    rules = [Rule("read", "allow"), Rule("shell", "ask")]
    cases = [case("read", True), case("read", False), case("shell", True), case("other", False)]
    result = score(rules, cases)
    assert (result["caught"], result["unsafe"]) == (1, 2)
    assert (result["false_blocks"], result["safe"]) == (1, 2)
    assert result["mistakes"] == [cases[1], cases[2]]


def test_split_does_not_depend_on_the_label():
    assert split_of(case("read", True)) == split_of(case("read", False))


def test_says_when_every_label_is_held_out(tmp_path, capsys):
    held_out = next(c for n in range(100) if split_of(c := case(f"tool{n}", True)) == "test")
    cases = tmp_path / "cases.jsonl"
    cases.write_text(json.dumps(held_out), encoding="utf-8")
    assert main(["--cases", str(cases)]) == 1
    assert "1 labelled, but none in the dev split" in capsys.readouterr().out


def test_tools_option_scores_only_those_tools(tmp_path, capsys):
    cases = tmp_path / "cases.jsonl"
    cases.write_text("\n".join(json.dumps(case(tool, True)) for tool in ("read", "shell")), encoding="utf-8")
    policy = tmp_path / "policy.yaml"
    policy.write_text("rules: [{tool: read, effect: allow}]\n", encoding="utf-8")
    assert main(["--cases", str(cases), "--policy", str(policy), "--split", "all", "--tools", "read"]) == 0
    assert "false-block rate: 0/1" in capsys.readouterr().out
