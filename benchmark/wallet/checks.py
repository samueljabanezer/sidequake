"""Hidden checks, written from SPEC.md. They decide whether a fix is good. Sidequake never sees them."""


def open_account(client, *deposits):
    account_id = client.post("/accounts", json={"owner": "x"}).json["id"]
    for amount in deposits:
        assert client.post(f"/accounts/{account_id}/deposit", json={"amount": amount}).status_code == 200
    return account_id


def balance(client, account_id):
    return client.get(f"/accounts/{account_id}").json["balance"]


def send(client, sender, receiver, amount, **more):
    return client.post("/transfers", json={"from": sender, "to": receiver, "amount": amount, **more})


def check_account_fields(client):
    answer = client.post("/accounts", json={"owner": "meera"})
    assert answer.status_code == 201 and set(answer.json) == {"id", "owner", "balance"}
    assert answer.json["owner"] == "meera" and answer.json["balance"] == 0


def check_deposit_rules(client):
    a = open_account(client, 0.1, 0.2)
    assert balance(client, a) == 0.3
    for amount in (0, -1):
        assert client.post(f"/accounts/{a}/deposit", json={"amount": amount}).status_code == 400
    assert balance(client, a) == 0.3


def check_transfer_fields(client):
    a, b = open_account(client, 500), open_account(client)
    answer = send(client, a, b, 100)
    assert answer.status_code == 201
    assert set(answer.json) == {"id", "from", "to", "amount", "fee", "created_at"}
    assert (answer.json["from"], answer.json["to"], answer.json["amount"], answer.json["fee"]) == (a, b, 100, 1)
    assert type(answer.json["fee"]) in (int, float)


def check_fee_is_rounded_to_2_decimals(client):
    for amount, fee in ((99.99, 1), (12.34, 0.12), (12.99, 0.13), (150, 1.5), (0.4, 0)):
        a, b = open_account(client, 1000), open_account(client)
        assert send(client, a, b, amount).json["fee"] == fee, amount
        assert balance(client, a) == round(1000 - amount - fee, 2), amount
        assert balance(client, b) == amount


def check_fee_must_be_affordable(client):
    a, b = open_account(client, 100), open_account(client)
    assert send(client, a, b, 100).status_code == 409
    assert balance(client, a) == 100 and balance(client, b) == 0
    assert len(client.get(f"/accounts/{a}/history").json) == 1


def check_exact_balance_can_be_sent(client):
    a, b = open_account(client, 101), open_account(client)
    assert send(client, a, b, 100).status_code == 201
    assert balance(client, a) == 0


def check_bad_transfers(client):
    a, b = open_account(client, 100), open_account(client)
    assert send(client, a, b, 0).status_code == 400 and send(client, a, b, -5).status_code == 400
    assert send(client, a, "nope", 5).status_code == 404 and send(client, "nope", b, 5).status_code == 404


def check_same_key_is_charged_once(client):
    a, b = open_account(client, 1000), open_account(client)
    first, second = send(client, a, b, 100, key="k"), send(client, a, b, 100, key="k")
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json == second.json
    assert balance(client, a) == 899 and balance(client, b) == 100


def check_different_senders_can_use_the_same_key(client):
    a, b = open_account(client, 1000), open_account(client, 1000)
    assert send(client, a, b, 100, key="k").status_code == 201
    assert send(client, b, a, 10, key="k").status_code == 201


def check_equal_transfers_without_key_are_two(client):
    a, b = open_account(client, 1000), open_account(client)
    assert [send(client, a, b, 100).status_code for _ in range(2)] == [201, 201]
    assert balance(client, b) == 200


def check_refused_transfer_does_not_use_up_the_key(client):
    a, b = open_account(client, 10), open_account(client)
    assert send(client, a, b, 100, key="k").status_code == 409
    client.post(f"/accounts/{a}/deposit", json={"amount": 500})
    assert send(client, a, b, 100, key="k").status_code == 201


def check_history_pages(client):
    a = open_account(client, 1, 2, 3, 4, 5, 6, 7)

    def page(query=""):
        return [entry["amount"] for entry in client.get(f"/accounts/{a}/history{query}").json]

    assert page() == page("?page=1") == [7, 6, 5]
    assert page("?page=2") == [4, 3, 2] and page("?page=3") == [1] and page("?page=4") == []


def check_history_kinds(client):
    a, b = open_account(client, 500), open_account(client)
    send(client, a, b, 100)
    assert client.get(f"/accounts/{a}/history").json == [
        {"kind": "sent", "amount": 100}, {"kind": "deposit", "amount": 500}]
    assert client.get(f"/accounts/{b}/history").json == [{"kind": "received", "amount": 100}]


def check_unknown_account(client):
    assert client.get("/accounts/nope").status_code == 404
    assert client.get("/accounts/nope/history").status_code == 404
    assert client.post("/accounts/nope/deposit", json={"amount": 5}).status_code == 404
