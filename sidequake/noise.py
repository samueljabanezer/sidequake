"""Learns which fields change by themselves, such as timestamps and random IDs.

The old version is replayed as well. Its code did not change, so any field that differs from the
recording is noise. For each noisy field we remember what kinds of value it had. A noisy field may
have a new value in the changed version, but not a new kind of value: a date that becomes null is
still reported.
"""
import uuid
from datetime import datetime

from sidequake.compare import MISSING
from sidequake.errors import SidequakeError


def kind(value):
    """Describe a value roughly: is it a date, a unique ID, a number, some text...?"""
    if value == MISSING:
        return "missing"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true/false"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "object"
    if value.strip() == "":
        return "empty text"
    if value.isdecimal():
        return "digits"
    for name, parse in (("date", datetime.fromisoformat), ("unique ID", uuid.UUID)):
        try:
            parse(value)
            return name
        except ValueError:
            pass
    return "text"


def learn_noise(old_runs):
    """Take the results of replaying the old version. Return one {field: kinds seen} per request."""
    noise = [{} for _ in old_runs[0]]
    for results in old_runs:
        for fields, result in zip(noise, results):
            for where, recorded, replayed in result["differences"]:
                if where in ("status", "answer"):
                    request = result["request"]
                    raise SidequakeError(
                        f"the old version does not repeat its own recording: {request['method']} "
                        f"{request['path']} gave {where} {recorded}, and now {replayed}.\n"
                        "Check that --old-app is the version you recorded and that it starts with the same data.")
                fields.setdefault(where, set()).update({kind(recorded), kind(replayed)})
    return noise


def is_noise(difference, fields):
    where, _, new = difference
    return where in fields and kind(new) in fields[where]
