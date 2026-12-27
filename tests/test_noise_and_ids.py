"""Replays a tiny login-and-notes API that is full of random values, with one thing broken at a time."""
import json
import random
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

import pytest
from flask import Flask, jsonify, make_response, request
from werkzeug.serving import make_server

from sidequake.errors import SidequakeError
from sidequake.exchange import send
from sidequake.ids import IdMap
from sidequake.noise import kind, learn_noise
from sidequake.replayer import replay


def create_api(broken=None):
    app = Flask(__name__)
    sessions, notes = set(), {}

    @app.post("/login")
    def login():
        session = uuid.uuid4().hex
        sessions.add(session)
        response = make_response(jsonify(ok=True))
        response.set_cookie("session", session)
        return response

    @app.post("/notes")
    def create():
        if request.cookies.get("session") not in sessions:
            return jsonify(error="log in first"), 401
        note = {
            "id": random.randint(10**6, 10**9),
            "text": request.json["text"],
            "created": None if broken == "null date" else datetime.now(timezone.utc).isoformat(),
        }
        notes[note["id"]] = note
        return jsonify(note), 201

    @app.get("/notes/<int:note_id>")
    def read(note_id):
        if note_id not in notes:
            return jsonify(error="no such note"), 404
        note = notes[min(notes)] if broken == "wrong note" else notes[note_id]
        return jsonify({**note, "text": note["text"].upper()} if broken == "text" else note)

    @app.post("/share")
    def share():
        return jsonify(shared=request.json["note_id"] in notes)

    return app


@contextmanager
def serve(app):
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, args=(0.05,))
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.port}"
    finally:
        server.shutdown()
        thread.join()


def record():
    """Log in, make two notes, read both, share the first. Later requests use earlier answers."""
    exchanges = []
    with serve(create_api()) as url:
        def call(method, path, body=None, cookie=None):
            headers = {"Content-Type": "application/json", **({"Cookie": cookie} if cookie else {})}
            sent = {"method": method, "path": path, "headers": headers, "body": json.dumps(body) if body else ""}
            answer = send(url, sent)
            exchanges.append({"request": sent, "response": answer})
            return answer

        cookie = dict(call("POST", "/login")["headers"])["Set-Cookie"].split(";")[0]
        first = json.loads(call("POST", "/notes", {"text": "one"}, cookie)["body"])["id"]
        second = json.loads(call("POST", "/notes", {"text": "two"}, cookie)["body"])["id"]
        call("GET", f"/notes/{first}")
        call("GET", f"/notes/{second}")
        call("POST", "/share", {"note_id": first})
    return exchanges


@pytest.fixture(scope="module")
def recorded():
    """The recording, and the noise learned from replaying the old version twice."""
    exchanges = record()
    old_runs = []
    for _ in range(2):
        with serve(create_api()) as url:
            old_runs.append(replay(exchanges, url))
    return exchanges, learn_noise(old_runs)


def changes(recorded, broken=None):
    exchanges, noise = recorded
    with serve(create_api(broken)) as url:
        results = replay(exchanges, url, noise=noise)
    return [(number, where) for number, r in enumerate(results) for where, _, _ in r["differences"]]


def test_only_the_random_fields_are_learned(recorded):
    _, noise = recorded
    # IDs are noise where they are created. When a note is read later, its ID must be the right one.
    assert [set(fields) for fields in noise] == [
        set(), {"body.id", "body.created"}, {"body.id", "body.created"}, {"body.created"}, {"body.created"}, set()]


def test_unchanged_version_has_no_changes(recorded):
    assert changes(recorded) == []


def test_real_change_next_to_noise_is_found(recorded):
    assert changes(recorded, "text") == [(3, "body.text"), (4, "body.text")]


def test_noisy_date_that_becomes_null_is_found(recorded):
    assert changes(recorded, "null date") == [(n, "body.created") for n in (1, 2, 3, 4)]


def test_wrong_id_in_a_later_answer_is_found(recorded):
    found = changes(recorded, "wrong note")
    assert "body.id" in [where for _, where in found]


def test_old_version_that_does_not_match_the_recording_is_refused(recorded):
    exchanges, _ = recorded
    different = [{**exchanges[3], "request": {**exchanges[3]["request"], "path": "/notes/5"}}]
    with serve(create_api()) as url:
        run = replay(different, url)
    with pytest.raises(SidequakeError, match="does not repeat its own recording"):
        learn_noise([run])


@pytest.mark.parametrize("value, expected", [
    (None, "null"), (True, "true/false"), (1, "number"), (1.5, "number"), ([], "list"), ({}, "object"),
    ("", "empty text"), ("  ", "empty text"), ("123", "digits"), ("2026-12-27T10:00:00Z", "date"),
    ("d8fe6be7-5735-4fdc-90f1-34f20c00d45a", "unique ID"), ("masala dosa", "text"),
])
def test_kind(value, expected):
    assert kind(value) == expected


@pytest.mark.parametrize("where, recorded, replayed", [
    ("body.count", 2, 3),                       # could be anything
    ("body.id", 2, 3),                          # too short, would also match a quantity
    ("body.price", 45000, 46000),               # long, but not an ID
    ("body.name", "masala dosa", "plain dosa"),
    ("body.at", "2026-12-27T10:00:00", "2026-12-28T10:00:00"),
    ("body.id", 123456, "123457"),
])
def test_values_that_are_not_ids_are_never_swapped(where, recorded, replayed):
    ids = IdMap()
    ids.learn(where, recorded, replayed)
    assert ids.new_ids == {}


def test_only_whole_ids_are_swapped_and_only_once():
    ids = IdMap()
    ids.learn("body.id", 1234, 5678)
    ids.learn("body.id", 5678, 1234)
    assert ids.swap("/a/1234?b=5678&c=12345&d=x1234") == "/a/5678?b=1234&c=12345&d=x1234"
