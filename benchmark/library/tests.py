"""The small test suite that comes with the API."""


def test_list_books(client):
    assert len(client.get("/books").json) == 5


def test_search_by_author(client):
    assert [b["id"] for b in client.get("/books?author=singh").json] == [3]


def test_borrow_and_return(client):
    loan = client.post("/loans", json={"member": "x", "book_id": 1, "date": "2026-01-01"})
    assert loan.status_code == 201
    back = client.post(f"/loans/{loan.json['id']}/return", json={"date": "2026-01-10"})
    assert back.status_code == 200 and back.json["fine"] == 0


def test_unknown_book(client):
    assert client.post("/loans", json={"member": "x", "book_id": 77, "date": "2026-01-01"}).status_code == 404
