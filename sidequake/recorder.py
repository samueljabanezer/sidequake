"""The recorder: sits between a client and the API, and writes down everything that passes.

    client --> recorder --> API

The client sends requests to the recorder instead of the API and gets the API's real answers back.
"""
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

from sidequake.errors import SidequakeError
from sidequake.exchange import keep_header, pack_body, send, unpack_body


class RecorderServer(ThreadingHTTPServer):
    def __init__(self, port, api_url, file):
        super().__init__(("127.0.0.1", port), Handler)
        self.api_url = api_url
        self.file = file
        self.count = 0
        self.failures = []
        # Requests are passed on one at a time, because replay also sends them one at a time.
        # Otherwise the order in the file might not be the order in which the API handled them.
        self.lock = threading.Lock()

    def forward(self, request):
        with self.lock:
            try:
                response = send(self.api_url, request)
            except requests.RequestException as error:
                self.failures.append(f"{request['method']} {request['path']}: {error}")
                raise
            self.file.write(json.dumps({"request": request, "response": response}) + "\n")
            self.file.flush()
            self.count += 1
            return response


class Handler(BaseHTTPRequestHandler):
    def read_body(self):
        if self.headers.get("Transfer-Encoding", "").lower() != "chunked":
            return self.rfile.read(int(self.headers.get("Content-Length", 0)))
        # A chunked body comes in pieces. Each piece has its size, in hexadecimal, on the line
        # before it. A piece of size 0 marks the end.
        body = b""
        while size := int(self.rfile.readline().split(b";")[0], 16):
            body += self.rfile.read(size)
            self.rfile.readline()  # the empty line after each piece
        while self.rfile.readline().strip():
            pass  # skip any extra headers after the last piece
        return body

    def handle_request(self):
        body = self.read_body()
        request = {
            "method": self.command,
            "path": self.path,
            "headers": {k: v for k, v in self.headers.items() if keep_header(k)},
            "body": pack_body(body),
        }
        try:
            response = self.server.forward(request)
        except requests.RequestException:
            self.send_error(502, "The API did not answer")
            return

        data = unpack_body(response["body"])
        self.send_response_only(response["status"])
        for name, value in response["headers"]:
            self.send_header(name, value)
        if response["status"] not in (204, 304):
            self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = handle_request

    def log_message(self, *args):
        pass  # the built-in server prints every request; the recording already has them


@contextmanager
def running_recorder(api_url, file, port=0):
    """Run the recorder in the background while the `with` block is active. Port 0 = any free port."""
    try:
        server = RecorderServer(port, api_url, file)
    except OSError as error:
        raise SidequakeError(f"could not use port {port}: {error}") from None
    thread = threading.Thread(target=server.serve_forever, args=(0.05,))  # check for shutdown every 0.05 s
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def load_traffic(path):
    """Read a traffic file: a JSON list of {"method", "path"} with optional "json", "headers", "save".

    "save": {"order": "id"} keeps the "id" field of the answer, and later requests can use it by
    writing {order} in their path or JSON.
    """
    try:
        with open(path, encoding="utf-8") as file:
            traffic = json.load(file)
        result = []
        for item in traffic:
            headers = dict(item.get("headers", {}))
            body = ""
            if "json" in item:
                headers["Content-Type"] = "application/json"
                body = json.dumps(item["json"])
            result.append({"method": item["method"], "path": item["path"], "headers": headers, "body": body,
                           "save": dict(item.get("save", {}))})
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise SidequakeError(f"{path} is not a valid traffic file: {error!r}") from None
    if not result:
        raise SidequakeError(f"{path} has no requests")
    return result


def send_traffic(traffic, address):
    """Send every request from a traffic file, filling in values saved from earlier answers."""
    saved = {}
    for item in traffic:
        path, body = item["path"], item["body"]
        for name, value in saved.items():
            path = path.replace("{" + name + "}", value)
            body = body.replace("{" + name + "}", value)
        response = send(address, {**item, "path": path, "body": body})
        for name, field in item["save"].items():
            try:
                saved[name] = str(json.loads(unpack_body(response["body"]))[field])
            except (ValueError, KeyError, TypeError):
                raise SidequakeError(f'{item["method"]} {path}: the answer has no "{field}" to save') from None
