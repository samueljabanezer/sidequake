"""Hidden checks, written from SPEC.md. They decide whether a fix is good. Sidequake never sees them."""


def borrow(client, member="x", book_id=5, date="2026-01-01"):
    return client.post("/loans", json={"member": member, "book_id": book_id, "date": date})


def give_back(client, loan, date="2026-01-02"):
    return client.post(f"/loans/{loan.json['id']}/return", json={"date": date})


def check_full_list_keeps_book_without_author(client):
    books = client.get("/books").json
    assert [b["id"] for b in books] == [1, 2, 3, 4, 5]
    assert set(books[3]) == {"id", "title", "author", "free"} and books[3]["author"] is None


def check_empty_author_search_is_the_full_list(client):
    assert len(client.get("/books?author=").json) == 5


def check_author_search_ignores_capitals_and_order_is_kept(client):
    for text in ("narayan", "NARAYAN", "r. k."):
        assert [b["id"] for b in client.get("/books", query_string={"author": text}).json] == [1, 2]


def check_book_without_author_never_matches(client):
    for text in ("none", "null", "unknown", "a"):
        assert 4 not in [b["id"] for b in client.get("/books", query_string={"author": text}).json]


def check_loan_fields(client):
    loan = borrow(client)
    assert loan.status_code == 201
    assert set(loan.json) == {"id", "member", "book_id", "due", "returned", "fine", "created_at"}
    assert loan.json["due"] == "2026-01-15" and loan.json["returned"] is None and loan.json["fine"] == 0


def check_copies_go_down_and_up(client):
    loan = borrow(client, book_id=2)
    assert client.get("/books").json[1]["free"] == 0
    assert borrow(client, "y", 2).status_code == 409
    give_back(client, loan)
    assert client.get("/books").json[1]["free"] == 1
    assert borrow(client, "y", 2).status_code == 201


def check_three_loans_allowed_and_fourth_refused(client):
    assert [borrow(client).status_code for _ in range(4)] == [201, 201, 201, 403]
    assert client.get("/books").json[4]["free"] == 2
    assert len(client.get("/members/x/loans").json) == 3


def check_limit_is_per_member(client):
    for _ in range(3):
        borrow(client)
    assert borrow(client, "y").status_code == 201


def check_returned_books_do_not_count(client):
    for _ in range(5):
        give_back(client, borrow(client))
    assert borrow(client).status_code == 201


def check_fines(client):
    for day, fine in (("2026-01-01", 0), ("2026-01-14", 0), ("2026-01-15", 0), ("2026-01-16", 5), ("2026-02-14", 150)):
        assert give_back(client, borrow(client), day).json["fine"] == fine, day


def check_fines_are_summed_per_member(client):
    give_back(client, borrow(client), "2026-01-17")
    give_back(client, borrow(client), "2026-01-18")
    give_back(client, borrow(client, "y"), "2026-01-16")
    assert client.get("/members/x/fines").json == {"total": 25}
    assert client.get("/members/y/fines").json == {"total": 5}
    assert client.get("/members/z/fines").json == {"total": 0}


def check_second_return_changes_nothing(client):
    loan = borrow(client)
    give_back(client, loan, "2026-01-16")
    assert give_back(client, loan, "2026-03-01").status_code == 409
    assert client.get("/members/x/fines").json == {"total": 5}
    assert client.get("/books").json[4]["free"] == 5


def check_errors(client):
    assert borrow(client, book_id=77).status_code == 404
    assert client.post("/loans/nope/return", json={"date": "2026-01-01"}).status_code == 404


def check_member_loans_oldest_first(client):
    for book_id in (5, 1, 3):
        borrow(client, book_id=book_id)
    assert [loan["book_id"] for loan in client.get("/members/x/loans").json] == [5, 1, 3]
    assert client.get("/members/nobody/loans").json == []
