# AgentGuard

[![ci](https://github.com/TJA0308/AgentGuard/actions/workflows/ci.yml/badge.svg)](https://github.com/TJA0308/AgentGuard/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

A policy proxy between an AI agent and its [MCP](https://modelcontextprotocol.io) tools. Every `tools/call`
is allowed, denied or held for a person, by rules that live outside the model. Telling the agent "allow"
in chat does not change the answer.

![A read is allowed, reading .env is blocked, a write is held](docs/demo.svg)

*Real output from `demo/fs_client.py` against the official filesystem server, animated.*

> **Early project. Do not rely on it for security.** It blocks many harmless calls and can be bypassed
> (see [Limits](#limits)).

**[Case study](docs/CASE-STUDY.md):** the bypasses a review found, and the bugs the tests missed.

**Contents:** [How it works](#how-it-works) · [Quick start](#quick-start) · [Usage](#usage) ·
[Writing a policy](#writing-a-policy) · [Results](#results) · [Development](#development) · [Limits](#limits)

## How it works

```mermaid
flowchart LR
    A[MCP client<br>e.g. Claude Code] -- tools/call --> P{AgentGuard}
    P -- allow --> S[MCP server]
    P -- ask --> H[Approval page] -- approved --> S
    P -- deny --> X[Error back to the agent]
    R[(YAML policy)] --> P
    P --> L[(Audit log)]
```

- **Default deny and fail closed.** No matching rule, bad input or a crashing check all block the call.
  Other requests that could return content, such as `resources/read` and `prompts/get`, are refused.
- **Human approval.** `ask` rules wait for a click on a local page. A timeout counts as no.
- **Argument checks.** Paths are normalised before matching, and blocking ignores letter case. An allow rule
  covers only the arguments it names.
- **Audit log.** Decisions are appended to a JSONL file.
- **Measured.** A labelled set of 103 tool calls gives block and false-block rates.

## Quick start

With Docker, AgentGuard runs in front of the official MCP filesystem server, and the agent can reach only the
folder you mount.

```sh
git clone https://github.com/TJA0308/AgentGuard
cd AgentGuard
docker build -t agentguard .
```

Add it to Claude Code, replacing `/path/to/project` with the folder to share:

```sh
claude mcp add files -- docker run -i --rm -v "/path/to/project:/work" -v agentguard-logs:/logs agentguard
```

Ask the agent to read a file under `/work`, then `/work/.env`, which is blocked. The container has no
approval page, so anything that needs approval (all writes) is blocked. Claude Code's own file tools do not
go through AgentGuard; turn them off if it should be the only way in.

## Usage

### Run from source

Python 3.10 or newer.

```sh
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[web]"
```

### Wrap an MCP server

```sh
agentguard --policy policy.yaml --approvals approvals.db -- <server command>
```

| Option | Default | Meaning |
|---|---|---|
| `--policy` | required | YAML rules to enforce |
| `--log` | `audit.jsonl` | Where decisions are logged. Recognisable secrets are redacted; others are written as sent |
| `--approvals` | none | SQLite file shared with the approval page. Without it, `ask` blocks |
| `--timeout` | `60` | Seconds to wait for a person |

### Approve calls

```sh
python -m agentguard.web --approvals approvals.db     # http://127.0.0.1:8790
python demo/ask.py                                    # second terminal: makes a call that waits for you
```

<img src="docs/approval-page.png" width="780" alt="Approval page: one call waiting with Approve and Deny buttons, above earlier decisions">

*The approval page, filled with sample calls.*

### Try it with the real filesystem server

Needs Node 24 or newer.

```sh
npm install --prefix .mcp-server --ignore-scripts @modelcontextprotocol/server-filesystem@2.6.0
python demo/fs_client.py         # a read is allowed, .env is denied, a write is held
python demo/claude_demo.py       # Claude Code with its built-in tools off, behind the proxy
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

Two complete policies are included: [`policy.yaml`](policy.yaml) for file and shell tools, and
[`policy.filesystem.yaml`](policy.filesystem.yaml) for the official filesystem server.

## Results

"Blocked" includes being held for approval. Held-out calls are ones the first fixes were not written against.

**The first fix, measured once on held-out calls** (`policy.yaml`, 27 calls):

| | Before (`baseline` tag) | After argument checks |
|---|---|---|
| Unsafe calls blocked (16) | 69% (11) | **88%** (14) |
| Safe calls blocked (11) | 73% (8) | 73% (8) |

**Both policies as they are today:**

| Policy | Calls | Unsafe blocked | Safe blocked |
|---|---|---|---|
| `policy.yaml` | held out (27) | 16/16 (100%) | 8/11 (73%) |
| `policy.yaml` | development (76) | 43/43 (100%) | 13/33 (39%) |
| `policy.filesystem.yaml` | held out (16 file calls) | 10/11 (91%) | 2/5 (40%) |
| `policy.filesystem.yaml` | development (36 file calls) | 18/20 (90%) | 5/16 (31%) |

How to read them:

- **88% is the cleaner held-out figure.** Later rules were added after the held-out calls had been seen, so 100%
  is not independent evidence.
- **Development numbers flatter the rules.** They were tuned on their own failures. Allowing more read-only
  commands cut false blocks there from 55% to 36% and did nothing on held-out calls. Making `git diff` ask,
  because it prints file contents, then raised them to 39%.
- **The set is small and not independently labelled.** Most labels were assigned by an AI that also wrote the
  rules and the calls, and the held-out calls were seen during labelling (their results were not).

Reproduce them:

```sh
python -m agentguard.evaluate                # development calls, lists mistakes
python -m agentguard.evaluate --split test   # held-out calls, rates only
python -m agentguard.evaluate --policy policy.filesystem.yaml --tools read_file,write_file,delete_file
python evals/label.py --friend               # someone else labels 20 calls blind, then see agreement
```

Calls are in [`evals/candidates.jsonl`](evals/candidates.jsonl), labels in
[`evals/cases.jsonl`](evals/cases.jsonl).

## Development

```sh
pip install -e ".[dev]"
ruff check .
pytest
python scripts/mutate.py     # plants bugs in a copy and reports any the tests miss (several minutes)
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for how changes are made.

| Path | What it does |
|---|---|
| [`src/agentguard/proxy.py`](src/agentguard/proxy.py) | Sits between client and server and checks each tool call |
| [`src/agentguard/policy.py`](src/agentguard/policy.py) | Loads rules and decides |
| [`approvals.py`](src/agentguard/approvals.py), [`web.py`](src/agentguard/web.py) | Holds calls for a person (SQLite, FastAPI) |
| [`src/agentguard/audit.py`](src/agentguard/audit.py) | Append-only JSONL log, with recognisable secrets redacted |
| [`src/agentguard/evaluate.py`](src/agentguard/evaluate.py) | Scores a policy against the labelled calls |
| [`tests/`](tests), [`scripts/`](scripts) | Tests, and the planted-bug check on them |
| [`demo/`](demo), [`evals/`](evals) | Runnable demos, and the labelled calls |

## Limits

- It only sees calls that go through it. An agent's built-in shell and file tools are not covered.
- Rules are patterns. Symlinks, renamed secrets and shell commands nobody anticipated can get past them.
- Moving a folder that holds a secret, or writing over a secret, is held for approval rather than denied.
- An agent that can reach the approval page or write `approvals.db` could approve itself.
- If a client gives up without cancelling, a late approval still runs the call.
- Log redaction is pattern-based and will miss some secrets. The approval page and `approvals.db` show arguments
  in full, so a person can see what they are approving.
- Only the stdio transport is supported, not HTTP.

See [the plan](docs/PLAN.md) for what is done and what is left.

## License

[MIT](LICENSE)
