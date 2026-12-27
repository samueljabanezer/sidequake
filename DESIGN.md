# Sidequake: design

Status: agreed on 27 December 2026. It will be updated when a decision changes.

## The problem

Someone reports a bug in a web API. A developer, or an AI, writes a fix. The bug goes away, so the
fix gets merged. But the fix also changed something nobody looked at, and that is now broken.

Example from the sample API in this repo: searching the menu for `Dosa` finds nothing, because the
names are stored in small letters. The quick fix is to make the shared text-cleaning function turn
everything into small letters. Search now works. But coupon codes go through the same function, so
`SAVE10` stops matching and customers silently pay full price. The status code is still a success,
so nothing looks wrong.

## The idea

Record what the API answers before the change. Send the same requests to the changed version.
Any answer that changed, and was not supposed to, is a warning.

This came from "AI War Room", a project I built alone in a 24-hour hackathon at VIT Chennai on
4-5 December 2026. There, simpler checks approved harmful fixes for 2 of 3 bugs, and replaying
traffic led to a safe fix for all 3. Three cases prove very little, so this project includes a
bigger and fairer benchmark. The code here is written fresh.

## The parts

| Part | Job | File |
|---|---|---|
| App runner | Starts an API on a free port, waits until it is ready, stops it afterwards | `app_runner.py` |
| Recorder | Sits between the client and the API, passes requests through and writes each one to a file with its answer | `recorder.py` |
| Replayer | Sends the recorded requests, in the same order, to the changed version | `replayer.py` |
| Comparer | Finds what differs in status, content type, body and time | `compare.py` |
| Noise filter | Learns which fields change by themselves, such as timestamps | `noise.py` |
| ID map | Uses the new random IDs in later requests | `ids.py` |
| Bug file | Says which answers the fix is supposed to change | `bug.py` |
| Report | Gives each request a label and the run a verdict | `report.py` |
| Dashboard | Shows saved reports in a browser | `dashboard.py` |
| GitHub check | Runs on a pull request and fails if the change is unsafe | `action.yml` |
| Benchmark | Measures how often the tool is right | `benchmark/` |

## The data flow

```
RECORD    client --> recorder --> old version of the API
                        |
                        v
                 recording.jsonl      (one request and its answer per line)
                        |
REPLAY                  +--> replayer --> new version of the API
                        |                        |
                        v                        v
                   old answers ----> comparer <---- new answers
                                        |
                                        v
                     differences --> terminal, dashboard, GitHub check
```

## Three hard parts, and the plan for each

**1. A fix is supposed to change something.** The old version has the bug, so the recording contains
the wrong answer. If every difference failed the check, every real fix would fail. So each fix comes
with a small bug file: which requests were wrong, and what the right answer looks like. Those
requests must now be right. All other requests must stay the same.

**2. Some fields change every time.** Timestamps and random IDs differ even if the code did not
change. So the *old* version is replayed twice as well, to see which fields differ from the
recording. Those fields are noise. Diffy, Keploy and echoproof use the same basic idea. The risk is
hiding a real break inside a noisy field, so the kind of value (date, number, text and so on) is still
checked.

**3. Later requests can depend on earlier answers.** If creating an order returns a random ID, the
next request uses that ID, and it will not exist on replay. So the replayer remembers "old ID became
new ID" and swaps it in later requests. It learns this only from noisy fields, so that an ID changed
by a bad fix is still reported. Replay is done in order, one request at a time,
for the same reason.

## What is out of scope

- Recording real users. Recordings contain passwords and tokens exactly as sent, so use test data only.
- Faking databases or other services. The API must start from the same data every time.
- Anything other than HTTP, such as gRPC, WebSockets or message queues.
- Finding breaks in requests that were never recorded. The tool only knows the traffic it has seen.
- Load testing.

## Similar tools, checked on 27 December 2026

| Tool | What it does | Compared with this project |
|---|---|---|
| [Diffy](https://github.com/opendiffy/diffy) | Sends each request to the new version and two copies of the old one, and uses the two old copies to measure noise. Latest GitHub release is from 2023, but the code was updated in November 2026. | Mature, used by large companies. Needs three running copies. |
| [Keploy](https://github.com/keploy/keploy) | Records API calls and database calls, and replays them as tests with the database faked. Release v3.8.9 came out on 23 December 2026. | Far larger, and handles databases, which this does not. |
| [echoproof](https://docs.rs/echoproof) | Records traffic, replays it on a pull request, learns noise, carries IDs forward, and can accept expected changes by endpoint or by asking Claude. | The closest one. It already does most of what is planned here. |
| [ReGrade](https://curtail.com/blog/catch-ai-generated-code-regressions-before-ship) | A company product that replays traffic on each merge request. | Same aim, aimed at AI-written code too. |
| [ReplayGuard](https://github.com/AkshayRaoA/ReplayGuard) | A personal project in Java with a very similar aim. | It reports 23 of 23 planted breaks caught, on its own test set. |

**Honest summary: record and replay is not a new idea, and this tool does not claim to be better than
these.** Two things get more attention here:

1. **The bug file works on single requests, not whole endpoints.** echoproof can allow all changes on
   an endpoint. But a bad fix often breaks another request on the *same* endpoint, and that would be
   let through.
2. **The benchmark is about fixes.** Each case starts with a real reported bug and has good and bad
   fixes for it. It measures wrong blocks as well as catches, against simpler checks. In the pages I
   read for these tools, I did not find a benchmark like that. That does not prove none exists.

## How the benchmark was made fair

46 fixes, some good and some bad, for 9 planted bugs. It would be easy to cheat by
accident here, because the same person makes the tool and the test. These are the rules:

1. **Something else decides what is good or bad.** Each API gets a set of checks written from its
   description of correct behaviour. Those checks label each fix. The tool never sees them.
2. **Traffic is written before the fixes**, from the API description, so it cannot be shaped to catch
   them.
3. **Cases are committed before the tool is tuned.** About a third are kept aside and not run
   until the tool is final. They are reported separately.
4. **Not all fixes are written by hand.** 18 come from Claude Haiku, which saw only the code and the bug
   report. Whatever it wrote is kept, good or bad. The first plan was a free model on the laptop, but it
   was no longer installed.
5. **Good fixes must be hard to pass too.** Some change timestamps, IDs, field order or speed in
   harmless ways. A tool that blocks everything must score badly.
6. **Some bad fixes should be missed.** Some break things the traffic does not touch. Every miss is
   listed with its reason.
7. **It is compared with two simpler checks:** "the reported bug is gone", and "the bug is gone and
   the API's own small test suite passes". The second is closer to what teams really do.

Results are given as counts, because percentages on 46 cases look more exact than they are. The results
and their limits are in [benchmark/README.md](benchmark/README.md).

## Tech choices

| Choice | Reason |
|---|---|
| Python 3.12 or newer | The language I know best. |
| `requests` for sending HTTP | Simple and well known. Replay is one request at a time, so async would add difficulty and no benefit. |
| Python's built-in HTTP server for the recorder | It works with an API in any language, because it only sees HTTP. No extra package. |
| JSONL files for recordings, one JSON object per line | Can be opened and read, compared in Git, and written one line at a time. A database is not needed for this size. |
| Flask for the sample API and dashboard | Small enough to explain fully. |
| `pytest` for tests | The usual choice in Python. |
| GitHub Actions for the pull request check | Free for this size, and needs no server. |
| A command to start each version of the API | No Docker needed, and it works on Windows. The tool picks a free port. |
