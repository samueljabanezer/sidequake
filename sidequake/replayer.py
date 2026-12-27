"""The replayer: sends recorded requests to a changed API and compares the answers."""
from urllib.parse import urlsplit

import requests

from sidequake.app_runner import is_listening
from sidequake.compare import compare_responses
from sidequake.exchange import send


def replay(exchanges, api_url, ignore=()):
    """Replay every request in order. Returns one result per request, changed or not."""
    results = []
    api_is_down = False
    for exchange in exchanges:
        request, old = exchange["request"], exchange["response"]
        new, problem = None, "the API had stopped"
        if not api_is_down:
            try:
                new = send(api_url, request)
            except requests.RequestException as error:
                problem = type(error).__name__
                # If the API crashed, do not wait for a timeout on every request that is left.
                api_is_down = not is_listening(urlsplit(api_url).port)

        if new is None:
            # No answer at all is also a change: the old version did answer this request.
            differences = [("answer", f"status {old['status']}", f"none ({problem})")]
        else:
            differences = compare_responses(old, new, ignore)
        results.append({"request": request, "old": old, "new": new, "differences": differences})
    return results
