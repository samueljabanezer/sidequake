import json

import pytest

from sidequake.compare import MISSING, compare_json, compare_responses


def answer(body, status=200):
    return {"status": status, "headers": [], "body": body if isinstance(body, str) else json.dumps(body), "ms": 1}


@pytest.mark.parametrize("old, new, expected", [
    ({"a": 1}, {"a": 1}, []),
    ({"a": 1, "b": 2}, {"b": 2, "a": 1}, []),
    ({"a": 1}, {"a": 2}, [("body.a", 1, 2)]),
    ({"a": 1}, {}, [("body.a", 1, MISSING)]),
    ({}, {"a": None}, [("body.a", MISSING, None)]),
    ({"a": {"b": [1, 2]}}, {"a": {"b": [1, 3]}}, [("body.a.b[1]", 2, 3)]),
    ([1], [1, 2], [("body[1]", MISSING, 2)]),
    ([1, 2], [1], [("body[1]", 2, MISSING)]),
    ({"a": [1]}, {"a": {"0": 1}}, [("body.a", [1], {"0": 1})]),
    ({"a": 1}, {"a": "1"}, [("body.a", 1, "1")]),
    ({"a": 1}, {"a": True}, [("body.a", 1, True)]),
])
def test_compare_json(old, new, expected):
    assert compare_json(old, new, "body") == expected


def test_true_is_not_reported_as_equal_to_one():
    # Plain == cannot check this, because Python says 1 == True.
    [(where, old, new)] = compare_json({"a": 1}, {"a": True}, "body")
    assert type(old) is int and type(new) is bool


def test_ignored_field_is_skipped_at_any_depth():
    old = {"time": 1, "orders": [{"time": 1, "total": 5}]}
    new = {"time": 2, "orders": [{"time": 2, "total": 6}]}
    assert compare_json(old, new, "body", ignore=["time"]) == [("body.orders[0].total", 5, 6)]


def test_status_and_body_are_both_reported():
    differences = compare_responses(answer({"ok": True}), answer({"error": "x"}, status=500))
    assert [where for where, _, _ in differences] == ["status", "body.ok", "body.error"]


def test_spacing_in_json_does_not_count_as_a_change():
    assert compare_responses(answer('{"a":1}'), answer('{ "a": 1 }')) == []


def test_json_replaced_by_an_html_error_page_is_a_change():
    assert compare_responses(answer('{"a":1}'), answer("<h1>Oops</h1>")) == [("body", '{"a":1}', "<h1>Oops</h1>")]


def test_changed_content_type_is_reported():
    old = {**answer("hi"), "headers": [["Content-Type", "application/json"]]}
    new = {**answer("hi"), "headers": [["Content-Type", "text/html"]]}
    assert compare_responses(old, new) == [("content-type", "application/json", "text/html")]