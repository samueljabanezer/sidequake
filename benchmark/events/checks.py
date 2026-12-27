"""Hidden checks, written from SPEC.md. They decide whether a fix is good. Sidequake never sees them."""


def book(client, event_id=1, email="x@example.com", seats=1):
    return client.post("/bookings", json={"event_id": event_id, "email": email, "seats": seats})


def cancel(client, booking):
    return client.delete(f"/bookings/{booking.json['code']}")


def free(client, event_id=1):
    return client.get("/events").json[event_id - 1]["free"]


def attendees(client, event_id=1):
    return client.get(f"/events/{event_id}/attendees").json


def check_event_fields(client):
    assert client.get("/events").json[1] == {"id": 2, "name": "Music night", "seats": 6, "free": 6}


def check_booking_fields_and_email_as_typed(client):
    answer = book(client, email="  Tara@Example.com ", seats=3)
    assert answer.status_code == 201
    assert set(answer.json) == {"code", "event_id", "email", "seats", "status", "booked_at"}
    assert (answer.json["email"], answer.json["seats"], answer.json["status"]) == ("Tara@Example.com", 3, "confirmed")
    assert attendees(client) == [{"email": "Tara@Example.com", "seats": 3}]


def check_seat_limits(client):
    assert [book(client, seats=n).status_code for n in (0, -1, 5)] == [400, 400, 400]
    assert book(client, seats=4).status_code == 201


def check_all_seats_can_be_sold_but_not_more(client):
    assert book(client, 3, seats=3).status_code == 409
    assert book(client, 3, seats=2).status_code == 201
    assert free(client, 3) == 0
    assert book(client, 3, "y@example.com").status_code == 409


def check_one_booking_per_person_and_event(client):
    book(client, email="Nila@example.com")
    for email in ("Nila@example.com", "nila@EXAMPLE.com", " nila@example.com "):
        assert book(client, email=email).status_code == 409, email
    assert free(client) == 29
    assert book(client, 2, "nila@example.com").status_code == 201
    assert book(client, email="nila2@example.com").status_code == 201


def check_cancel_frees_all_seats_once(client):
    booking = book(client, seats=3)
    other = book(client, email="y@example.com", seats=2)
    answer = cancel(client, booking)
    assert answer.status_code == 200 and answer.json["status"] == "cancelled" and answer.json["seats"] == 3
    assert free(client) == 28
    assert cancel(client, booking).status_code == 409
    assert free(client) == 28
    cancel(client, other)
    assert free(client) == 30


def check_can_book_again_after_cancelling(client):
    cancel(client, book(client))
    assert book(client).status_code == 201


def check_bookings_of_a_person(client):
    cancel(client, book(client, email="Nila@example.com"))
    book(client, 2, "nila@example.com")
    found = client.get("/bookings", query_string={"email": "NILA@example.com"}).json
    assert [(b["event_id"], b["status"]) for b in found] == [(1, "cancelled"), (2, "confirmed")]
    assert client.get("/bookings", query_string={"email": "nobody@example.com"}).json == []


def check_attendees_are_confirmed_and_sorted(client):
    book(client, email="zoya@example.com")
    gone = book(client, email="mani@example.com")
    book(client, email="Bala@example.com", seats=2)
    book(client, 2, "other@example.com")
    cancel(client, gone)
    assert attendees(client) == [{"email": "Bala@example.com", "seats": 2}, {"email": "zoya@example.com", "seats": 1}]


def check_errors(client):
    assert book(client, 77).status_code == 404
    assert client.delete("/bookings/nope").status_code == 404
    assert client.get("/events/77/attendees").status_code == 404
