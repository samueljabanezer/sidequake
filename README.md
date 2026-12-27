# Sidequake

A fix for one bug in a web API can quietly break something else. Sidequake records what the API
answers today, sends the same requests to the changed version, and shows every answer that changed.

**Status: early.** Recording, replaying and a basic comparison work. Learning which differences are
harmless, the dashboard, the GitHub check and the benchmark are planned. See [DESIGN.md](DESIGN.md).

## Try it

You need Python 3.12 or newer. It has been tested only on Windows 11 with Python 3.14 so far. In PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

**1. Record** the sample API, a small college canteen:

```powershell
sidequake record --app "python sample_api/app.py {port}" --traffic sample_api/traffic.json --out recordings/canteen.jsonl
```

**2. Replay** on a changed copy. Its menu search bug was fixed, but carelessly:

```powershell
sidequake replay recordings/canteen.jsonl --app "python sample_api_changed/app.py {port}" --ignore created_at
```

```
CHANGED  GET /menu?search=Dosa
  body[0]: (missing) -> {"id": 1, "name": "masala dosa", "price": 60}
  body[1]: (missing) -> {"id": 2, "name": "plain dosa", "price": 45}

CHANGED  POST /orders
  sent: {"item_id": 3, "quantity": 4, "coupon": "SAVE10"}
  body.discount_percent: 10 -> 0
  body.total: 108.0 -> 120.0

CHANGED  GET /orders/2
  body.discount_percent: 10 -> 0
  body.total: 108.0 -> 120.0

10 requests replayed, 3 changed, 7 the same
```

The first change is the fix. The other two are the damage: the coupon stopped working.

## Good to know

- `{port}` is filled in by Sidequake, which picks a free port and starts and stops the API itself.
- Without `--traffic`, `record` prints an address. Send your own requests there and press Ctrl+C to stop.
- `--ignore created_at` skips a JSON field. Use it once per field.
- Exit code: 0 nothing changed, 1 something changed, 2 it could not run.
- Recordings hold passwords and tokens exactly as sent. Use test data only.

## Limits right now

- It cannot tell a wanted change from a harmful one. You read the list and decide.
- The API must start with the same data each time.
- If the API makes random IDs that later requests use, those requests will fail on replay.
- Response time is recorded but not compared. Response headers are recorded but not compared.

## Tests

```powershell
pytest
```

## Where the idea came from

"AI War Room", a project I built alone in a 24-hour hackathon at VIT Chennai in December 2026. This
code is written fresh. Record and replay is not a new idea: [DESIGN.md](DESIGN.md) lists similar tools.
