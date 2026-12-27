"""Small helpers that start other programs."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent


def start_command(app):
    return f'"{sys.executable}" "{app}" {{port}}'


def sidequake(*arguments):
    """Run the real sidequake command and return its exit code."""
    done = subprocess.run([sys.executable, "-m", "sidequake", *map(str, arguments)], capture_output=True, text=True)
    if done.returncode == 2:
        raise RuntimeError(done.stderr)
    return done.returncode


def record(command, traffic, out):
    sidequake("record", "--app", command, "--traffic", traffic, "--out", out)
    return out


def failed_tests(app, tests):
    """Names of the tests in a file that fail for this API. A hanging API fails all of them."""
    try:
        done = subprocess.run([sys.executable, HERE / "run_checks.py", app, tests],
                              capture_output=True, text=True, timeout=30)
        return json.loads(done.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        return ["crashed or timed out"]
