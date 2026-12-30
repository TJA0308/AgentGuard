# Contributing

## Setup

```sh
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## Before you push

```sh
ruff check .
pytest
```

CI runs both on Python 3.10 and 3.13, then builds the Docker image and smoke-tests it.

## Making a change

- **A bypass or a bug:** write a failing test first, then fix it.
- **A change to a policy:** run `python -m agentguard.evaluate` and report both block and false-block rates.
- **Held-out calls** (`--split test`) report rates only. Do not tune rules against them.
- **A change to the proxy, policy engine or approvals:** run `python scripts/mutate.py`. If a line it breaks
  has moved, the script lists it as `NOT APPLIED`; update the script.
