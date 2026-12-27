"""Runs the benchmark: every fix is judged by the hidden checks and by each method.

    python benchmark/run.py              the two APIs used while building the tool
    python benchmark/run.py --held-out   the API kept aside for the end

Writes benchmark/results/<set>.json and prints a summary.
"""
import argparse
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cases import HELD_OUT, HERE, all_bugs, api_of, build
from tools import failed_tests, record, sidequake, start_command

METHODS = {
    "bug gone": "The reported bug is gone",
    "bug gone + tests": "The bug is gone and the API's own tests pass",
    "sidequake short": "Sidequake, with only the reported request in the bug file",
    "sidequake full": "Sidequake, with every wrong recorded answer in the bug file",
}


def judge(bug, fix, buggy, recording, folder):
    """Return the truth about one fix, and whether each method would let it through."""
    app = build(folder, bug, fix)
    failed_checks = failed_tests(app, api_of(bug) / "checks.py")
    own_tests_pass = failed_tests(app, api_of(bug) / "tests.py") == []

    reports = {}
    for size in ("short", "full"):
        path = folder / f"{size}.json"
        # An API that cannot start is refused by every method.
        try:
            sidequake("replay", recording, "--old-app", start_command(buggy), "--app", start_command(app),
                      "--bug", bug / f"bug-{size}.json", "--report", path)
            reports[size] = json.loads(path.read_text(encoding="utf-8"))
        except RuntimeError:
            reports[size] = {"verdict": "FAIL", "items": []}
    bug_gone = any(item["label"] == "FIXED" for item in reports["short"]["items"])
    return {
        "api": api_of(bug).name, "bug": bug.name, "fix": fix.stem,
        "good": not failed_checks, "failed_checks": failed_checks,
        "allowed": {
            "bug gone": bug_gone,
            "bug gone + tests": bug_gone and own_tests_pass,
            "sidequake short": reports["short"]["verdict"] == "PASS",
            "sidequake full": reports["full"]["verdict"] == "PASS",
        },
        "problems": {size: [f"{i['label']} #{i['number']}" for i in report["items"]
                            if i["label"] in ("BROKEN", "NOT FIXED")] for size, report in reports.items()},
    }


def judge_bug(bug):
    """Record the API with the bug once, then judge all its fixes."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        buggy = build(folder / "buggy", bug)
        recording = record(start_command(buggy), api_of(bug) / "traffic.json", folder / "recording.jsonl")
        return [judge(bug, fix, buggy, recording, folder / fix.stem) for fix in sorted((bug / "fixes").glob("*.diff"))]


def print_summary(results):
    good = [r for r in results if r["good"]]
    bad = [r for r in results if not r["good"]]
    print(f"{len(results)} fixes: {len(good)} good, {len(bad)} bad\n")
    print(f"{'method':<18} bad fixes caught   good fixes blocked")
    for method in METHODS:
        caught = sum(not r["allowed"][method] for r in bad)
        blocked = sum(not r["allowed"][method] for r in good)
        print(f"{method:<18} {f'{caught} of {len(bad)}':<18} {blocked} of {len(good)}")
    for title, wrong in (("Bad fixes that got through", [r for r in bad if r["allowed"]["sidequake full"]]),
                         ("Good fixes that were blocked", [r for r in good if not r["allowed"]["sidequake full"]])):
        print(f"\n{title} (sidequake full):")
        for r in wrong:
            print(f"  {r['api']}/{r['bug']}/{r['fix']}  {r['failed_checks'] or r['problems']['full']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--held-out", action="store_true")
    held_out = parser.parse_args().held_out
    bugs = [bug for bug in all_bugs() if (api_of(bug).name in HELD_OUT) == held_out]
    with ThreadPoolExecutor(6) as pool:  # one bug per worker
        results = [result for group in pool.map(judge_bug, bugs) for result in group]
    out = HERE / "results" / ("held-out.json" if held_out else "development.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8", newline="\n")
    print_summary(results)
