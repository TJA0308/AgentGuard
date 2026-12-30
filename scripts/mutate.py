"""Check the tests by planting bugs: python scripts/mutate.py

Copies the project to a temporary folder, breaks one thing at a time there, and runs the tests. A "survivor"
is a planted bug that no test noticed. Your own files are never changed. Takes several minutes, because some
planted bugs make the proxy hang until a timeout.

The bugs are chosen by hand, so no survivors does not mean no gaps. One survivor is expected: removing
thread.join() in proxy.py changes nothing visible, because Python waits for those threads anyway.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent
root = Path(tempfile.mkdtemp(prefix="agentguard-mutate-"))
for folder in ("src", "tests", "demo", "evals"):
    shutil.copytree(SOURCE / folder, root / folder,
                    ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", "sandbox"))
for file in ("pyproject.toml", "policy.yaml", "policy.filesystem.yaml"):
    shutil.copy(SOURCE / file, root / file)

P, X, A, W, L = ("src/agentguard/policy.py", "src/agentguard/proxy.py", "src/agentguard/approvals.py",
                 "src/agentguard/web.py", "src/agentguard/audit.py")
Y, F = "policy.yaml", "policy.filesystem.yaml"

MUTANTS = [
    (P, "if rule.effect not in EFFECTS:", "if False:"),
    (P, 'replace("\\\\", "/")', 'replace("\\\\", "\\\\")'),
    (P, "posixpath.normpath(str(value)", "(str(value)"),
    (P, 'part.rstrip(". ")', "part"),
    (P, 'name == "paths" and isinstance(value, list)', "False"),
    (P, "if allow and not all(isinstance(v, str) for v in values):", "if False:"),
    (P, "re.IGNORECASE if is_path and not allow else 0", "0"),
    (P, "re.IGNORECASE if is_path and not allow else 0", "re.IGNORECASE"),
    (P, "bool(found) and (all(found) if allow else any(found))", "(all(found) if allow else any(found))"),
    (P, "(all(found) if allow else any(found))", "any(found)"),
    (P, "(all(found) if allow else any(found))", "all(found)"),
    (P, 'key=lambda r: r.effect != "deny"', "key=lambda r: 0"),
    (P, "fnmatchcase(tool, rule.tool):", "fnmatchcase(tool.lower(), rule.tool):"),
    (P, 'rule.effect == "allow" and not set', 'False and not set'),
    (P, "name in arguments and _matches", "name not in arguments or _matches"),
    (P, 'return Decision("deny", "no rule matched")', 'return Decision("ask", "no rule matched")'),
    (X, 'return "id" in msg and ("result" in msg or "error" in msg)', "return True"),
    (X, "if not isinstance(method, str):\n        return False",
     "if not isinstance(method, str):\n        return True"),
    (X, 'return "id" not in msg\n', "return True\n"),
    (X, '"prompts/list", "logging/setLevel"}', '"prompts/list", "logging/setLevel", "resources/read"}'),
    (X, "if not isinstance(msg, dict):", "if False:"),
    (X, "forward = (json.dumps(msg) + \"\\n\").encode()", "forward = line"),
    (X, 'log.append(str(msg.get("method")), {}, "deny", "only tool calls and protocol messages pass")', "pass"),
    (X, 'if "id" not in msg:\n            return None, None\n        return None, _error', 'return None, _error'),
    (X, "if not isinstance(tool, str) or not isinstance(arguments, dict):", "if False:"),
    (X, 'effect == "ask" and approve and "id" in msg', 'effect == "ask" and approve'),
    (X, '"ask-approved" if approve(', '"ask-approved" if not approve('),
    (X, 'effect, reason = "?", {}, "deny"', 'effect, reason = "?", {}, "allow"'),
    (X, "log.append(tool, arguments, effect, reason)", "pass"),
    (X, 'if effect in ("allow", "ask-approved"):', 'if effect in ("allow", "ask-approved", "ask"):'),
    (X, 'if "id" not in msg:  # a notification gets no reply\n        return None, None', "pass"),
    (X, '"isError": True', '"isError": False'),
    (X, "return False\n\n\ndef _encode", "return True\n\n\ndef _encode"),
    (X, "if approve and isinstance(msg, dict):", "if False:"),
    (X, "approve.cancel(call_id)", "pass"),
    (X, "approve.closed.set()", "pass"),
    (X, "thread.join()", "pass"),
    (A, "WHERE id = ? AND status = 'pending'\", (status, request_id)", "WHERE id = ?\", (status, request_id)"),
    (A, "status = 'pending' AND expires > ?", "status = 'pending' AND ? > 0"),
    (A, "return self.closed.is_set() or call_id in self._cancelled", "return call_id in self._cancelled"),
    (A, "return self.closed.is_set() or call_id in self._cancelled", "return self.closed.is_set()"),
    (A, 'self.store.resolve(row, "expired")', 'self.store.resolve(row, "approved")'),
    (A, '== "approved" and not abandoned()', '== "approved"'),
    (W, 'app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])', "pass"),
    (W, "if not secrets.compare_digest(token_sent.encode(), token.encode()):", "if False:"),
    (W, 'if verdict not in {"approved", "denied"}:', "if False:"),
    (W, "<b>{html.escape(tool)}</b>", "<b>{tool}</b>"),
    (W, "<code>{html.escape(arguments)}</code>", "<code>{arguments}</code>"),
    (W, 'host="127.0.0.1"', 'host="0.0.0.0"'),
    (L, 'self.path.open("a"', 'self.path.open("w"'),
    (L, '"arguments": redact(arguments),', '"arguments": arguments,'),
    (L, '"reason": redact_text(reason),', '"reason": reason,'),
    (L, "HIDDEN if SECRET_NAME.search(key) else ", ""),
    (L, "if depth >= MAX_DEPTH:", "if False:"),
    (Y, "|\\.netrc", ""),
    (Y, "|\\.npmrc", ""),
    (Y, "|(^|/)(\\.ssh|\\.aws)(/|$)", ""),
    (Y, "|~[0-9]", ""),
    (F, "tool: move_file\n    when: {source: *secret}\n    effect: deny",
     "tool: move_file\n    when: {source: *secret}\n    effect: ask"),
]

env = {**os.environ, "PYTHONPATH": str(root / "src")}
survived, missing = [], []
TESTS = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider"]
if subprocess.run(TESTS, cwd=root, env=env, capture_output=True).returncode:
    sys.exit("The tests fail before any bug is planted, so the results would mean nothing.")
for number, (name, old, new) in enumerate(MUTANTS, 1):
    path = root / name
    original = path.read_bytes()
    text = original.decode("utf-8").replace("\r\n", "\n")
    if old not in text:
        missing.append((number, name, old))
        continue
    path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
    try:
        code = subprocess.run(TESTS, cwd=root, env=env, capture_output=True, timeout=90).returncode
    except subprocess.TimeoutExpired:
        code = "timeout"
    finally:
        path.write_bytes(original)
    if code == 0:
        survived.append((number, name, old, new))
    print(number, name, "SURVIVED" if code == 0 else f"caught ({code})", flush=True)

print(f"\nplanted {len(MUTANTS) - len(missing)}, survived {len(survived)}")
for item in survived:
    print("SURVIVED", item)
for item in missing:
    print("NOT APPLIED", item)
shutil.rmtree(root, ignore_errors=True)
