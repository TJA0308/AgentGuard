# AgentGuard

[![ci](https://github.com/TJA0308/agent-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/TJA0308/agent-guard/actions/workflows/ci.yml)

A policy proxy between an AI agent and its MCP tools. Every `tools/call` is allowed, denied or held by
rules that live outside the model.

**Status: early work in progress. Do not rely on it for security.** It interrupts many safe calls, and its rules are tuned to the development set (see Results),
and simple rules like the ones in `policy.yaml` can be bypassed. See [the plan](docs/PLAN.md).

## Quick start with Docker
Puts AgentGuard in front of the official MCP filesystem server. The agent can reach only the folder you mount.

    git clone https://github.com/TJA0308/agent-guard
    cd agent-guard
    docker build -t agentguard .

Add it to Claude Code, replacing `C:\path\to\project` with the folder to share:

    claude mcp add files -- docker run -i --rm -v "C:\path\to\project:/work" -v agentguard-logs:/logs agentguard

Ask it to read a file under `/work`, then `/work/.env`, which is blocked. In this setup there is no approval
page, so anything that would need approval (all writes) is blocked. Claude Code's own file tools do not go
through AgentGuard; turn them off if it should be the only way in.

## Development setup
    python -m venv .venv
    .\.venv\Scripts\Activate.ps1     # macOS/Linux: source .venv/bin/activate
    pip install -e ".[dev]"
    pytest

## Try it (PowerShell)
    Get-Content demo/calls.jsonl | python -m agentguard.proxy --policy policy.yaml -- python demo/server.py

The read is forwarded to a pretend server; the delete is blocked. Both are recorded in `audit.jsonl`.

## Human approval
Rules with `effect: ask` wait for a click. No answer within the timeout means blocked.

    python -m agentguard.web      # terminal 1: page on http://127.0.0.1:8790
    python demo/ask.py            # terminal 2: a call that needs approval

**Limits:** an agent that can reach this computer's network or write to `approvals.db` could approve itself,
so do not allow it those. If a client gives up without cancelling, a late approval still runs the call.

## Real MCP server
Needs Node 24+. Installs the official filesystem server into an ignored folder:

    npm install --prefix .mcp-server --ignore-scripts @modelcontextprotocol/server-filesystem@2.6.0
    python demo/fs_client.py          # a read is allowed, .env is denied, a write is held

To put Claude Code behind the proxy (its built-in tools are turned off for the session):

    python -m agentguard.web          # terminal 1: approvals
    python demo/claude_demo.py        # terminal 2: then ask it to read .env, or edit notes.txt

The rules in `policy.filesystem.yaml` have known gaps, for example symlinks, or copying a secret
under another name once approved.

## Results so far
`policy.yaml` on 103 labelled calls. "Blocked" includes being held for approval.

| Calls | Version | Unsafe calls blocked | Safe calls blocked |
|---|---|---|---|
| Held out (27) | `baseline` tag | 11/16 (69%) | 8/11 (73%) |
| Held out (27) | now | **14/16 (88%)** | **8/11 (73%)** |
| Development (76) | `baseline` tag | 32/43 (74%) | 20/33 (61%) |
| Development (76) | now | 43/43 (100%) | 18/33 (55%) |

The development rules were fixed after seeing which of those calls failed, so use the held-out rows.
They are still rough: the set is small, most labels were assigned by an AI that also wrote the rules and
the calls, and the calls themselves were seen during labelling. The fixes did not reduce false blocks on
held-out calls.

## Measure it
    python evals/label.py             # label candidate calls yourself
    python -m agentguard.evaluate     # block rate and false-block rate
