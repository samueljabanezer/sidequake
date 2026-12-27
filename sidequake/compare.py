"""Finds the differences between an old answer and a new answer."""
import json

from sidequake.exchange import unpack_body

MISSING = "(missing)"


def compare_responses(old, new, ignore=()):
    """Return a list of (where, old value, new value). An empty list means nothing changed."""
    differences = []
    if old["status"] != new["status"]:
        differences.append(("status", old["status"], new["status"]))
    if old["body"] != new["body"]:
        try:
            old_json = json.loads(unpack_body(old["body"]))
            new_json = json.loads(unpack_body(new["body"]))
        except ValueError:  # at least one of them is not JSON, so compare them as they are
            differences.append(("body", old["body"], new["body"]))
        else:
            differences += compare_json(old_json, new_json, "body", ignore)
    return differences


def compare_json(old, new, where, ignore=()):
    """Walk through both values together and report the exact fields that differ."""
    if isinstance(old, dict) and isinstance(new, dict):
        differences = []
        for key in [*old, *(k for k in new if k not in old)]:
            if key in ignore:
                continue
            if key not in new:
                differences.append((f"{where}.{key}", old[key], MISSING))
            elif key not in old:
                differences.append((f"{where}.{key}", MISSING, new[key]))
            else:
                differences += compare_json(old[key], new[key], f"{where}.{key}", ignore)
        return differences

    if isinstance(old, list) and isinstance(new, list):
        differences = []
        for i in range(max(len(old), len(new))):
            if i >= len(new):
                differences.append((f"{where}[{i}]", old[i], MISSING))
            elif i >= len(old):
                differences.append((f"{where}[{i}]", MISSING, new[i]))
            else:
                differences += compare_json(old[i], new[i], f"{where}[{i}]", ignore)
        return differences

    # In Python True == 1, but in JSON they are different things, so check for that too.
    if old == new and isinstance(old, bool) == isinstance(new, bool):
        return []
    return [(where, old, new)]
