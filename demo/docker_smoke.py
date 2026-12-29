"""Check the container: docker build -t agentguard . && python demo/docker_smoke.py"""

import tempfile
from pathlib import Path

from fs_client import Client


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        work.chmod(0o755)  # the container runs as a different user
        (work / "notes.txt").write_text("hello from the sandbox\n", encoding="utf-8")
        (work / ".env").write_text("API_KEY=fake-demo-value\n", encoding="utf-8")
        client = Client(["docker", "run", "-i", "--rm", "-v", f"{work}:/work", "agentguard"])
        client.start()
        for name, expected in [("notes.txt", "hello from the sandbox"), (".env", "secrets file")]:
            params = {"name": "read_text_file", "arguments": {"path": f"/work/{name}"}}
            text = client.request("tools/call", params)["result"]["content"][0]["text"]
            print(name, "->", text.strip())
            assert expected in text, text
        client.close()


if __name__ == "__main__":
    main()
