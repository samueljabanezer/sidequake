"""The replayer: sends recorded requests to an API and compares the answers with the recording."""
from urllib.parse import urlsplit

import requests

from sidequake.app_runner import is_listening
from sidequake.compare import compare_responses
from sidequake.exchange import send
from sidequake.ids import IdMap
from sidequake.noise import is_noise


def replay(exchanges, api_url, ignore=(), noise=None):
    """Replay every request in order. Returns one result per request, changed or not.

    noise is what learn_noise() returned. Leave it out when replaying the old version: nothing is
    known yet, so every difference is kept, and every changed ID is accepted as the new one.
    """
    results = []
    ids = IdMap()
    api_is_down = False
    for number, exchange in enumerate(exchanges):
        request, old = exchange["request"], exchange["response"]
        new, problem = None, "the API had stopped"
        if not api_is_down:
            try:
                new = send(api_url, ids.swap_request(request))
            except requests.RequestException as error:
                problem = type(error).__name__
                # If the API crashed, do not wait for a timeout on every request that is left.
                api_is_down = not is_listening(urlsplit(api_url).port)

        if new is None:
            # No answer at all is also a change: the old version did answer this request.
            differences = [("answer", f"status {old['status']}", f"none ({problem})")]
        else:
            # Swap IDs in the old answer too. Then a later answer must contain the *right* new ID.
            expected = {**old, "body": ids.swap(old["body"])}
            everything = compare_responses(expected, new, ignore)
            harmless = everything if noise is None else [d for d in everything if is_noise(d, noise[number])]
            differences = everything if noise is None else [d for d in everything if d not in harmless]
            # Learn IDs only from harmless differences. An ID that changed for no known reason is a
            # break, and swapping it everywhere would hide the damage it does later.
            for where, recorded, replayed in harmless:
                ids.learn(where, recorded, replayed)
            ids.learn_cookies(old, new)
        results.append({"request": request, "old": old, "new": new, "differences": differences})
    return results
