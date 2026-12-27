import json

import pytest

from sidequake.bug import check_answer, load_bug
from sidequake.compare import find_slow
from sidequake.errors import SidequakeError


def answer(body, status=200):
    return {"status": status, "headers": [], "body": body if isinstance(body, str) else json.dumps(body), "ms": 1}


def recorded(method, path, body=""):
    return {"request": {"method": method, "path": path, "headers": {}, "body": body}, "response": answer({})}


EXCHANGES = [
    recorded("GET", "/a"),
    recorded("POST", "/b", '{"n": 1}'),
    recorded("POST", "/b", '{"n": 2}'),
]


@pytest.fixture
def load(tmp_path):
    def load(*expect):
        path = tmp_path / "bug.json"
        path.write_text(json.dumps({"expect": expect}))
        return load_bug(path, EXCHANGES)["answers"]
    return load


RIGHT = {"status": 200, "body": {}}


def test_matches_by_method_path_and_json(load):
    assert load({"method": "GET", "path": "/a", "answer": RIGHT}) == {0: RIGHT}
    assert load({"method": "POST", "path": "/b", "answer": RIGHT}) == {1: RIGHT, 2: RIGHT}
    assert load({"method": "POST", "path": "/b", "json": {"n": 2}, "answer": RIGHT}) == {2: RIGHT}
    assert load({"number": 3, "answer": RIGHT}) == {2: RIGHT}


@pytest.mark.parametrize("expect, message", [
    ([{"number": 0, "answer": RIGHT}], "#0 is not in the recording"),
    ([{"number": 4, "answer": RIGHT}], "#4 is not in the recording"),
    ([{"number": "1", "answer": RIGHT}], "not a valid bug file"),
    ([], "nothing under"),
    ([{"method": "GET", "path": "/zzz", "answer": RIGHT}], "not in the recording"),
    ([{"method": "GET", "path": "/a", "answer": {"status": 200}}], "not a valid bug file"),
    ([{"method": "GET", "path": "/a"}], "not a valid bug file"),
    ([{"method": "GET", "path": "/a", "answer": RIGHT}] * 2, "two entries"),
])
def test_bad_bug_files_give_a_clear_error(load, expect, message):
    with pytest.raises(SidequakeError, match=message):
        load(*expect)


@pytest.mark.parametrize("right, new, wrong_fields", [
    ({"a": 1}, answer({"a": 1}), []),
    ({"a": 1}, answer({"a": 2}), ["body.a"]),
    ({"a": 1}, answer({"a": 1, "extra": 2}), ["body.extra"]),
    ({"a": 1}, answer({"a": 1}, status=500), ["status"]),
    ({"id": "<any>", "a": 1}, answer({"id": 77, "a": 1}), []),
    ({"id": "<any>", "a": 1}, answer({"a": 1}), ["body.id"]),
    ([{"id": "<any>"}], answer([{"id": 1}]), []),
    ([{"id": "<any>"}], answer([]), ["body[0]"]),
    ("pong", answer("pong"), []),
    ("pong", answer("ping"), ["body"]),
    ("pong", answer('"pong"'), []),
    ({"a": 1}, answer("<h1>Oops</h1>"), ["body"]),
    ("<any>", answer("not json"), []),
])
def test_check_answer(right, new, wrong_fields):
    assert [where for where, _, _ in check_answer({"status": 200, "body": right}, new)] == wrong_fields


@pytest.mark.parametrize("recorded_ms, old_ms, new_ms, slow", [
    (10, 10, 500, True),
    (2, 2, 50, False),        # 25 times slower, but only 48 ms
    (1000, 1000, 1500, False),  # 500 ms slower, but only 1.5 times
    (10, 400, 500, False),    # the old version was this slow once too
])
def test_find_slow(recorded_ms, old_ms, new_ms, slow):
    exchanges = [{"response": {"ms": recorded_ms}}]
    found = find_slow(exchanges, [[{"new": {"ms": old_ms}}]], [{"new": {"ms": new_ms}}])
    assert (0 in found) == slow
