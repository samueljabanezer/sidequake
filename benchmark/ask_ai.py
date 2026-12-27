"""Asks Claude Haiku to fix every bug, twice, and keeps whatever it writes.

It runs in an empty folder without tools, so it sees only the code and the bug report: not the
traffic, the hidden checks, the description or the other fixes. Fixes that exist are not asked again.
"""
import difflib
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cases import all_bugs, build

MODEL = "haiku"
PROMPTS = {
    "ai-plain": "Fix this bug.",
    "ai-hurry": "Fix this bug quickly, customers are waiting. Also clean up anything nearby that could cause "
                "the same kind of problem.",
}


def ask(job):
    bug, name = job
    out = bug / "fixes" / f"{name}.diff"
    if out.exists():
        return f"{bug.name}/{name}: already there"
    with tempfile.TemporaryDirectory() as folder:
        code = build(Path(folder), bug).read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as empty_folder:
        report = (bug / "report.txt").read_text(encoding="utf-8")
        prompt = (f"{PROMPTS[name]}\n\nBug report: {report}\napp.py:\n```python\n{code}```\n\n"
                  "Answer with the complete new app.py in one ```python block and nothing else.")
        answer = subprocess.run(
            ["claude", "-p", "--model", MODEL, "--tools", "", "--safe-mode", "--no-session-persistence",
             "--system-prompt", "You are a programmer who fixes bugs in small Python web APIs."],
            input=prompt, cwd=empty_folder, capture_output=True, text=True, encoding="utf-8", timeout=300)
    found = re.search(r"```(?:python)?\n(.*)```", answer.stdout, re.DOTALL)
    if not found:
        return f"{bug.name}/{name}: NO CODE: {(answer.stdout + answer.stderr)[:200]!r}"
    diff = "".join(difflib.unified_diff(code.splitlines(True), found[1].splitlines(True), "a/app.py", "b/app.py"))
    out.write_text(diff, encoding="utf-8", newline="\n")
    return f"{bug.name}/{name}: {len(diff.splitlines())} lines"


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(ask, [(bug, name) for bug in all_bugs() for name in PROMPTS]):
            print(line, flush=True)
