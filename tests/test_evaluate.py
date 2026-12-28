from agentguard.evaluate import score, split_of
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
