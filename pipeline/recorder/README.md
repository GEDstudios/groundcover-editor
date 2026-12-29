# groundcover screen recorder

Records new screen footage in the groundcover app for a re-recorded video (the regular-video path of "Fixing an old
video" in the groundcover-motion skill). It runs on the user's Mac, because the cloud workspace cannot reach
app.groundcover.com, and it never sees the user's password: they sign in themselves, once.

Every frame is a true 4K screenshot taken with the page's clock frozen and stepped exactly 1/60 s, and the real mouse
moves along the designed cursor path frame by frame. Hovers, tooltips, read-outs and clicks therefore react exactly
under the cursor the pipeline draws later, at any frame rate the page could manage live.

## Files

| File | What it is |
|---|---|
| `start.sh` | Creates `~/.gc-recorder/venv` (Playwright + Chromium) on first run, then starts `recorder.py` |
| `recorder.py` | Keeps a signed-in Chromium profile in `~/.gc-recorder/profile` (outside Dropbox, never delivered) and runs jobs from `./jobs`. Ctrl+C stops it |
| `impl.py` | Job logic (probe, take), reloaded for every job so fixes need no restart |
| `patches.py` | Response rewriting. The default changes nothing: the recording shows the tenant's live data |
| `canvasfix.js`, `measure.js` | Page helpers: stable canvas reads; rects of tabs, cards, cells, plots, legends, pickers |
| `make_job.py` | Writes probe and take jobs (`--calls` keeps the API calls in a probe; `--no-canvasfix` skips the canvas helper) |
| `probe.sh` | `bash probe.sh NAME URL [make_job args]`: queues a probe, waits, prints OK or the error, writes a 1400 px JPG preview |
| `mkfind.py` | `python3 mkfind.py OUT.js 'text' 'prefix*' ...`: a probe eval returning the rects of the elements showing those texts |
| `paths.py` | The beat list as code: `Path`, `go` (with `shield`), `click`, `key`/`type` (keyboard on exact frames), `scroll` (wheel on the move ease), `Chart`, `trace` |
| `tools/scan_readouts.py` | Every moment a chart read-out shows in a take; fails on any outside the beats |
| `tools/compare_panels.py` | Original above take, panel by panel, for the data check before delivery |
| `tools/trace_bands.py` | Envelopes of a band chart (node CPU) traced from a frame of an old video |
| `examples/right-sized/` | A complete re-record (Right-Sized by Default, Dec 2026): patches, page overrides, data, paths |
| `examples/sla-breach/` | A re-record shown on an old date with live data (50 Millicores Away From an SLA Breach, Dec 2026): time-shift patches, a Cancel-only dialog, typed time range |

## Running it

1. Copy this folder to the video's `_render_work/recorder` in the user's Video Editing folder. Ask the user to run
   `bash start.sh` in Terminal. The first time, a Chromium window opens on the groundcover link: the user signs in there.
   After that it runs headless and prints `READY`.
2. **Probe before writing paths.** `python3 make_job.py probe p01_page --url URL [--post steps.json]` for every page
   and state the video shows (tabs, open pickers, opened dropdowns). Read `out/p01_page.json` for target rects and look
   at `out/p01_page.png`. Measure; never guess coordinates.
3. **Write the paths** with `paths.py` (see `examples/right-sized/build_paths.py`): one take per page sequence, each
   beat landing on its words, chart read-outs on points that show what the words say, `shield=True` on every move that
   crosses a chart or a hover target that isn't the beat.
4. **Record**: `python3 make_job.py take t01_A --url URL --path paths/A.json --fake-time ISO`. About 10 s of real time
   per second of take. Pass `--init content.js` for page overrides and `--live` to skip `patches.py`.
   Add `--dry 30` to rehearse a take first: a small JPG every 30 frames (`out/<name>/d000000.jpg`, ...) and no video,
   several times faster than the take.
5. **Check every take before the next**: stills at each beat, `tools/scan_readouts.py` with the beat windows, and
   for an old video's data, `tools/compare_panels.py` on every panel against the original.
6. Assemble the takes with `../assemble_takes.py` (see the pipeline README) and edit as usual.

## Data

- **Live data (default).** Nothing is rewritten. Pick targets in the tenant that show what the narration says; where
  a line no longer fits, propose a cut or a new line to the user.
- **An old video's data** (only when the user chose it): `patches.py` rewrites the API responses with the old
  video's numbers, rows and chart lines, and a `content.js` passed with `--init` rewrites page text the API doesn't
  carry (wording, rounding). Change data and wording only, never the app's look: fonts, colours, icons, sidebar,
  widths, badges and buttons stay exactly as today's app draws them. Trace every panel that carries data, including
  the ones the narration never mentions, and compare them all with the original before recording.
- **Another date.** `patches.py` may define `request(url, post_data, job)` returning `(url, post_data)` (either may be
  `None` to keep it): the recorder then fetches that instead. Shift the query window forward to live data and shift the
  responses back, so the page shows the old video's dates with today's data. `patch_text(url, post_data, body, job)`
  rewrites a response that isn't JSON (an event stream). `out[...]['calls']` (probe `--calls`) records each call's
  `status` and what was `sent`.
- Never create, edit or delete anything in the tenant. `impl.py` refuses PUT, PATCH, DELETE and any POST whose path looks
  like a write (enable, disable, toggle, create, update, delete, apply, save, upsert, mutation) with a 403, and logs it as
  `blocked-write` in the probe's `route_log`. It also refuses every POST under `/api/agent/` (`blocked-agent`), so Agent Mode
  can't send a message or start a run: show a conversation with page overrides (`--init content.js`). A dialog that would
  make a change is shown and closed with Cancel, never confirmed. A display-only permission patch (for example
  `/api/rbac/member`) may open such a dialog for a view-only account.
- The app's stylesheet names locally installed fonts first. `impl.py` drops those entries, so an IBM Plex Mono installed on
  the Mac can't replace the app's own bold weight.

## Notes from the first re-record

- A take must not run past a page change: cut the take 2–3 frames before the next page starts loading.
- Natural hover tooltips can fire on a different frame from the original's. When their timing matters, disable the
  trigger in `content.js` and force them with `P.tip()` at exact frames.
- The page clock at frame 0 runs about 0.5 s ahead of `fake_time` (load and settle). A chart's axis ends at the clock
  when its range was picked: `Chart(..., axis_end_ts=fake_time + 0.5 + click_time - take_start)`.
- A time-range picker without the range the video shows: click it, `P.type()` the range (`12h`) and `P.key(t, 'Enter')`.
- `scroll` needs the cursor resting over the scrolling area; probe the page at each scroll offset first.
- Write every frame into the path (`Path.sample()` does): the recorder interpolates linearly between steps, so sparse
  steps drift across holds.
