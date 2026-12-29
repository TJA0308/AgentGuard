import os
import subprocess
import sys


def test_server_started_by_bare_script_name(tmp_path):
    """Tools like npx are script files on Windows, so the proxy must find them on PATH."""
    if sys.platform == "win32":
        (tmp_path / "fake-server.cmd").write_text("@echo started\n")
    else:
        script = tmp_path / "fake-server"
        script.write_text("#!/bin/sh\necho started\n")
        script.chmod(0o755)
    policy = tmp_path / "policy.yaml"
    policy.write_text("rules: []\n")
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}"}
    command = [sys.executable, "-m", "agentguard.proxy", "--policy", str(policy), "--log", str(tmp_path / "a.jsonl")]
    result = subprocess.run([*command, "--", "fake-server"], input="", capture_output=True, text=True, env=env,
                            timeout=30)
    assert result.stdout.strip() == "started"
