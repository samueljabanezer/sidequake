"""Checks that the recorder passes answers through unchanged and writes them down correctly."""
import http.client
import io
import json
import threading

import pytest
import requests
from flask import Flask, Response, redirect, request
from werkzeug.serving import make_server

from sidequake.exchange import load_recording, unpack_body
from sidequake.errors import SidequakeError
from sidequake.recorder import load_traffic, running_recorder

PICTURE = bytes(range(256))


@pytest.fixture(scope="module")
def api_url():
    app = Flask(__name__)

    @app.route("/echo", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    def echo():
        return {"method": request.method, "query": request.args.to_dict(flat=False),
                "body": request.get_data(as_text=True), "key": request.headers.get("X-Key")}

    @app.get("/cookies")
    def cookies():
        response = Response("ok")
        response.set_cookie("a", "1")
        response.set_cookie("b", "2")
        return response

    app.add_url_rule("/moved", "moved", view_func=lambda: redirect("/echo"))
    app.add_url_rule("/picture", "picture", view_func=lambda: Response(PICTURE, mimetype="image/png"))
    app.add_url_rule("/empty", "empty", view_func=lambda: ("", 204))
    app.add_url_rule("/crash", "crash", lambda: 1 / 0)

    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield f"http://127.0.0.1:{server.port}"
    server.shutdown()
    thread.join()


@pytest.fixture
def recording(api_url):
    """Gives (send, saved): send a request through the recorder, and read what was written."""
    file = io.StringIO()
    with running_recorder(api_url, file) as recorder:
        def send(method, path, **options):
            url = f"http://127.0.0.1:{recorder.server_port}{path}"
            return requests.request(method, url, allow_redirects=False, timeout=10, **options)

        yield send, lambda: [json.loads(line) for line in file.getvalue().splitlines()]


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "PATCH", "DELETE"])
def test_request_and_answer_pass_through(recording, method):
    send, saved = recording
    answer = send(method, "/echo?tag=x&tag=y%20z", data="héllo".encode(), headers={"X-Key": "k"})

    assert answer.json() == {"method": method, "query": {"tag": ["x", "y z"]}, "body": "héllo", "key": "k"}
    [exchange] = saved()
    assert exchange["request"]["method"] == method
    assert exchange["request"]["path"] == "/echo?tag=x&tag=y%20z"
    assert exchange["request"]["body"] == "héllo"
    assert exchange["response"]["status"] == 200
    assert json.loads(exchange["response"]["body"]) == answer.json()
    assert exchange["response"]["ms"] > 0


def test_error_answers_are_recorded_too(recording):
    send, saved = recording
    assert send("GET", "/crash").status_code == 500
    assert send("GET", "/nowhere").status_code == 404
    assert [e["response"]["status"] for e in saved()] == [500, 404]


def test_redirect_is_recorded_and_not_followed(recording):
    send, saved = recording
    answer = send("GET", "/moved")
    assert (answer.status_code, answer.headers["Location"]) == (302, "/echo")
    assert [e["response"]["status"] for e in saved()] == [302]


def test_binary_answer_survives(recording):
    send, saved = recording
    assert send("GET", "/picture").content == PICTURE
    assert unpack_body(saved()[0]["response"]["body"]) == PICTURE


def test_two_cookies_stay_separate(recording):
    send, _ = recording
    assert send("GET", "/cookies").cookies.get_dict() == {"a": "1", "b": "2"}


def test_empty_answer_and_head_request(recording):
    send, saved = recording
    assert send("GET", "/empty").status_code == 204
    assert send("HEAD", "/echo").content == b""
    assert len(saved()) == 2


def test_api_that_is_down_gives_502_and_is_not_recorded():
    file = io.StringIO()
    with running_recorder("http://127.0.0.1:1", file) as recorder:
        answer = requests.get(f"http://127.0.0.1:{recorder.server_port}/x", timeout=10)
    assert answer.status_code == 502
    assert len(recorder.failures) == 1
    assert file.getvalue() == ""


def test_chunked_request_is_refused_and_not_recorded_wrongly(api_url):
    file = io.StringIO()
    with running_recorder(api_url, file) as recorder:
        connection = http.client.HTTPConnection("127.0.0.1", recorder.server_port, timeout=10)
        connection.request("POST", "/echo", body=iter([b"a", b"b"]), encode_chunked=True,
                           headers={"Transfer-Encoding": "chunked"})
        assert connection.getresponse().status == 411
        connection.close()
    assert len(recorder.failures) == 1
    assert file.getvalue() == ""


@pytest.mark.parametrize("text", ["not json", "{}", "[]", '[{"path": "/x"}]', '["x"]'])
def test_bad_traffic_file_gives_a_clear_error(tmp_path, text):
    path = tmp_path / "traffic.json"
    path.write_text(text)
    with pytest.raises(SidequakeError, match="traffic.json"):
        load_traffic(path)


@pytest.mark.parametrize("text", ["", "not json\n", '{"request": {}}\n', "5\n"])
def test_bad_recording_gives_a_clear_error(tmp_path, text):
    path = tmp_path / "recording.jsonl"
    path.write_text(text)
    with pytest.raises(SidequakeError, match="recording.jsonl"):
        load_recording(path)
