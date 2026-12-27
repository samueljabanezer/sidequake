"""The replayer: sends recorded requests to a changed API and compares the answers."""
import requests

from sidequake.compare import compare_responses
from sidequake.exchange import send


def replay(exchanges, api_url, ignore=()):
    """Replay every request in order. Returns one result per request, changed or not."""
    results = []
    for exchange in exchanges:
        request, old = exchange["request"], exchange["response"]
        try:
            new = send(api_url, request)
            differences = compare_responses(old, new, ignore)
        except requests.RequestException as error:
            # No answer at all is also a change: the old version did answer this request.
            new = None
            differences = [("answer", f"status {old['status']}", f"none ({type(error).__name__})")]
        results.append({"request": request, "old": old, "new": new, "differences": differences})
    return results
