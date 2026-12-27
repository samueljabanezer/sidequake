"""One request with its answer (an "exchange"), and how it is sent, saved and loaded.

Both the recorder and the replayer send requests with send(), so they behave the same way.
"""
import base64
import json
import time

import requests

from sidequake.errors import SidequakeError

TIMEOUT_SECONDS = 30

# These headers describe one connection, not the message, so they must not be copied across.
CONNECTION_HEADERS = {
    "connection", "keep-alive", "proxy-connection", "te", "trailer", "transfer-encoding",
    "upgrade", "host", "content-length", "accept-encoding", "content-encoding",
}


def keep_header(name):
    return name.lower() not in CONNECTION_HEADERS


def pack_body(data):
    """Turn bytes into something JSON can hold: text if possible, otherwise base64."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return {"base64": base64.b64encode(data).decode("ascii")}


def unpack_body(body):
    if isinstance(body, dict):
        return base64.b64decode(body["base64"])
    return body.encode("utf-8")


def send(base_url, request):
    """Send a request to the API at base_url and return its answer, both as plain dicts."""
    with requests.Session() as session:
        session.trust_env = False  # do not send local traffic through a system proxy
        started = time.perf_counter()
        response = session.request(
            request["method"],
            base_url + request["path"],
            # "identity" asks for an uncompressed answer, so the recording is readable.
            headers={**request["headers"], "Accept-Encoding": "identity"},
            data=unpack_body(request["body"]),
            allow_redirects=False,  # a redirect is an answer too, so record it as it is
            timeout=TIMEOUT_SECONDS,
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
    return {
        "status": response.status_code,
        "headers": [[k, v] for k, v in response.raw.headers.items() if keep_header(k)],
        "body": pack_body(response.content),
        "ms": round(elapsed_ms, 1),
    }


def load_recording(path):
    """Read a recording: a list of {"request": ..., "response": ...} in the order they happened."""
    exchanges = []
    with open(path, encoding="utf-8") as file:
        for number, line in enumerate(file, start=1):
            try:
                exchange = json.loads(line)
                exchange["request"]["path"], exchange["response"]["status"]
            except (ValueError, KeyError, TypeError):
                raise SidequakeError(f"{path} line {number} is not a recorded request") from None
            exchanges.append(exchange)
    if not exchanges:
        raise SidequakeError(f"{path} has no recorded requests")
    return exchanges
