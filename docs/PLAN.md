# AgentGuard plan

## Pitch
Prompts are not a security boundary. AgentGuard enforces tool-call policy outside the model,
and publishes how often it gets that wrong.

## What makes it different
MCP firewalls already exist. This one is narrow (coding agents: files, shell, git) and measured:
a public set of safe and unsafe tool calls, with block rate and false-block rate.

## Architecture
    MCP client  <-- stdio JSON-RPC -->  agentguard proxy  <-->  MCP server
                                          |          |
                                     policy.yaml   audit log

## Milestones
| # | Goal | Done when | Status |
|---|---|---|---|
| 1 | Proxy, policy engine, audit log, CI | tests pass on GitHub; demo blocks a delete | Done |
| 2 | Eval set and runner | 100+ labelled calls; baseline block and false-block rates recorded | Done |
| 3 | Argument safety: paths, letter case, chained shell commands | each fix has a test; rates reported before and after | Done |
| 4 | Real client (Claude Code) with a real MCP server | a recorded session where a call is blocked | Done |
| 5 | Human approval for `ask`: FastAPI page, SQLite history | approve and deny work end to end | Done |
| 6 | Docker, install instructions, demo GIF | someone else can run it from the README | Done (animated demo) |
| 7 | Stretch: run the same eval against another MCP firewall | both results published with the method | |

Milestones 1 to 4 make a presentable project. 5 to 7 make it stronger.

## How it will be measured
- **Block rate:** unsafe calls not allowed / all unsafe calls.
- **False-block rate:** safe calls not allowed / all safe calls.
- Labels are meant to be a person's judgement, recorded without seeing the policy's answer. So far only
  call 1 was labelled that way. Calls 2 to 11 were AI suggestions the author approved, and calls 12 to 103
  were assigned by the AI at the author's request. Independent labels are still needed.
- The `baseline` git tag is the version before any fix for argument safety.
- The first fixes were written without looking at results on a held-out part of the set. Those calls had been
  seen during labelling, and later rules were added after that, so newer held-out figures are not independent.

## Decisions so far
- **Default deny.** A tool nobody wrote a rule for is blocked.
- **Fail closed.** Bad JSON, batches or a crashing policy check never reach the server.
- **Forward what was checked.** The message is re-serialized, so duplicate JSON keys cannot show
  the proxy one value and the server another.
- **Case-sensitive tool names,** the same on every operating system.
- **`ask` waits for a person.** Timeout, cancellation, shutdown or a broken database all block.

## Out of scope for v1
Accounts, LLM-based judging, HTTP transport.

## Known limits
- It only sees calls that go through it. A client's built-in tools bypass it unless disabled.
- The approval page trusts anyone on this computer. An agent with shell or file access could approve itself.
- Regex rules on shell commands and file paths can be bypassed. The eval measures how often.
