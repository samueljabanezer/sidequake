import sys
import uuid
from datetime import datetime, timezone

from flask import Flask, jsonify, request

PAGE_SIZE = 3
FEE = 0.01


def create_app():
    app = Flask(__name__)
    accounts = {}
    history = {}
    transfers_by_key = {}

    @app.post("/accounts")
    def open_account():
        account = {"id": str(uuid.uuid4()), "owner": request.get_json()["owner"], "balance": 0}
        accounts[account["id"]] = account
        history[account["id"]] = []
        return jsonify(account), 201

    @app.get("/accounts/<account_id>")
    def get_account(account_id):
        if account_id not in accounts:
            return jsonify(error="no such account"), 404
        return jsonify(accounts[account_id])

    @app.post("/accounts/<account_id>/deposit")
    def deposit(account_id):
        if account_id not in accounts:
            return jsonify(error="no such account"), 404
        amount = request.get_json()["amount"]
        if amount <= 0:
            return jsonify(error="amount must be above 0"), 400
        account = accounts[account_id]
        account["balance"] = round(account["balance"] + amount, 2)
        history[account_id].append({"kind": "deposit", "amount": amount})
        return jsonify(account)

    @app.post("/transfers")
    def transfer():
        data = request.get_json()
        sender, receiver = accounts.get(data["from"]), accounts.get(data["to"])
        if sender is None or receiver is None:
            return jsonify(error="no such account"), 404
        amount, key = data["amount"], data.get("key")
        if amount <= 0:
            return jsonify(error="amount must be above 0"), 400
        if key is not None and (sender["id"], key) in transfers_by_key:
            return jsonify(transfers_by_key[sender["id"], key]), 200
        fee = round(amount * FEE, 2)
        if sender["balance"] < round(amount + fee, 2):
            return jsonify(error="not enough money"), 409
        sender["balance"] = round(sender["balance"] - amount - fee, 2)
        receiver["balance"] = round(receiver["balance"] + amount, 2)
        history[sender["id"]].append({"kind": "sent", "amount": amount})
        history[receiver["id"]].append({"kind": "received", "amount": amount})
        result = {
            "id": str(uuid.uuid4()),
            "from": sender["id"],
            "to": receiver["id"],
            "amount": amount,
            "fee": fee,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if key is not None:
            transfers_by_key[sender["id"], key] = result
        return jsonify(result), 201

    @app.get("/accounts/<account_id>/history")
    def get_history(account_id):
        if account_id not in accounts:
            return jsonify(error="no such account"), 404
        page = request.args.get("page", 1, type=int)
        newest_first = history[account_id][::-1]
        start = (page - 1) * PAGE_SIZE
        return jsonify(newest_first[start:start + PAGE_SIZE])

    return app


if __name__ == "__main__":
    create_app().run(port=int(sys.argv[1]))
