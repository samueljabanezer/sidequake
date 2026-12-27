"""Writes the two bug files of every planted bug.

    bug-short.json   only the request from the bug report
    bug-full.json    every recorded request that got a wrong answer because of the bug

The right answers come from the correct API. In real life a person writes them down.
"""
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cases import all_bugs, api_of, build
from sidequake.cli import run_replay
from sidequake.exchange import load_recording
from sidequake.noise import kind, learn_noise
from tools import record, start_command

# The request (its number in traffic.json) that the bug report is about.
REPORTED = {
    "author-crash": 2, "due-date-fine": 12, "fourth-book": 10,
    "double-charge": 12, "first-page": 17, "long-fee": 9,
    "seats-not-freed": 13, "same-person-twice": 6, "cancelled-still-listed": 14,
}


def hide_random(value):
    """Nobody can know a new ID or the current time in advance, so write "<any>"."""
    if isinstance(value, dict):
        return {k: hide_random(v) for k, v in value.items()}
    if isinstance(value, list):
        return [hide_random(v) for v in value]
    if isinstance(value, str) and (kind(value) == "unique ID" or value.startswith("BK-")
                                   or (kind(value) == "date" and "T" in value)):
        return "<any>"
    return value


def write_bug_files(bug):
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        buggy = start_command(build(folder / "buggy", bug))
        correct = start_command(api_of(bug) / "app.py")
        exchanges = load_recording(record(buggy, api_of(bug) / "traffic.json", folder / "recording.jsonl"))
        noise = learn_noise([run_replay(buggy, exchanges, ()) for _ in range(2)])
        results = run_replay(correct, exchanges, (), noise)

    entries = [
        {"number": number, "answer": {"status": r["new"]["status"], "body": hide_random(json.loads(r["new"]["body"]))}}
        for number, r in enumerate(results, start=1) if r["differences"]
    ]
    reported = [entry for entry in entries if entry["number"] == REPORTED[bug.name]]
    assert reported, f"{bug.name}: the reported request does not show the bug"
    title = (bug / "report.txt").read_text(encoding="utf-8").strip()
    for name, expect in (("short", reported), ("full", entries)):
        text = json.dumps({"title": title, "expect": expect}, indent=1)
        (bug / f"bug-{name}.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    return f"{api_of(bug).name}/{bug.name}: wrong answers in requests {[e['number'] for e in entries]}"


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        print(*pool.map(write_bug_files, all_bugs()), sep="\n")
