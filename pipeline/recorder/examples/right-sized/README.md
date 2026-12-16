# Example: Right-Sized by Default (re-recorded Dec 2026)

The old video's voice was kept and its screen re-recorded on the original's data, because the narration quotes the
original's numbers ($936, 55 workloads, 444 mCPU, $152). After review, one line was cut from the voice
(", and eight of them are under-provisioned": it sold a problem as a benefit).

| File | What it is |
|---|---|
| `patches.py` | Rewrites autoinfra and metrics responses with the original's rows, cards and chart lines |
| `content.js` | Page text the API doesn't carry: two-decimal figures, "Original:" wording, tooltip wording, org name, picker values; hides panels the original didn't have. No styling |
| `data/rows.json` | The 65 workloads with the original's values and order (under-provisioned flags agree with the cards: 8 available, 2 optimized) |
| `data/charts.json`, `data/charts3.json` | Chart series traced from the original's frames; read-out points pinned to the original's tooltips |
| `build_paths.py` | The delivered cursor paths: every beat timed to the narration |
| `node_fix.py` | Rebuilds the party-shop node CPU bands from `tools/trace_bands.py` envelopes |

To reuse: copy `patches.py`, `data/` and `content.js` next to `recorder.py` (replacing the default `patches.py`), then
`python3 build_paths.py ../../paths` and queue the takes with `make_job.py` (viewport 1840 1035, fake time
2026-11-05T17:33:17+02:00 for A, 17:33:46.85 for B, 17:34:08.15 for C).
