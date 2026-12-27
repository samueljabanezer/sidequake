"""A small web page, only on this computer, that shows saved reports."""
import json
from pathlib import Path

from flask import Flask, abort, render_template

from sidequake.exchange import unpack_body
from sidequake.report import count, verdict_text


def pretty(answer):
    """Show JSON with one field per line. Anything else is shown as it is."""
    if answer is None:
        return "(no answer)"
    try:
        return json.dumps(json.loads(unpack_body(answer["body"])), indent=2, ensure_ascii=False)
    except ValueError:
        return answer["body"] if isinstance(answer["body"], str) else "(binary data)"


def create_dashboard(folder):
    app = Flask(__name__)
    app.jinja_env.filters["pretty"] = pretty
    app.jinja_env.globals.update(count=count, verdict_text=verdict_text)

    def load_reports():
        """Read every report in the folder, newest first. Skip files that are not reports."""
        reports = {}
        for path in Path(folder).glob("*.json"):
            try:
                report = json.loads(path.read_text(encoding="utf-8"))
                report["verdict"], report["items"], report["created"]
                reports[path.stem] = report
            except (ValueError, KeyError, TypeError):
                continue
        return dict(sorted(reports.items(), key=lambda item: item[1]["created"], reverse=True))

    @app.get("/")
    def runs():
        return render_template("runs.html", reports=load_reports(), folder=folder)

    @app.get("/run/<name>")
    def run(name):
        # Look the name up instead of opening it as a path, so nobody can ask for other files.
        report = load_reports().get(name) or abort(404)
        return render_template("run.html", name=name, report=report)

    return app
