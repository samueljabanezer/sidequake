# Benchmark

Can Sidequake tell a good bug fix from one that breaks something else?

46 fixes for 9 planted bugs in 3 small APIs. 28 were written by hand and 18 by Claude Haiku.

## Results

"Caught" means a bad fix was stopped. "Blocked" means a good fix was stopped by mistake.

| Method | Bad caught, development (14) | Good blocked, development (16) | Bad caught, held-out (8) | Good blocked, held-out (8) |
|---|---|---|---|---|
| The reported bug is gone | 2 | 0 | 0 | 0 |
| Bug gone, and the API's own tests pass | 3 | 0 | 0 | 0 |
| Sidequake, short bug file | 12 | 13 | 6 | 3 |
| **Sidequake, full bug file** | **11** | **0** | **5** | **0** |

The held-out API (`events`) was first run after the tool was finished. One feature was added later, a check of
the content type. Both parts were then run again, and every result was the same.

- **Short bug file:** only the request from the bug report.
- **Full bug file:** every recorded request that got a wrong answer because of the bug.

## What this shows

1. **Simple checks miss most of these bad fixes.** With a full bug file, Sidequake caught 16 of 22 and blocked
   none of the 24 good ones. The API's own small tests caught 3 of 22.
2. **The bug file must be complete.** With the short one, Sidequake stopped 16 of the 24 good fixes. A bug often
   makes several recorded answers wrong, and correcting them looks like a break unless the bug file says so.
3. **All 6 misses are requests nobody recorded.** For example, one fix frees seats twice if a booking is
   cancelled twice, and the traffic never cancels twice. Sidequake is only as good as its traffic.
4. **An AI fix really did this.** In `events/cancelled-still-listed/ai-hurry`, Haiku removed cancelled bookings from
   the attendee list, as asked. It also hid them from the person's own bookings, which was not asked. The bug
   was gone and the API's own tests passed. Sidequake stopped it.

The misses:

| Fix | What it breaks |
|---|---|
| `library/fourth-book/bad-counts-returned` | Returned books count towards the limit |
| `wallet/double-charge/bad-key-shared-by-senders` | Two people cannot use the same key |
| `wallet/long-fee/bad-always-rounds-up` | Some fees are 0.01 too high |
| `events/same-person-twice/bad-forgets-spaces` | An email with a space in front counts as a new person |
| `events/seats-not-freed/bad-counts-bookings` | Counts bookings, not seats |
| `events/seats-not-freed/bad-frees-twice` | Cancelling twice frees the seats twice |

## Limits of this benchmark

- It is small, and the APIs are about 100 lines each. Real ones are messier. The numbers do not predict the results on them.
- The hand-written bad fixes were made to clear the reported bug, so "the bug is gone" cannot catch them. That
  comparison is unfair to it by design. Only the AI-written fixes were not planned that way.
- Of the 18 AI fixes, 15 were good, 2 did not fix the bug at all, and 1 broke something else. For those 2, the bug
  report did not say clearly where the key is sent.
- One of the two AI prompts asked to "clean up anything nearby", which invites extra changes. The one harmful AI
  fix came from that prompt.
- The full bug files were made with the correct version of each API. In real life a person must write them, and may
  forget an answer.
- The same author made the tool, the APIs, the traffic and the hand-written fixes, with help from Claude Code. The
  order of the commits ("Benchmark step 1" to "step 7") shows that the traffic and hidden checks came before the
  bugs and fixes.
- "Good" means that all hidden checks pass. The checks cover the description, but cannot prove that a fix is perfect.

## How it works

| File | Job |
|---|---|
| `<api>/SPEC.md` | What the API should do |
| `<api>/app.py` | The correct API |
| `<api>/traffic.json` | The requests that are recorded |
| `<api>/tests.py` | The small test suite that comes with the API |
| `<api>/checks.py` | Hidden checks that decide whether a fix is good |
| `<api>/bugs/<bug>/` | The bug report, the bug, the two bug files, and the fixes |

Run it again (about a minute each):

```powershell
python benchmark/run.py
python benchmark/run.py --held-out
```
