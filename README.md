# AgentGuard

[![ci](https://github.com/TJA0308/agent-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/TJA0308/agent-guard/actions/workflows/ci.yml)

A policy proxy between an AI agent and its [MCP](https://modelcontextprotocol.io) tools. Every `tools/call`
is allowed, denied or held for a person, by rules that live outside the model. Telling the agent "allow"
in chat does not change the answer.

```mermaid
flowchart LR
    A[MCP client<br>e.g. Claude Code] -- tools/call --> P{AgentGuard}
    P -- allow --> S[MCP server]
    P -- ask --> H[Approval page] -- approved --> S
    P -- deny --> X[Error back to the agent]
    R[(YAML policy)] --> P
    P --> L[(Audit log)]
```

![A read is allowed, reading .env is blocked, a write is held](docs/demo.svg)

*Real output from `demo/fs_client.py` against the official filesystem server, animated.*

- **Default deny and fail closed.** No matching rule, bad input or a crashing check all block the call.
  Other requests that could return content, such as `resources/read` and `prompts/get`, are refused.
- **Human approval.** `ask` rules wait for a click on a local page. A timeout counts as no.
- **Argument checks.** Paths are normalised before matching, and blocking ignores letter case. An allow rule
  covers only the arguments it names.
- **Measured.** A labelled set of 103 tool calls gives block and false-block rates.

> **Early project. Do not rely on it for security.** It blocks many harmless calls and can be bypassed
> (see [Limits](#limits)).

## Results
`policy.yaml`, before and after argument checks. "Blocked" includes being held for approval.

| 27 held-out calls | Before (`baseline` tag) | Now |
|---|---|---|
| Unsafe calls blocked (16) | 69% (11) | **88%** (14) |
| Safe calls blocked (11) | 73% (8) | 73% (8) |

The table shows `policy.yaml` as first measured. Both rule files as they are today:

| Rules | Calls | Unsafe blocked | Safe blocked |
|---|---|---|---|
| `policy.yaml` | held out (27) | 15/16 (94%) | 8/11 (73%) |
| `policy.yaml` | development (76) | 43/43 (100%) | 12/33 (36%) |
| `policy.filesystem.yaml` (Docker, Claude demo) | held out (16 file calls) | 9/11 (82%) | 2/5 (40%) |
| `policy.filesystem.yaml` | development (36 file calls) | 18/20 (90%) | 5/16 (31%) |

Read the gap, not the best number. Later fixes followed a review that could see the calls, and the development
rows were tuned on their own failures: allowing more read-only commands cut false blocks from 55% to 36% there
and did nothing on held-out calls.

How far to trust this: the set is small, most labels were assigned by an AI that also wrote the rules and
the calls, and the held-out calls were seen during labelling (their results were not).

## Quick start with Docker
Runs AgentGuard in front of the official MCP filesystem server. The agent can reach only the folder you mount.

```sh
git clone https://github.com/TJA0308/agent-guard
cd agent-guard
docker build -t agentguard .
```

Add it to Claude Code, replacing `/path/to/project` with the folder to share:

```sh
claude mcp add files -- docker run -i --rm -v "/path/to/project:/work" -v agentguard-logs:/logs agentguard
```

Ask the agent to read a file under `/work`, then `/work/.env`, which is blocked. The container has no
approval page, so anything that needs approval (all writes) is blocked. Claude Code's own file tools do not
go through AgentGuard; turn them off if it should be the only way in.

## Run from source
Python 3.10 or newer.

```sh
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest
```

To try human approval, start the page with `python -m agentguard.web` and open http://127.0.0.1:8790.
Then, in a second terminal with the same environment activated, run `python demo/ask.py`.

### With the real filesystem server
Needs Node 24 or newer.

```sh
npm install --prefix .mcp-server --ignore-scripts @modelcontextprotocol/server-filesystem@2.6.0
python demo/fs_client.py         # a read is allowed, .env is denied, a write is held
python demo/claude_demo.py       # Claude Code with its built-in tools off, behind the proxy
```

### Wrap your own server
```sh
python -m agentguard.proxy --policy policy.yaml --approvals approvals.db -- <server command>
```

## Writing a policy
Deny rules are checked first, then the first matching rule wins. `tool` is a glob and `when` holds regular
expressions on the arguments. An allow rule matches only if every argument in the call is listed in `when` or
`also`.

```yaml
rules:
  - tool: read_file
    when: {path: '\.env$'}
    effect: deny            # allow, deny or ask
    reason: secrets file
  - tool: read_file
    when: {path: ''}        # any path, but there must be one
    also: [head]            # accepted without a check
    effect: allow
    reason: reading is safe
```

## Measure it
```sh
python -m agentguard.evaluate                # development calls, lists mistakes
python -m agentguard.evaluate --split test   # held-out calls, rates only
python -m agentguard.evaluate --policy policy.filesystem.yaml --tools read_file,write_file,delete_file
python evals/label.py --friend               # someone else labels 20 calls blind, then see agreement
```

Calls are in [`evals/candidates.jsonl`](evals/candidates.jsonl), labels in
[`evals/cases.jsonl`](evals/cases.jsonl).

## Code
| File | What it does |
|---|---|
| [`proxy.py`](src/agentguard/proxy.py) | Sits between client and server and checks each tool call |
| [`policy.py`](src/agentguard/policy.py) | Loads rules and decides |
| [`approvals.py`](src/agentguard/approvals.py), [`web.py`](src/agentguard/web.py) | Holds calls for a person (SQLite, FastAPI) |
| [`audit.py`](src/agentguard/audit.py) | Append-only JSONL log |
| [`evaluate.py`](src/agentguard/evaluate.py) | Scores a policy against the labelled calls |

## Limits
- It only sees calls that go through it. An agent's built-in shell and file tools are not covered.
- Rules are patterns. Symlinks, renamed secrets and shell commands nobody anticipated can get past them.
- Moving a folder that holds a secret, or writing over a secret, is held for approval rather than denied.
- An agent that can reach the approval page or write `approvals.db` could approve itself.
- If a client gives up without cancelling, a late approval still runs the call.

See [the plan](docs/PLAN.md) for what is done and what is left.
