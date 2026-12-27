# Wallet API

Money is a number in rupees with at most 2 decimals.

- `POST /accounts` with `owner` opens an account: 201 with `id`, `owner`, `balance` (0).
- `GET /accounts/<id>` gives the account. Unknown account: 404 (here and everywhere below).
- `POST /accounts/<id>/deposit` with `amount` adds money and gives the account.
  An amount that is not above 0 gives 400.
- `POST /transfers` with `from`, `to`, `amount` and optional `key` sends money. Answer 201 with `id`,
  `from`, `to`, `amount`, `fee`, `created_at`. The sender also pays a fee of 1%, rounded to 2 decimals.
  Not enough money for amount plus fee: 409, and nothing changes. An amount that is not above 0: 400.
  If the same sender uses the same `key` again, nothing is charged, and the first transfer is given
  again with status 200. Different senders can use the same key. Without a key, two equal transfers
  are two transfers.
- `GET /accounts/<id>/history` lists changes, newest first, 3 per page. `?page=` starts at 1, and 1 is
  the default. Each entry has `kind` (`deposit`, `sent`, `received`) and `amount` (without the fee).
  A page after the last one is an empty list.
