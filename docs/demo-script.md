# Demo video script (about 2 minutes)

Before recording: activate the environment, delete the `reports` folder, and make the terminal text large.

1. **The problem (20 s).** "A fix for one bug can quietly break something else. In this canteen API, searching for
   Dosa finds nothing. This fix makes the search work." Show the one changed line:
   `git diff --no-index sample_api/app.py sample_api_bad_fix/app.py`
2. **Record (15 s).** Run the record command from the README. "It saves what the API answers today."
3. **Check the fix (30 s).** Run the replay command with `--report reports/bad-fix.json`. "The bug is fixed, but the
   coupon broke. The bill went from 108 to 120, and the API still says success."
4. **Dashboard (20 s).** Run `sidequake dashboard reports`, open the address and click the run.
5. **GitHub (20 s).** Show the two demo pull requests: the careless fix has a red check, the careful one a green check.
6. **Results (15 s).** "In my benchmark of 46 fixes, it caught 16 of 22 bad ones and blocked none of the 24 good ones.
   All 6 misses were requests nobody had recorded."
