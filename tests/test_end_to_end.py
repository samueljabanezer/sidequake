"""Runs the real commands against the sample API, the way a user would."""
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
CHANGED = start_command(ROOT / "sample_api_changed" / "app.py")
TRAFFIC = str(ROOT / "sample_api" / "traffic.json")


@pytest.fixture(scope="module")
def recording(tmp_path_factory):
    path = tmp_path_factory.mktemp("recordings") / "canteen.jsonl"
    assert cli.main(["record", "--app", WORKING, "--traffic", TRAFFIC, "--out", str(path)]) == cli.SAME
    return str(path)


def test_recording_has_every_request_in_order(recording):
    paths = [e["request"]["path"] for e in load_recording(recording)]
    assert paths == [r["path"] for r in cli.load_traffic(TRAFFIC)]


def test_same_version_has_no_differences(recording, capsys):
    assert cli.main(["replay", recording, "--app", WORKING, "--ignore", "created_at"]) == cli.SAME
    assert "10 requests replayed, 0 changed, 10 the same" in capsys.readouterr().out


def test_timestamps_show_up_unless_ignored(recording, capsys):
    assert cli.main(["replay", recording, "--app", WORKING]) == cli.CHANGED
    assert "body.created_at" in capsys.readouterr().out


def test_changed_version_shows_the_fix_and_the_hidden_break(recording, capsys):
    assert cli.main(["replay", recording, "--app", CHANGED, "--ignore", "created_at"]) == cli.CHANGED
    output = capsys.readouterr().out
    assert "CHANGED  GET /menu?search=Dosa" in output       # the bug that was meant to be fixed
    assert "body.discount_percent: 10 -> 0" in output       # the coupon that quietly broke
    assert "body.total: 108.0 -> 120.0" in output
    assert "10 requests replayed, 3 changed, 7 the same" in output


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
