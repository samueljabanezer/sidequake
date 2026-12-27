"""Starts an API as a separate process, waits until it is ready, and stops it afterwards."""
import os
import shlex
import shutil
import signal
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager

from sidequake.errors import SidequakeError

START_TIMEOUT_SECONDS = 30


def free_port():
    """Ask the operating system for a port nobody is using."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def split_command(command):
    """Split a command into a list, keeping Windows backslashes, and find the program on PATH."""
    if os.name == "nt":
        parts = [part.strip('"') for part in shlex.split(command, posix=False)]
    else:
        parts = shlex.split(command)
    # On Windows, starting plain "python" can skip the active virtual environment. which() does not.
    parts[0] = shutil.which(parts[0]) or parts[0]
    return parts


def is_listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def stop(process):
    """Stop the process and any processes it started."""
    if process.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=10)


@contextmanager
def running_app(command):
    """Run the API while the `with` block is active. Gives the block the API's address."""
    if "{port}" not in command:
        raise SidequakeError('--app must contain {port}, for example "python app.py {port}"')
    port = free_port()

    with tempfile.TemporaryFile() as log:
        try:
            process = subprocess.Popen(
                split_command(command.replace("{port}", str(port))),
                stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                start_new_session=os.name != "nt",
            )
        except OSError as error:
            raise SidequakeError(f"could not start the API: {error}") from None

        try:
            deadline = time.monotonic() + START_TIMEOUT_SECONDS
            while not is_listening(port):
                if process.poll() is not None or time.monotonic() > deadline:
                    reason = "stopped early" if process.poll() is not None else "did not start in time"
                    log.seek(0)
                    output = log.read().decode("utf-8", "replace")[-2000:]
                    raise SidequakeError(f"the API {reason}. Its output:\n{output}")
                time.sleep(0.05)
            yield f"http://127.0.0.1:{port}"
        finally:
            stop(process)
