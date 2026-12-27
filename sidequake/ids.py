"""Remembers which new ID replaced which recorded ID, and swaps them in later requests.

Recorded: POST /orders gave ID "aaa", then GET /orders/aaa.
Replayed: POST /orders gives ID "bbb", so the next request must be GET /orders/bbb.
"""
import re
from http.cookies import CookieError, SimpleCookie

from sidequake.noise import kind


def looks_like_id(where, value):
    """Only swap values that are very unlikely to appear somewhere else by chance."""
    if isinstance(value, str):
        return len(value) >= 8 and any(c.isdigit() for c in value) and " " not in value and kind(value) != "date"
    # A number such as 2 could be a quantity or a price, so be strict: a long number in an "id" field.
    return type(value) is int and value >= 1000 and where.lower().endswith("id")


class IdMap:
    def __init__(self):
        self.new_ids = {}  # recorded ID -> ID in this replay

    def learn(self, where, recorded, replayed):
        if type(recorded) is type(replayed) and looks_like_id(where, recorded):
            self.new_ids[str(recorded)] = str(replayed)

    def learn_cookies(self, old, new):
        """Session cookies are often random too, and later requests send them back."""
        old_cookies, new_cookies = read_cookies(old), read_cookies(new)
        for name in old_cookies.keys() & new_cookies.keys():
            if old_cookies[name] != new_cookies[name]:
                self.learn(f"cookie.{name}", old_cookies[name], new_cookies[name])

    def swap(self, text):
        """Replace recorded IDs in some text. Only whole IDs match, never part of a longer word."""
        if not self.new_ids or not isinstance(text, str):
            return text
        any_id = "|".join(re.escape(i) for i in sorted(self.new_ids, key=len, reverse=True))
        return re.sub(rf"(?<![A-Za-z0-9])({any_id})(?![A-Za-z0-9])", lambda m: self.new_ids[m[1]], text)

    def swap_request(self, request):
        return {
            "method": request["method"],
            "path": self.swap(request["path"]),
            "headers": {name: self.swap(value) for name, value in request["headers"].items()},
            "body": self.swap(request["body"]),
        }


def read_cookies(response):
    cookies = {}
    for name, value in response["headers"]:
        if name.lower() == "set-cookie":
            try:
                cookies.update({key: item.value for key, item in SimpleCookie(value).items()})
            except CookieError:
                pass
    return cookies
