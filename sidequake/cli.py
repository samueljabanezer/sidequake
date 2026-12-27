"""The command line: `sidequake record` and `sidequake replay`."""
import argparse
import json
import re
import sys
import time
from pathlib import Path

from sidequake.app_runner import running_app
from sidequake.bug import check_answer, load_bug
from sidequake.compare import find_slow
from sidequake.errors import SidequakeError
from sidequake.exchange import load_recording
from sidequake.noise import learn_noise
from sidequake.recorder import load_traffic, running_recorder, send_traffic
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
                    send_traffic(traffic, address)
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


def run_replay(command, exchanges, ignore, noise=None):
    """Start one version of the API, replay everything on it, and stop it."""
    with running_app(command) as api_url:
        return replay(exchanges, api_url, ignore, noise)


def replay_command(args):
    exchanges = load_recording(args.recording)
    right_answers = load_bug(args.bug, exchanges) if args.bug else {}

    old_runs = []
    if args.old_app:
        # Twice, because a value can stay the same once by luck.
        old_runs = [run_replay(args.old_app, exchanges, args.ignore) for _ in range(2)]
        noise = learn_noise(old_runs)
    else:
        noise = [{} for _ in exchanges]

    results = run_replay(args.app, exchanges, args.ignore, noise)
    slow = find_slow(exchanges, old_runs, results)
    if slow:
        # One slow answer can be bad luck, so start again and keep only those that are slow twice.
        again = find_slow(exchanges, old_runs, run_replay(args.app, exchanges, args.ignore, noise))
        for number in slow.keys() & again.keys():
            results[number]["differences"].append(slow[number])

    failed = False
    for number, result in enumerate(results):
        if number in right_answers and result["new"] is not None:
            wrong = check_answer(right_answers[number], result["new"])
            wrong += [d for d in result["differences"] if d[0] == "time"]
            print_result("NOT FIXED" if wrong else "FIXED", result["request"], wrong, "should be {}, but is {}")
            failed = failed or bool(wrong)
        elif result["differences"]:
            label = "BROKEN" if args.bug else "CHANGED"
            print_result(label, result["request"], result["differences"], "{} -> {}")
            failed = True

    if args.old_app:
        fields = sorted({re.sub(r"\[\d+\]", "[]", where) for request in noise for where in request})
        print(f"Fields that change by themselves: {', '.join(fields) or 'none'}")
    changed = sum(bool(result["differences"]) for result in results)
    print(f"{len(results)} requests replayed, {changed} changed, {len(results) - changed} the same")
    if args.bug:
        print("FAIL: do not merge this yet" if failed else "PASS: the bug is fixed and no other recorded answer changed")
    return CHANGED if failed else SAME


def print_result(label, request, differences, template):
    print(f"{label}  {request['method']} {request['path']}")
    if request["body"]:
        print(f"  sent: {shorten(request['body'])}")
    for where, old, new in differences:
        print(f"  {where}: {template.format(shorten(old), shorten(new))}")
    print()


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
    replay_.add_argument("--old-app", help="command that starts the version you recorded; it is replayed "
                                           "too, to learn which fields change by themselves")
    replay_.add_argument("--bug", help="JSON file with the answers the fix is supposed to change")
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
