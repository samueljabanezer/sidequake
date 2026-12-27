import sys
import uuid
from datetime import date, datetime, timedelta, timezone

from flask import Flask, jsonify, request

LOAN_DAYS = 14
MAX_LOANS = 3
FINE_PER_DAY = 5


def create_app():
    app = Flask(__name__)
    books = [
        {"id": 1, "title": "The Guide", "author": "R. K. Narayan", "free": 2},
        {"id": 2, "title": "Malgudi Days", "author": "R. K. Narayan", "free": 1},
        {"id": 3, "title": "Train to Pakistan", "author": "Khushwant Singh", "free": 3},
        {"id": 4, "title": "Panchatantra", "author": None, "free": 2},
        {"id": 5, "title": "Wings of Fire", "author": "A. P. J. Abdul Kalam", "free": 5},
    ]
    loans = {}

    def find_book(book_id):
        return next((book for book in books if book["id"] == book_id), None)

    def loans_of(member):
        return [loan for loan in loans.values() if loan["member"] == member]

    @app.get("/books")
    def list_books():
        author = request.args.get("author", "").lower()
        if not author:
            return jsonify(books)
        return jsonify([book for book in books if book["author"] and author in book["author"].lower()])

    @app.post("/loans")
    def borrow():
        data = request.get_json()
        book = find_book(data["book_id"])
        if book is None:
            return jsonify(error="no such book"), 404
        open_loans = [loan for loan in loans_of(data["member"]) if loan["returned"] is None]
        if len(open_loans) >= MAX_LOANS:
            return jsonify(error="too many books"), 403
        if book["free"] < 1:
            return jsonify(error="no copies left"), 409
        book["free"] -= 1
        loan = {
            "id": str(uuid.uuid4()),
            "member": data["member"],
            "book_id": book["id"],
            "due": (date.fromisoformat(data["date"]) + timedelta(days=LOAN_DAYS)).isoformat(),
            "returned": None,
            "fine": 0,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        loans[loan["id"]] = loan
        return jsonify(loan), 201

    @app.post("/loans/<loan_id>/return")
    def give_back(loan_id):
        loan = loans.get(loan_id)
        if loan is None:
            return jsonify(error="no such loan"), 404
        if loan["returned"] is not None:
            return jsonify(error="already returned"), 409
        returned = date.fromisoformat(request.get_json()["date"])
        days_late = (returned - date.fromisoformat(loan["due"])).days
        loan["returned"] = returned.isoformat()
        loan["fine"] = max(0, days_late) * FINE_PER_DAY
        find_book(loan["book_id"])["free"] += 1
        return jsonify(loan)

    @app.get("/members/<member>/loans")
    def member_loans(member):
        return jsonify(loans_of(member))

    @app.get("/members/<member>/fines")
    def member_fines(member):
        return jsonify(total=sum(loan["fine"] for loan in loans_of(member)))

    return app


if __name__ == "__main__":
    create_app().run(port=int(sys.argv[1]))
