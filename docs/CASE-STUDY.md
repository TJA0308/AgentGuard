# Case study: what a passing build did not tell me

AgentGuard allows, denies or holds an AI agent's tool calls by rules outside the model. It was built with AI
assistance. This page covers what was wrong with it after it first looked finished.

## 1. The rules could be walked around

The tests passed, then a code review found ways to reach blocked content:

- Only `tools/call` was checked. Other requests that return content, such as `resources/read`, went through.
- An allow rule ignored arguments it did not mention, so an extra argument could change what a call did.
- An `ask` rule listed above a deny rule could turn a refusal into an approval prompt.

Each was reproduced as a failing test before it was fixed. The fixes are structural where possible: only listed
protocol messages pass, allow rules cover only the arguments they name, and deny rules are checked first
regardless of order.

Later probing found more of a simpler kind: private keys outside `.ssh/`, common secret files such as
`terraform.tfstate`, and `git diff` running without approval although it prints file contents.

**Takeaway:** a list of bad names is never complete. Default deny limits the damage for tools and commands, but
file reads are still allowed unless a name is recognised.

## 2. The tests passed when the code was broken

The next question was whether the tests would notice a bug. Breaking the code on purpose, one line at a time,
showed that **23 of 54 planted bugs went unnoticed**. Among them: ignoring a client's cancellation, and opening
the approval page to the network.

New tests closed those gaps, and the check is now a script, `scripts/mutate.py`. The bugs are chosen by hand,
so it shows the tests catch these, not that they catch everything.

## 3. The number that matters is not the best one

On 27 held-out calls, the first argument checks raised unsafe calls blocked from 69% to 88%. Safe calls blocked
stayed at 73%.

Later rules push the held-out figure to 100%, but they were added after those calls had been seen, so it is not
independent evidence. Allowing more read-only commands lowered false blocks on development calls and did nothing
on held-out ones. The labels were mostly assigned by the AI that helped write the rules.

## What is still weak

- Far too many safe calls are blocked for comfortable daily use.
- Nobody independent has written or labelled test calls.
- It has not been used on real work over time.
- It only sees MCP calls. An agent's built-in tools go around it.

Details and current figures are in the [README](../README.md#results).
