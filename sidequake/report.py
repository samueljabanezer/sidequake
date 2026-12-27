"""Turns replay results into one report, which can be printed, saved, or shown on GitHub."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from sidequake.bug import check_answer

PROBLEMS = ("NOT FIXED", "BROKEN", "CHANGED")


def build_report(results, noise, bug=None):
    """Give every request a label, and the whole run a verdict.

    With a bug file: FIXED, NOT FIXED, BROKEN or SAME, and the verdict is PASS or FAIL.
    Without one the tool cannot know what is wanted, so it only says CHANGED or SAME.
    """
    items = []
    for number, result in enumerate(results):
        differences = result["differences"]
        if bug and number in bug["answers"] and result["new"] is not None:
            slow = [d for d in differences if d[0] == "time"]
            differences = check_answer(bug["answers"][number], result["new"]) + slow
            label = "NOT FIXED" if differences else "FIXED"
        elif differences:
            label = "BROKEN" if bug else "CHANGED"
        else:
            label = "SAME"
        items.append({"number": number + 1, "label": label, "request": result["request"], "old": result["old"],
                      "new": result["new"], "differences": [list(d) for d in differences]})

    bad = any(item["label"] in PROBLEMS for item in items)
    return {
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "title": bug["title"] if bug else "",
        "verdict": ("FAIL" if bad else "PASS") if bug else ("CHANGED" if bad else "SAME"),
        "noise": sorted({re.sub(r"\[\d+\]", "[]", where) for fields in noise for where in fields}),
        "items": items,
    }


def save_report(report, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=1), encoding="utf-8")


def count(report, label):
    return sum(item["label"] == label for item in report["items"])


def shorten(value, limit=120):
    text = value if isinstance(value, str) else json.dumps(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def summary(report):
    labels = ("FIXED", "NOT FIXED", "BROKEN", "CHANGED", "SAME")
    counts = ", ".join(f"{count(report, label)} {label.lower()}" for label in labels if count(report, label))
    return f"{len(report['items'])} requests replayed: {counts}"


def verdict_text(report):
    return {
        "PASS": "PASS: the bug is fixed and no other recorded answer changed",
        "FAIL": "FAIL: do not merge this yet",
        "CHANGED": "CHANGED: check whether these changes are wanted",
        "SAME": "SAME: no recorded answer changed",
    }[report["verdict"]]


def as_text(report):
    """The report for the terminal."""
    lines = []
    for item in report["items"]:
        if item["label"] == "SAME":
            continue
        lines.append(f"{item['label']}  #{item['number']} {item['request']['method']} {item['request']['path']}")
        if item["request"]["body"]:
            lines.append(f"  sent: {shorten(item['request']['body'])}")
        for where, old, new in item["differences"]:
            old, new = shorten(old), shorten(new)
            lines.append(f"  {where}: " + (f"should be {old}, but is {new}" if item["label"] == "NOT FIXED"
                                           else f"{old} -> {new}"))
        lines.append("")
    if report["noise"]:
        lines.append(f"Fields that change by themselves: {', '.join(report['noise'])}")
    return "\n".join([*lines, summary(report), verdict_text(report)])


def as_markdown(report):
    """The report for the summary page of a GitHub check."""
    def cell(value):
        # A | would start a new table column, and a ` would end the code formatting.
        text = shorten(value).replace("|", "\\|").replace("`", "'").replace("\r", " ").replace("\n", " ")
        return f"`{text or ' '}`"

    lines = [f"## Sidequake: {verdict_text(report)}", ""]
    if report["title"]:
        lines += [f"Reported bug: {cell(report['title'])}", ""]
    if any(item["differences"] for item in report["items"]):
        lines += ["| Result | Request | Field | Before (or right answer) | Now |", "|---|---|---|---|---|"]
        for item in report["items"]:
            request = cell(f"#{item['number']} {item['request']['method']} {item['request']['path']}")
            for where, old, new in item["differences"]:
                lines.append(f"| {item['label']} | {request} | {cell(where)} | {cell(old)} | {cell(new)} |")
        lines.append("")
    lines.append(summary(report))
    if report["noise"]:
        lines += ["", f"Fields that change by themselves: {cell(', '.join(report['noise']))}"]
    return "\n".join(lines) + "\n"
