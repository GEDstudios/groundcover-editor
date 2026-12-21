# Example: 50 Millicores Away From an SLA Breach (re-recorded Dec 2026)

An old Auto Infra video, recorded Nov 5 2026, re-recorded with its voice kept. The user chose "the old video's data" and
"rewrite to Nov 5": every screen shows Nov 5 dates although the tenant only keeps a few weeks.

- **Another date on live data** (`patches.py`): the page runs on a Nov 5 clock (the job's `fake_time`). `request()`
  shifts every query 45 days forward to the same hours on Dec 20 (the Party Shop demo repeats its incident every 4
  hours, and both dates are UTC+2 in Asia/Jerusalem, so wall-clock hours match). `patch()` shifts every time in the
  answers back. Then `fixes()` writes back what the old video showed and the live data no longer has: the flattened
  06:15 incident, the zoomed spike's values, the first trace rows, the opened span, the Nov 5 rollout events.
- **A view-only account and a dialog**: a display-only permission patch lets the switch open the enable dialog as in
  the old video; the take clicks Cancel only, and `impl.py` refuses every write call anyway.
- **Workspace name**: `post/demo_name.js` (passed with `--init`) shows the workspace as "demo", as in the old video.
- **Paths** (`build_paths.py`, `takes.json`): seven takes A–G, one per page sequence; a time-range picker without the
  needed range is typed (`P.type('12h')`, `P.key(t, 'Enter')`). The `post/*.txt` files are the start URL of each take.
- **Review lessons** (also in the pipeline README): zooms frame whole sections (mostly 1.15–1.2); take joins are cut 1–3
  frames before the next page's blank or spinner frames; no zoom just before the outro.
