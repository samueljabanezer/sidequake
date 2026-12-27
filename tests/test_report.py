import json

import pytest

from sidequake.dashboard import create_dashboard
from sidequake.report import as_markdown, as_text, build_report, save_report


def answer(body):
    return {"status": 200, "headers": [], "body": json.dumps(body), "ms": 1}


def result(path, old, new, differences=()):
    return {"request": {"method": "GET", "path": path, "headers": {}, "body": ""},
            "old": answer(old), "new": None if new is None else answer(new), "differences": list(differences)}


BUG = {"title": "One is wrong", "answers": {0: {"status": 200, "body": 1}}}


@pytest.mark.parametrize("results, bug, labels, verdict", [
    ([result("/a", 0, 1, [("body", 0, 1)]), result("/b", 5, 5)], BUG, ["FIXED", "SAME"], "PASS"),
    ([result("/a", 0, 2, [("body", 0, 2)]), result("/b", 5, 5)], BUG, ["NOT FIXED", "SAME"], "FAIL"),
    ([result("/a", 0, 0), result("/b", 5, 5)], BUG, ["NOT FIXED", "SAME"], "FAIL"),
    ([result("/a", 0, 1, [("body", 0, 1)]), result("/b", 5, 6, [("body", 5, 6)])], BUG, ["FIXED", "BROKEN"], "FAIL"),
    ([result("/a", 0, 1, [("body", 0, 1), ("time", "1 ms", "900 ms")])], BUG, ["NOT FIXED"], "FAIL"),
    ([result("/a", 0, None, [("answer", "status 200", "none")])], BUG, ["BROKEN"], "FAIL"),
    ([result("/a", 0, 1, [("body", 0, 1)])], None, ["CHANGED"], "CHANGED"),
    ([result("/a", 0, 0)], None, ["SAME"], "SAME"),
])
def test_labels_and_verdict(results, bug, labels, verdict):
    report = build_report(results, [{}], bug)
    assert [item["label"] for item in report["items"]] == labels
    assert report["verdict"] == verdict
    assert verdict in as_text(report) and verdict in as_markdown(report)


def test_markdown_table_is_not_broken_by_the_api_answer():
    report = build_report([result("/a", 0, 0, [("body.x", "a|b", "c`d\ne")])], [{}])
    [row] = [line for line in as_markdown(report).splitlines() if "body.x" in line]
    assert row == "| CHANGED | `#1 GET /a` | `body.x` | `a\\|b` | `c'd e` |"


@pytest.fixture
def dashboard(tmp_path):
    attack = "<script>alert(1)</script>"
    save_report(build_report([result("/a", 1, attack, [("body", 1, attack)])], [{"body.t": {"date"}}]),
                tmp_path / "first.json")
    save_report(build_report([result("/gone", 0, None, [("answer", "status 200", "none")])], [{}], BUG),
                tmp_path / "crashed.json")
    (tmp_path / "other.json").write_text("[1, 2]")
    (tmp_path / "broken.json").write_text("{")
    (tmp_path.parent / "secret.json").write_text((tmp_path / "first.json").read_text())
    return create_dashboard(tmp_path).test_client()


def test_dashboard_lists_only_reports(dashboard):
    page = dashboard.get("/").text
    assert "first" in page and "crashed" in page and "One is wrong" in page
    assert "other" not in page and "broken.json" not in page


def test_dashboard_shows_a_run_and_never_runs_code_from_an_answer(dashboard):
    page = dashboard.get("/run/first").text
    assert "#1 GET /a" in page and "body.t" in page
    assert "<script>alert(1)" not in page and "&lt;script&gt;alert(1)" in page


def test_dashboard_shows_an_api_that_gave_no_answer(dashboard):
    assert "no answer" in dashboard.get("/run/crashed").text


@pytest.mark.parametrize("name", ["nothing", "../secret", "..%2Fsecret", "..%5Csecret"])
def test_dashboard_does_not_open_other_files(dashboard, name):
    assert dashboard.get(f"/run/{name}").status_code == 404


def test_dashboard_without_reports(tmp_path):
    assert "No reports yet" in create_dashboard(tmp_path).test_client().get("/").text
