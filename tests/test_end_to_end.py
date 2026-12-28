import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_demo_forwards_the_read_and_blocks_the_delete(tmp_path):
    log = tmp_path / "audit.jsonl"
    command = [sys.executable, "-m", "agentguard.proxy", "--policy", "policy.yaml", "--log", str(log)]
    done = subprocess.run(
        [*command, "--", sys.executable, "demo/server.py"],
        input=(ROOT / "demo/calls.jsonl").read_bytes(),
        capture_output=True,
        cwd=ROOT,
        timeout=30,
        check=True,
    )
    replies = {r["id"]: r["result"] for r in map(json.loads, done.stdout.splitlines())}
    assert "(pretend) ran read_file" in replies[1]["content"][0]["text"]
    assert replies[2]["isError"]
    assert [json.loads(line)["effect"] for line in log.read_text().splitlines()] == ["allow", "deny"]
