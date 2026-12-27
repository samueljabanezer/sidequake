"""The small test suite that comes with the API."""


def book(client, event_id=1, email="x@example.com", seats=1):
    return client.post("/bookings", json={"event_id": event_id, "email": email, "seats": seats})


def test_list_events(client):
    assert len(client.get("/events").json) == 3


def test_book(client):
    assert book(client, seats=2).status_code == 201
    assert client.get("/events").json[0]["free"] == 28


def test_cancel(client):
    code = book(client).json["code"]
    assert client.delete(f"/bookings/{code}").json["status"] == "cancelled"


def test_attendees(client):
    book(client)
    assert client.get("/events/1/attendees").json == [{"email": "x@example.com", "seats": 1}]
