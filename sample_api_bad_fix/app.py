"""Sample API: a small college canteen.

This copy has a careless fix. The only code change is in clean(), which now also converts to small
letters. The search bug is gone, but coupon codes go through clean() too, so SAVE10 stops working.
"""
import sys
import uuid
from datetime import datetime, timezone

from flask import Flask, jsonify, request

MENU = [
    {"id": 1, "name": "masala dosa", "price": 60},
    {"id": 2, "name": "plain dosa", "price": 45},
    {"id": 3, "name": "idli", "price": 30},
    {"id": 4, "name": "filter coffee", "price": 20},
]
COUPONS = {"SAVE10": 10, "FRESHER20": 20}  # code -> percent off


def clean(text):
    """Tidy text typed by a user. Used for both the menu search and coupon codes."""
    return (text or "").strip().lower()


def create_app():
    """Build the API with its own empty order list, so every start is the same."""
    app = Flask(__name__)
    orders = {}

    @app.get("/menu")
    def menu():
        wanted = clean(request.args.get("search"))
        return jsonify([item for item in MENU if wanted in item["name"]])

    @app.post("/orders")
    def create_order():
        data = request.get_json(silent=True) or {}
        item = next((i for i in MENU if i["id"] == data.get("item_id")), None)
        quantity = data.get("quantity", 1)
        if item is None:
            return jsonify(error="no such item"), 404
        if type(quantity) is not int or quantity < 1:
            return jsonify(error="quantity must be 1 or more"), 400

        discount = COUPONS.get(clean(data.get("coupon")), 0)
        order = {
            "id": str(uuid.uuid4()),
            "item": item["name"],
            "quantity": quantity,
            "discount_percent": discount,
            "total": item["price"] * quantity * (100 - discount) / 100,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        orders[order["id"]] = order
        return jsonify(order), 201

    @app.get("/orders/<order_id>")
    def get_order(order_id):
        if order_id not in orders:
            return jsonify(error="no such order"), 404
        return jsonify(orders[order_id])

    return app


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    create_app().run(port=port)
