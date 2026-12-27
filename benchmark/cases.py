"""Finds the benchmark cases and builds the API versions they need.

    <api>/app.py                          the correct API
    <api>/bugs/<bug>/bug.diff             turns the correct API into one with a planted bug
    <api>/bugs/<bug>/fixes/<name>.diff    turns the API with the bug into a "fixed" one, good or bad
"""
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
HELD_OUT = {"events"}  # run only once, after the tool was finished


def all_bugs():
    return sorted(path.parent for path in HERE.glob("*/bugs/*/bug.diff"))


def api_of(bug):
    return bug.parent.parent


def build(folder, bug, fix=None):
    """Write app.py into folder: the correct API, plus the bug, plus one fix. Returns its path."""
    folder.mkdir(parents=True, exist_ok=True)
    app = folder / "app.py"
    app.write_bytes((api_of(bug) / "app.py").read_bytes().replace(b"\r\n", b"\n"))
    for diff in (bug / "bug.diff", fix):
        # An empty diff means "changed nothing", which git apply would refuse.
        if diff and diff.stat().st_size:
            text = diff.read_bytes().replace(b"\r\n", b"\n")
            subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], input=text, cwd=folder, check=True,
                           env=None, capture_output=True)
    return app
