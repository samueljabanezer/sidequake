"""The small test suite that comes with the API."""


def open_account(client, money=0):
    account_id = client.post("/accounts", json={"owner": "x"}).json["id"]
    if money:
        client.post(f"/accounts/{account_id}/deposit", json={"amount": money})
    return account_id


def test_deposit(client):
    assert client.get(f"/accounts/{open_account(client, 100)}").json["balance"] == 100


def test_transfer(client):
    a, b = open_account(client, 500), open_account(client)
    assert client.post("/transfers", json={"from": a, "to": b, "amount": 100}).status_code == 201
    assert client.get(f"/accounts/{a}").json["balance"] == 399
    assert client.get(f"/accounts/{b}").json["balance"] == 100


def test_not_enough_money(client):
    a, b = open_account(client, 10), open_account(client)
    assert client.post("/transfers", json={"from": a, "to": b, "amount": 100}).status_code == 409


def test_history(client):
    a = open_account(client, 10)
    assert client.get(f"/accounts/{a}/history").status_code == 200
