# Sidequake

A fix for one bug in a web API can quietly break something else. Sidequake records what the API
answers today, sends the same requests to the changed version, and fails if any answer changed that
was not supposed to.

![The dashboard shows a failed run: a coupon stopped working after a search fix](docs/dashboard.jpg)

**In a [benchmark](benchmark/README.md) of 46 fixes for 9 planted bugs**, it caught 16 of 22 bad fixes and blocked
none of the 24 good ones. The APIs' own small tests caught 3 of the 22. This needs a complete bug file: when the file named
only the reported request, it wrongly blocked 16 of the 24 good fixes. All 6 misses were requests nobody had recorded.

## Try it

You need Python 3.12 or newer. The tests run on GitHub with Linux (3.12 and 3.14) and Windows (3.14). In PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

**1. Record** the sample API, a small college canteen:

```powershell
sidequake record --app "python sample_api/app.py {port}" --traffic sample_api/traffic.json --out recordings/canteen.jsonl
```

**2. Check a fix.** The menu search has a bug: `Dosa` finds nothing. This copy fixes it, but carelessly:

```powershell
sidequake replay recordings/canteen.jsonl --old-app "python sample_api/app.py {port}" --app "python sample_api_bad_fix/app.py {port}" --bug sample_api/bug.json
```

```
FIXED  #3 GET /menu?search=Dosa

BROKEN  #6 POST /orders
  sent: {"item_id": 3, "quantity": 4, "coupon": "SAVE10"}
  body.discount_percent: 10 -> 0
  body.total: 108.0 -> 120.0

BROKEN  #7 GET /orders/d8fe6be7-5735-4fdc-90f1-34f20c00d45a
  body.discount_percent: 10 -> 0
  body.total: 108.0 -> 120.0

Fields that change by themselves: body.created_at, body.id
10 requests replayed: 1 fixed, 2 broken, 7 same
FAIL: do not merge this yet
```

The search works now, but the coupon stopped working. Use `sample_api_good_fix` instead to see a pass.

**3. See it in the browser.** Add `--report reports/bad-fix.json` to the replay command, then run:

```powershell
sidequake dashboard reports
```

## On GitHub

[action.yml](action.yml) runs the same check on a pull request. It starts the version before and after the change, writes the
result on the summary page of the check, and fails if the change is unsafe. This repo uses it for the sample API in
[sidequake.yml](.github/workflows/sidequake.yml). The demo pull requests show a careless fix that fails and a
careful one that passes. The main part:

```yaml
- uses: ./old
  with:
    old-app: python old/sample_api/app.py {port}
    new-app: python new/sample_api/app.py {port}
    traffic: old/sample_api/traffic.json
    bug: new/sidequake-bug.json
```

The tool and the traffic come from the version before the change, so a pull request cannot quietly change them.
The bug file comes from the pull request, so a reviewer should read it.

## How it decides

- **Harmless differences.** With `--old-app`, the old version is replayed twice as well. Fields that
  differ there, such as dates and random IDs, change by themselves. In the new version they may have
  a new value, but not a new kind of value: a date that becomes null is still reported.
- **Random IDs.** If the API gives a new order ID on replay, later requests use the new one, and later
  answers must contain it.
- **The bug file** (`--bug`) lists the requests the fix should change and their right answers. Those
  must match, and everything else must stay the same. See [sample_api/bug.json](sample_api/bug.json).
  Write `"<any>"` for a value nobody can know in advance.
- **Speed.** An answer fails if it takes over 3 times as long as before and at least 200 ms longer, in
  two separate runs.

## Good to know

- `{port}` is filled in by Sidequake, which picks a free port and starts and stops the API itself.
- Without `--traffic`, `record` prints an address. Send your own requests there and press Ctrl+C to stop.
- Without `--bug`, every change is listed as CHANGED and you decide.
- `--ignore created_at` skips a JSON field completely. Use it once per field.
- In a traffic file, `"save": {"order": "id"}` keeps a value from an answer, and `{order}` uses it later.
- Exit code: 0 passed or nothing changed, 1 failed or something changed, 2 it could not run.
- Recordings hold passwords and tokens exactly as sent. Use test data only.

## Limits right now

- It only knows the requests in the recording. A break anywhere else is missed.
- A wrong value inside a field that always changes is missed if it is the same kind of value. The
  noisy fields are printed so that you can check them. If a plain text or HTML page contains a time,
  the whole page counts as one noisy field.
- A right fix can be blocked if it changes later answers too. For example, if an order that used to
  fail now works, a later list of orders gets longer. Those requests must be added to the bug file. In the
  benchmark this was the most common problem.
- The API must start with the same data each time.
- Short number IDs, below 1000, are not swapped, because they could be a price or a quantity.
- Of the response headers, only the content type is compared.

## Tests

```powershell
pytest
```

## Where the idea came from

"AI War Room", a project I built alone in a 24-hour hackathon at VIT Chennai in December 2026. This
code is written fresh. Record and replay is not a new idea: [DESIGN.md](DESIGN.md) lists similar tools and what is different here.

The idea and the hackathon version are mine. I built this version together with Claude Code, an AI coding tool.
