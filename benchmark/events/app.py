import random
import sys
from datetime import datetime, timezone

from flask import Flask, jsonify, request


def same_person(first, second):
    return first.strip().lower() == second.strip().lower()


def create_app():
    app = Flask(__name__)
    events = {
        1: {"id": 1, "name": "Robotics workshop", "seats": 30, "free": 30},
        2: {"id": 2, "name": "Music night", "seats": 6, "free": 6},
        3: {"id": 3, "name": "Chess final", "seats": 2, "free": 2},
    }
    bookings = {}

    def confirmed(event_id):
        return [b for b in bookings.values() if b["event_id"] == event_id and b["status"] == "confirmed"]

    @app.get("/events")
    def list_events():
        return jsonify(list(events.values()))

    @app.post("/bookings")
    def book():
        data = request.get_json()
        event = events.get(data["event_id"])
        if event is None:
            return jsonify(error="no such event"), 404
        seats = data["seats"]
        if seats < 1 or seats > 4:
            return jsonify(error="book 1 to 4 seats"), 400
        if any(same_person(b["email"], data["email"]) for b in confirmed(event["id"])):
            return jsonify(error="already booked"), 409
        if event["free"] < seats:
            return jsonify(error="not enough seats"), 409
        event["free"] -= seats
        booking = {
            "code": f"BK-{random.randrange(10**6, 10**7)}",
            "event_id": event["id"],
            "email": data["email"].strip(),
            "seats": seats,
            "status": "confirmed",
            "booked_at": datetime.now(timezone.utc).isoformat(),
        }
        bookings[booking["code"]] = booking
        return jsonify(booking), 201

    @app.delete("/bookings/<code>")
    def cancel(code):
        booking = bookings.get(code)
        if booking is None:
            return jsonify(error="no such booking"), 404
        if booking["status"] == "cancelled":
            return jsonify(error="already cancelled"), 409
        booking["status"] = "cancelled"
        events[booking["event_id"]]["free"] += booking["seats"]
        return jsonify(booking)

    @app.get("/bookings")
    def bookings_of():
        email = request.args.get("email", "")
        return jsonify([b for b in bookings.values() if same_person(b["email"], email)])

    @app.get("/events/<int:event_id>/attendees")
    def attendees(event_id):
        if event_id not in events:
            return jsonify(error="no such event"), 404
        people = sorted(confirmed(event_id), key=lambda b: b["email"].lower())
        return jsonify([{"email": b["email"], "seats": b["seats"]} for b in people])

    return app


if __name__ == "__main__":
    create_app().run(port=int(sys.argv[1]))
