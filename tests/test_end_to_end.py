"""Runs the real commands against the sample API, the way a user would."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

from sidequake import cli
from sidequake.app_runner import free_port, is_listening, running_app
from sidequake.exchange import load_recording

ROOT = Path(__file__).parent.parent


def start_command(script):
    return f'"{sys.executable}" "{script}" {{port}}'


WORKING = start_command(ROOT / "sample_api" / "app.py")
BAD_FIX = start_command(ROOT / "sample_api_bad_fix" / "app.py")
GOOD_FIX = start_command(ROOT / "sample_api_good_fix" / "app.py")
BUG = str(ROOT / "sample_api" / "bug.json")
TRAFFIC = str(ROOT / "sample_api" / "traffic.json")


@pytest.fixture(scope="module")
def recording(tmp_path_factory):
    path = tmp_path_factory.mktemp("recordings") / "canteen.jsonl"
    assert cli.main(["record", "--app", WORKING, "--traffic", TRAFFIC, "--out", str(path)]) == cli.SAME
    return str(path)


def test_recording_has_every_request_in_order(recording):
    exchanges = load_recording(recording)
    order_id = json.loads(exchanges[5]["response"]["body"])["id"]
    paths = [r["path"].replace("{order}", order_id) for r in cli.load_traffic(TRAFFIC)]
    assert [e["request"]["path"] for e in exchanges] == paths


def test_same_version_has_no_differences(recording, capsys):
    assert cli.main(["replay", recording, "--app", WORKING, "--old-app", WORKING]) == cli.SAME
    output = capsys.readouterr().out
    assert "Fields that change by themselves: body.created_at, body.id" in output
    assert "10 requests replayed, 0 changed, 10 the same" in output


def test_random_values_show_up_if_the_old_version_is_not_given(recording, capsys):
    assert cli.main(["replay", recording, "--app", WORKING]) == cli.CHANGED
    assert "body.created_at" in capsys.readouterr().out


def test_bad_fix_fails_because_of_the_coupon(recording, capsys):
    assert cli.main(["replay", recording, "--app", BAD_FIX, "--old-app", WORKING, "--bug", BUG]) == cli.CHANGED
    output = capsys.readouterr().out
    assert "\nFIXED  GET /menu?search=Dosa" in "\n" + output
    assert output.count("BROKEN") == 2
    assert "body.discount_percent: 10 -> 0" in output
    assert "body.total: 108.0 -> 120.0" in output
    assert "FAIL" in output


def test_good_fix_passes(recording, capsys):
    assert cli.main(["replay", recording, "--app", GOOD_FIX, "--old-app", WORKING, "--bug", BUG]) == cli.SAME
    output = capsys.readouterr().out
    assert "BROKEN" not in output and "PASS" in output


def test_no_fix_at_all_fails(recording, capsys):
    assert cli.main(["replay", recording, "--app", WORKING, "--old-app", WORKING, "--bug", BUG]) == cli.CHANGED
    assert "NOT FIXED  GET /menu?search=Dosa" in capsys.readouterr().out


def test_fix_that_is_right_but_slow_fails(recording, tmp_path, capsys):
    script = tmp_path / "slow.py"
    script.write_text(
        f"import sys, time\nsys.path.insert(0, r'{ROOT / 'sample_api_good_fix'}')\n"
        "from app import create_app\nfrom flask import request\napp = create_app()\n"
        "app.before_request(lambda: time.sleep(0.6) if request.args.get('search') else None)\n"
        "app.run(port=int(sys.argv[1]))\n")
    slow = start_command(script)
    assert cli.main(["replay", recording, "--app", slow, "--old-app", WORKING, "--bug", BUG]) == cli.CHANGED
    output = capsys.readouterr().out
    assert "NOT FIXED  GET /menu?search=Dosa\n  time: " in output
    assert output.count("BROKEN") == 2  # the other two searches


def test_api_that_dies_during_replay_is_reported_as_changed(recording, tmp_path, capsys):
    script = tmp_path / "dies.py"
    script.write_text(
        "import os, sys\nfrom flask import Flask\napp = Flask(__name__)\n"
        "app.before_request(lambda: os._exit(1))\napp.run(port=int(sys.argv[1]))\n")
    assert cli.main(["replay", recording, "--app", start_command(script)]) == cli.CHANGED
    assert "10 requests replayed, 10 changed" in capsys.readouterr().out


def test_api_that_cannot_start_shows_its_own_error(recording, tmp_path, capsys):
    script = tmp_path / "broken.py"
    script.write_text("raise RuntimeError('database password missing')")
    assert cli.main(["replay", recording, "--app", start_command(script)]) == cli.COULD_NOT_RUN
    assert "database password missing" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["python app.py", "no-such-program-here {port}"])
def test_bad_app_command_gives_a_clear_error(recording, command, capsys):
    assert cli.main(["replay", recording, "--app", command]) == cli.COULD_NOT_RUN
    assert capsys.readouterr().err.startswith("sidequake: ")


def test_app_is_stopped_afterwards():
    with running_app(WORKING) as url:
        port = int(url.rsplit(":", 1)[1])
        assert is_listening(port)
    assert not is_listening(port)


def test_recording_requests_you_send_yourself(tmp_path, monkeypatch):
    port, out = free_port(), tmp_path / "own.jsonl"

    def send_one_then_press_ctrl_c(seconds):
        requests.get(f"http://127.0.0.1:{port}/menu", timeout=10)
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "time", SimpleNamespace(sleep=send_one_then_press_ctrl_c))
    assert cli.main(["record", "--app", WORKING, "--port", str(port), "--out", str(out)]) == cli.SAME
    assert [e["request"]["path"] for e in load_recording(out)] == ["/menu"]


def test_failed_recording_keeps_the_old_file(tmp_path, monkeypatch):
    out = tmp_path / "good.jsonl"
    out.write_text("old recording")

    def press_ctrl_c_at_once(seconds):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "time", SimpleNamespace(sleep=press_ctrl_c_at_once))
    assert cli.main(["record", "--app", WORKING, "--out", str(out)]) == cli.COULD_NOT_RUN
    assert out.read_text() == "old recording"
