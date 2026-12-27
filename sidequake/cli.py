"""The command line: `sidequake record` and `sidequake replay`."""
import argparse
import json
import sys
import time
from pathlib import Path

from sidequake.app_runner import running_app
from sidequake.errors import SidequakeError
from sidequake.exchange import load_recording, send
from sidequake.recorder import load_traffic, running_recorder
from sidequake.replayer import replay

# Exit codes, so that a script or GitHub can tell what happened.
SAME, CHANGED, COULD_NOT_RUN = 0, 1, 2


def record_command(args):
    traffic = load_traffic(args.traffic) if args.traffic else None
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Write to a temporary name first, so a failed run never replaces a good recording.
    partial = out.with_name(out.name + ".partial")

    with running_app(args.app) as api_url:
        with open(partial, "w", encoding="utf-8", newline="\n") as file:
            with running_recorder(api_url, file, args.port) as recorder:
                address = f"http://127.0.0.1:{recorder.server_port}"
                if traffic:
                    for request in traffic:
                        send(address, request)
                else:
                    print(f"Recording. Send requests to {address} and press Ctrl+C to stop.", flush=True)
                    try:
                        while True:
                            time.sleep(0.5)
                    except KeyboardInterrupt:
                        pass

    if recorder.failures:
        raise SidequakeError("these requests could not be recorded:\n  " + "\n  ".join(recorder.failures))
    if recorder.count == 0:
        raise SidequakeError("no requests were recorded")
    partial.replace(out)
    print(f"Recorded {recorder.count} requests to {out}")
    return SAME


def replay_command(args):
    exchanges = load_recording(args.recording)
    with running_app(args.app) as api_url:
        results = replay(exchanges, api_url, args.ignore)

    changed = [result for result in results if result["differences"]]
    for result in changed:
        request = result["request"]
        print(f"CHANGED  {request['method']} {request['path']}")
        if request["body"]:
            print(f"  sent: {shorten(request['body'])}")
        for where, old, new in result["differences"]:
            print(f"  {where}: {shorten(old)} -> {shorten(new)}")
        print()
    print(f"{len(results)} requests replayed, {len(changed)} changed, {len(results) - len(changed)} the same")
    return CHANGED if changed else SAME


def shorten(value, limit=120):
    text = value if isinstance(value, str) else json.dumps(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def build_parser():
    parser = argparse.ArgumentParser(prog="sidequake", description=__doc__)
    commands = parser.add_subparsers(required=True, metavar="record|replay")
    app_help = 'command that starts the API, with {port} where the port goes: "python app.py {port}"'

    record = commands.add_parser("record", help="save requests and answers from the working version")
    record.add_argument("--app", required=True, help=app_help)
    record.add_argument("--out", required=True, help="file to write, for example recordings/shop.jsonl")
    record.add_argument("--traffic", help="JSON file of requests to send; without it, you send them")
    record.add_argument("--port", type=int, default=0, help="port for the recorder (default: any free one)")
    record.set_defaults(run=record_command)

    replay_ = commands.add_parser("replay", help="send saved requests to a changed version and compare")
    replay_.add_argument("recording", help="file made by `sidequake record`")
    replay_.add_argument("--app", required=True, help=app_help)
    replay_.add_argument("--ignore", action="append", default=[], metavar="FIELD",
                         help="JSON field to skip, such as created_at; can be used many times")
    replay_.set_defaults(run=replay_command)
    return parser


def main(argv=None):
    # Some Windows terminals cannot print every character. Show an escape code instead of crashing.
    sys.stdout.reconfigure(errors="backslashreplace")
    sys.stderr.reconfigure(errors="backslashreplace")
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except (SidequakeError, OSError) as error:
        print(f"sidequake: {error}", file=sys.stderr)
        return COULD_NOT_RUN
