"""The bug file: says which answers the fix is supposed to change, and what they must become.

{
  "title": "Searching for Dosa finds nothing",
  "expect": [
    {"method": "GET", "path": "/menu?search=Dosa", "answer": {"status": 200, "body": [...]}}
  ]
}

Add "json" to match only requests with that body. Write "<any>" for a value that cannot be known in
advance, such as a new ID. Everything else in the answer must match exactly.
"""
import json

from sidequake.compare import compare_responses
from sidequake.errors import SidequakeError
from sidequake.exchange import unpack_body

ANY = "<any>"


def read_json(body):
    try:
        return json.loads(unpack_body(body))
    except ValueError:
        return None


def load_bug(path, exchanges):
    """Read a bug file. Returns {"title": ..., "answers": {request number: the right answer}}."""
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
        right_answers = {}
        for entry in data["expect"]:
            entry["answer"]["status"], entry["answer"]["body"]  # both are required
            matches = [
                number for number, exchange in enumerate(exchanges)
                if exchange["request"]["method"] == entry["method"]
                and exchange["request"]["path"] == entry["path"]
                and ("json" not in entry or read_json(exchange["request"]["body"]) == entry["json"])
            ]
            if not matches:
                raise SidequakeError(f"{path}: {entry['method']} {entry['path']} is not in the recording, "
                                     "so the fix cannot be checked. Record that request first.")
            for number in matches:
                if number in right_answers:
                    raise SidequakeError(f"{path}: two entries match the same {entry['method']} {entry['path']}")
                right_answers[number] = entry["answer"]
    except (ValueError, KeyError, TypeError) as error:
        raise SidequakeError(f"{path} is not a valid bug file: {error!r}") from None
    if not right_answers:
        raise SidequakeError(f"{path} has nothing under \"expect\"")
    return {"title": str(data.get("title", "")), "answers": right_answers}


def fill_any(right, actual):
    """Replace each "<any>" with the real value, so that it always matches if the field exists."""
    if right == ANY:
        return actual
    if isinstance(right, dict) and isinstance(actual, dict):
        return {k: fill_any(v, actual[k]) if k in actual else v for k, v in right.items()}
    if isinstance(right, list) and isinstance(actual, list):
        return [fill_any(v, actual[i]) if i < len(actual) else v for i, v in enumerate(right)]
    return right


def check_answer(right, new):
    """Compare the new answer with the right one. An empty list means the bug is fixed here."""
    try:
        body = json.dumps(fill_any(right["body"], json.loads(unpack_body(new["body"]))))
    except ValueError:  # the new answer is not JSON, so compare it as plain text
        body = fill_any(right["body"], new["body"])
        body = body if isinstance(body, str) else json.dumps(body)
    return compare_responses({"status": right["status"], "body": body}, new)
