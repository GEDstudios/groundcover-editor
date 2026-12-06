# groundcover video pipeline

Turns a Cap screen recording into a finished groundcover video: the edit, zooms, the groundcover cursor, the camera
bubble, the voice, and the editor template's intro, name tags, music and outro. It renders 4K60 in 2-second chunks, so a
correction re-renders only the seconds it touches. The motion rules live in the groundcover-motion skill; these scripts
implement them.

Everything for one video lives in a **project folder**:

```
project/
  project.json          every decision for this video (copy project.example.json)
  src/                  display.mp4, camera.mp4, mic.ogg, cursor.json from the Cap project
  build/                everything generated (analysis, voice, cursor, template, chunks)
  <output_name>.mp4     the finished video
```

Set `GC_PROJECT=/path/to/project` (or run from inside it). The scripts sit next to the editor (`../index.html`).

## Steps for a new video

| # | Command | What it does | Time (71 s piece) |
|---|---|---|---|
| 1 | `python3 transcribe.py` | Word timestamps + real silences (Parakeet via sherpa-onnx) | ~1 min, + model download once |
| 2 | `python3 analyze.py` | Screen events, clicks, speaker position (`camera.subject_x`), contact sheets in `build/qa/` | ~1 min |
| 3 | edit `project.json` | Cuts, zooms, camera moves, dropped clicks, intro/tag/music/outro | Claude's decisions |
| 4 | `python3 voice.py` | Voice: cuts, 12 ms fades, plain gain only. The template cleans it (once) | seconds |
| 5 | `python3 cursor_path.py && node rig_sample.js` | Hybrid cursor: the real mouse, exact and in lockstep with the screen, wherever anything is interactive; designed hops only through idle travel. Fails if presses miss the recorded clicks | seconds |
| 6 | `python3 template.py mix` | Template layout + full audio mix (from a tiny proxy) | ~10 s |
| 7 | `python3 render_seg.py frame 20 31 45` | Check stills straight from the compositor **before** rendering | seconds |
| 8 | `python3 render_seg.py headtail` | Clip head + tail for the template | ~45 s |
| 9 | `python3 template.py export` | Template renders **only** its intro and outro (short clip); refuses to run if the outro would misalign | ~13 min in the cloud (full export: 29 min) |
| 10 | `python3 render_seg.py all` | All 2 s chunks (template chunks + compositor chunks) | ~4.5 min on a 4-core Mac |
| 11 | `python3 render_seg.py build` | Joins chunks + mix without re-encoding | seconds |

Steps 9 and 10 can run at the same time on different machines: the compositor chunks don't depend on the template.

## Screen-only recordings with a voiceover (ElevenLabs)

When the Cap project has no camera or mic and the voice comes from an ElevenLabs file:

1. `python3 cap_timeline.py /path/to/Recording.cap [voice.mp3]` applies Cap's own timeline (segments with their speed,
   e.g. 0.25x slow motion, and the voice placed with its `trimStart`) and writes `src/display.mp4`, `src/cursor.json` and
   `src/mic.wav` on that clock. It drops the click that stopped the recording and holds the last frame for 1.8 s.
2. In `project.json`: `"camera": null`, `"display_offset": 0`, `"skip_clock_estimate": true` (the clock estimate
   decodes every frame and runs out of memory on a 120 fps source), and `segments` within the new length.
3. Optional: `"edit"` plus `python3 edit_retime.py` holds still frames, cuts stretches of screen and adds pauses to the
   voice, so each line lands on what it describes (see the script's header). Point `sources` at the `_e` files it
   writes, then rerun `analyze.py` and every step after it.
4. Check the first seconds and every slow-motion stretch for whole-frame shifts (the recording sliding a few pixels).
   Slow motion turns them into visible steps: replace them with a held frame in `edit`.

Then the usual steps from step 1 (transcribe the voice from `src/mic.wav`).

## Corrections

Edit `project.json` (and rerun step 5 if cuts or clicks changed), then `render_seg.py changed T0 T1` with the timeline
seconds the change touches, then `build`. A zoom tweak is a few chunks: under a minute. Changes to the intro, title, name
tags, music or outro rerun steps 6, 8 and 9 and then rerender the template chunks only.
If cuts change, rerun steps 4–6 and everything after, because the timeline moves.

## Where it runs

- **Template steps (6, 9)** need Chrome + Playwright: the cloud workspace has both.
- **Render steps (8, 10, 11)** run anywhere with Python 3, numpy, OpenCV and ffmpeg. On the user's Mac they run in the
  Claude desktop app's Linux shell (4 cores, ~8 s per chunk at x264 `slow` CRF 17). That shell stops background jobs
  when a call ends, so render in batches that finish within one call (~18 chunks).
- **Moving files to the Mac**: transfers by path are capped at 25 MB per file. Split media into keyframe-aligned,
  stream-copied pieces (`ffmpeg -c copy -f segment -segment_time N`), each a complete MP4, and rejoin with the concat
  demuxer; check the rejoin with `ffmpeg -f md5`. Never split an MP4 with `split`: the transfer stamps recognised media
  headers and a raw fragment breaks.

## Output

H.264 High, 4K60, x264 `slow` CRF 17, bt709 tagged, 2 s closed GOPs, AAC 256k: about 50 MB for 71 s, visually lossless
against the template's own 171 MB export (56–57 dB PSNR on template frames).

## Settings that came from review

- Cursor precision: on the real path the cursor follows the log exactly (interpolated, 10 ms zero-lag smoothing, no
  spring), shifted by `cursor_clock_offset` (+0.022 s on Cap, measured against a chart crosshair; analyze.py estimates it),
  and drawn at the moment of the screen frame on screen. Measured against a chart crosshair: 4.6 px mean in the 4K
  output at 2x zoom, against 45 px before. Real path = screen reacts near the mouse, any system cursor but the arrow,
  or within 0.4 s of a press.

- The voice is not processed here beyond cuts, fades and gain: the template already cleans every clip, and doing it
  twice (denoise, gate, compressor) made the voice sound much worse.

- Bubble framing = full-screen framing: a square of the full camera height, centred on the measured speaker; the shrink
  only narrows the crop, never zooms it.
- Even crop offsets and sizes only (`screen_crop`).
- The template's bitrate is left alone; the final encode here sets the size.

- Cursor smoothness (`"cursor": {"mode": "smooth", "sigma": 0.12, "sigma_react": 0.04, "ramp": 0.3}`): the real path
  everywhere, heavily smoothed (zero-lag Gaussian, `sigma` s) while it travels and lightly (`sigma_react` s) wherever the
  real-path rules above apply, blended over `ramp` s. Clicks land on the recorded spot; during hovers the tip stays
  within ~5 stage units of the mouse 99% of the time. Without `mode`, the hybrid (designed hops) is used.
- Zooms: wide (1.3 to 1.8), only where the narration points at one region and the cursor works inside it; full screen
  otherwise. Each move starts 0.5 to 0.9 s before the words.
- Drift (`"drift": {"rate": 0.006, "max": 0.04}`): while zoomed in the view pushes in slowly, slowed on long holds so it
  never stops, and anchored to any frame edge the view rests against. At full screen it holds still (set
  `"when_full": true` to drift there too).
- Template audio: its defaults (full clean-up). To change them, set `template.audio` to the template's own options,
  e.g. `{"clean": false, "comp": false, "quiet": false, "even": false, "limit": true}`. With `limit` off, `template.py`
  turns the whole mix down until its true peak is under -1 dBTP.
- Render every compositor chunk on the same machine as `match` and the template chunks. The Mac shell's ffmpeg (4.4)
  converts colour about one level differently from the cloud's, which shows as a flicker at every join.
- Transfers to the Mac: split with `-reset_timestamps 1` (with 0 the concat demuxer doubles the offsets), add
  `-nostdin` to ffmpeg inside shell `while read` loops, and commit a few files per call when the link is slow.
