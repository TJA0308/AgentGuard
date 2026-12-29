"""Run demo/fs_client.py and draw its real output as an animation: python demo/record.py"""

import subprocess
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    run = subprocess.run([sys.executable, str(ROOT / "demo" / "fs_client.py")], capture_output=True,
                         encoding="utf-8", check=True)
    lines = [("#8b949e", "$ python demo/fs_client.py")]
    for line in run.stdout.splitlines():
        if " -> " not in line:  # skip the long list of tool names
            continue
        call, answer = line.split(" -> ", 1)
        lines.append(("#e6edf3", f"> {call}"))
        lines.append(("#ff7b72" if "blocked" in answer else "#7ee787", f"  {answer}"))
    rows = "".join(
        f'<text x="20" y="{34 + 26 * i}" fill="{colour}" style="animation-delay:{i * 0.9:.1f}s">{escape(text)}</text>'
        for i, (colour, text) in enumerate(lines))
    height = 34 + 26 * len(lines)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="700" height="{height}" viewBox="0 0 700 {height}">'
           "<style>text{font:14px Consolas,Menlo,monospace;white-space:pre;opacity:0;"
           "animation:show .3s forwards}@keyframes show{to{opacity:1}}</style>"
           f'<rect width="700" height="{height}" rx="8" fill="#0d1117"/>{rows}</svg>\n')
    (ROOT / "docs" / "demo.svg").write_text(svg, encoding="utf-8", newline="\n")
    print(run.stdout)


if __name__ == "__main__":
    main()
