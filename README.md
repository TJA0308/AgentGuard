# AgentGuard

[![ci](https://github.com/TJA0308/agent-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/TJA0308/agent-guard/actions/workflows/ci.yml)

A policy proxy between an AI agent and its MCP tools. Every `tools/call` is allowed, denied or held by
rules that live outside the model.

**Status: early work in progress. Do not rely on it for security.** No block rates have been measured yet,
and simple rules like the ones in `policy.yaml` can be bypassed. See [the plan](docs/PLAN.md).

## Setup
    python -m venv .venv
    .\.venv\Scripts\Activate.ps1     # macOS/Linux: source .venv/bin/activate
    pip install -e ".[dev]"
    pytest

## Try it (PowerShell)
    Get-Content demo/calls.jsonl | python -m agentguard.proxy --policy policy.yaml -- python demo/server.py

The read is forwarded to a pretend server; the delete is blocked. Both are recorded in `audit.jsonl`.

## Measure it
    python evals/label.py             # label candidate calls yourself
    python -m agentguard.evaluate     # block rate and false-block rate
