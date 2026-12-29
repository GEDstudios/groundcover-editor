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

**Product Page version** (the clip alone, no intro, music or outro): `python3 pp.py` after step 10. It uses the
template's cleaned voice without music (`template.py cleanvoice`, run automatically when `build/clean_voice.wav` is
missing or older than `voice.wav`), so voice cuts reach it too.

**Copied a project?** Delete its `build/tpl_map.json` or rerun step 6, which now removes it: a stale map wins over the
new bounds and misplaces the outro tail.

## Screen-only recordings with a voiceover (ElevenLabs)

When the Cap project has no camera or mic and the voice comes from an ElevenLabs file:

1. `python3 cap_timeline.py /path/to/Recording.cap [voice.mp3] [--drop MS,MS]` applies Cap's own timeline (segments with
   their speed, e.g. 0.25x slow motion, and the voice placed with its `trimStart`) and writes `src/display.mp4`,
   `src/cursor.json` and `src/mic.wav` on that clock. It drops the click that stopped the recording (and any clicks
   listed with `--drop`, in recording milliseconds) and holds the last frame for 1.8 s.
2. In `project.json`: `"camera": null`, `"display_offset": 0`, `"skip_clock_estimate": true` (the clock estimate
   decodes every frame and runs out of memory on a 120 fps source), and `segments` within the new length.
3. Optional: `"edit"` plus `python3 edit.py --video` holds still frames, freezes the screen while the mouse moves, cuts
   stretches of screen and adds pauses to the voice, so each line lands on what it describes (see the script's header).
   `edit.in` names the step-1 files; `sources` names the files it writes (e.g. `src/display_e.mp4`). Then rerun
   `analyze.py` and every step after it.
4. Check the first seconds and every slow-motion stretch for whole-frame shifts (the recording sliding a few pixels).
   Slow motion turns them into visible steps: replace them with a held frame in `edit`.

Then the usual steps from step 1 (transcribe the voice from `src/mic.wav`).

## Re-recorded videos (no Cap project)

An old video whose screen is re-recorded in the groundcover app (see `recorder/README.md`) replaces steps 1–2 and 5:

| # | Command | What it does |
|---|---|---|
| a | `recorder/` on the user's Mac | Probes the pages, records one take per page sequence from `paths.py` beat lists, 4K60 frame-stepped |
| b | `src/mic.wav` | The old voice on the clip clock, with any cut lines removed (cut in pauses, 10 ms fades) |
| c | `project.json` `takes` | Which stretch of the clip each take covers (`project.recorded.example.json`) |
| d | `python3 assemble_takes.py && node rig_sample.js` | `src/display.mp4`, `src/cursor.json`, cursor steps with the entrance; fails if presses drift |
| e | `python3 check_motion.py` | The cursor stays in frame and no zoom moves against it |

Then steps 4 and 6–11 as usual, with `"camera": {"none": true}` and `"display_fps": 60`. A line cut from the voice
moves every later beat: rebuild the affected takes' paths on the new clock rather than cutting the picture.

Look at the frames on both sides of every take join in `src/display.mp4` (and later in the compositor stills): a blank
page, a skeleton or a spinner in the last frames of a take flashes at the cut. Move that take's `to` (and the next take's
`from`) earlier until the cut lands on the last fully drawn frame; 1–3 frames is usual.

## Title card

`title-card/` replaces a badly designed title card with the landscape title card (the recipe and the rules for when to use
it are in the groundcover-motion skill, under Landscape title card and Replacing a bad title card).

| File | What it is |
|---|---|
| `title-card-art.svg` | The designer's card with its title removed, its parts grouped, and hidden hill extensions for the rise |
| `title-card-reference.svg` | The designer's original, with an example title: the card must match it on frame 253 (4.22 s) |
| `title-card.js` | The timeline, as a pure function of time (`TitleCard.seek(t)`): the landscape outro's own keyframes, and the title by velocity pop |
| `render_title_card.py` | Renders 300 opaque PNG frames plus `card.json`, using the Degular font from `../../index.html` |
| `build_timeline.py` | Builds `timeline.html` from `timeline-template.html`: the card playing live over a timeline of every move, with a value and speed graph |

```
python3 title-card/render_title_card.py --title "Cursor Cloud Agents\nconnector with groundcover" --out build/title_card
    --scale 2 (4K, default) or 1; --still T for one frame; --font FILE for a full Degular Display Medium
    (the editor's copy has only A-Z a-z 0-9 space . ,; the script refuses other characters)
python3 title-card/build_timeline.py          # writes title-card/timeline.html; open it in a browser
```

The card is 5.00 s (300 frames at 60 fps), opaque and silent, with a hard cut on both sides: put the frames in place of
the old card's span and join with a plain concat, no overlay. About 0.4 s a frame at 1080p, more at 4K: render once, then
check stills.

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
- **Moving files to the Mac**: transfers by path are capped at 25 MB per file, and a piece that starts with a
  recognised media header (an MP4's `ftyp`) is altered in transit. Either split media into keyframe-aligned,
  stream-copied pieces (`ffmpeg -c copy -f segment -segment_time N`), each a complete MP4, and rejoin with the concat
  demuxer; or prefix one byte so no piece starts with a header, split into 15 MB pieces and strip the byte when
  rejoining:
  `(printf X; cat out.mp4) | split -b 15m -d - part_` here, `cat part_* | tail -c +2 > out.mp4` on the Mac.
  Either way, compare `md5sum` on both sides before calling the file delivered.

## Output

H.264 High, 4K60, x264 `slow` CRF 17, bt709 tagged, 2 s closed GOPs, AAC 256k: about 50 MB for 71 s, visually lossless
against the template's own 171 MB export (56–57 dB PSNR on template frames).

Colour: every chunk carries BT.709 primaries, transfer and matrix, limited range, and `build` re-stamps all three on
the joined stream. The template chunks pass the editor's YUV through untouched: their raw input is tagged BT.709,
because ffmpeg 8 reads untagged YUV as BT.601 and would convert it to the BT.709 asked for (a 3–6 level shift that made
the intro's yellows duller and greener). Check the finished file: `ffprobe` shows `bt709` for all three, and an intro
frame matches `build/tpl.mp4` in YUV to within a level.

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
- Cursor colour (`"cursor": {"colour": "yellow"}`): always yellow, whatever the intro's colour; `"black"` is the only
  other choice. Older projects with `fill`/`stroke` keep black if they had it, and any other fill is drawn yellow.
- Zooms: only where the narration points at one region and the cursor works inside it; full screen otherwise. Each
  move starts 0.5 to 0.9 s before the words. Frame the whole section being talked about (the chart with its title and
  legend, the card, the table, the dialog), never cut through it: most zooms are gentle, 1.15 to 1.2 (they drop the
  sidebar and header), 1.4 to 1.6 only when the whole section still fits, 1.8 only for a small subject such as a dialog.
  Check every zoom on a crop sheet (the crop drawn on the source frames with the words) before rendering.
- Zooms only show where the compositor owns the frame: after the template's head (`tpl_a`, the first clip seconds the
  intro still covers) and before its tail (`tpl_b`, where the outro starts). Start the opening zoom after `tpl_a`; skip a
  zoom whose hold would end within ~1.5 s of the outro (it would only have to come out again).
- Drift (`"drift": {"rate": 0.006, "max": 0.02}`, the default when absent (4% let the crop's edges creep into the
  framed section on long holds); `"drift": null` turns it off): while zoomed in
  the view pushes in slowly and linearly, slowed on long holds so it never stops, and anchored to any edge of the zoom
  bounds the view rests against. At full screen it holds still (set `"when_full": true` to drift there too).
  `"drift_max_at": {"1.25": 0.007}` gives the zooms of that size a smaller cap, for a view whose edges sit in narrow gaps
  between lines of text: check the crop at the start and at the end of the hold.
- Zoom bounds (`"zoom_bounds": [x0, y0, x1, y1]`, native px): zoomed-in views may use the whole recorded screen, not only
  the 16:9 crop. A Mac screen is taller than 16:9, so the rows below the crop hold real UI.
- No speaker: `"camera": null` (Cap screen-only) or `"camera": {"none": true}` (re-recorded); the screen is always shown.
- Feature intro look (`template.intro.look`): `"flat"` (the default when absent), `"gradient"` or `"neutral"`, in the
  intro's colour (`template.intro.scheme`). Gradient and Neutral are the designer's Dec 2026 looks; the thumbnail takes the
  same look. The board is a Display P3 Figma file, so `LG` and `LN` keep its P3 hex codes and the editor converts them as
  Figma's own sRGB export does (`p3`, `p3stops`): a gradient is blended in P3, then each colour is clipped to sRGB. Converting
  only the stops and blending in sRGB is visibly wrong where the blend runs outside sRGB (a grey cast at green's light end and
  yellow's lower edge). Checked against the board's sRGB export: within 1 to 2 levels. Flat schemes and showcase colours are
  sRGB already and are used as they are. The chosen item's
  tile stays in the list colour until the selector highlights it, then switches on that frame.
- Template audio: its defaults (full clean-up). To change them, set `template.audio` to the template's own options,
  e.g. `{"clean": false, "comp": false, "quiet": false, "even": false, "limit": true}`. With `limit` off, `template.py`
  turns the whole mix down until its true peak is under -1 dBTP.
- Render every compositor chunk on the same machine as `match` and the template chunks. The Mac shell's ffmpeg (4.4)
  converts colour about one level differently from the cloud's, which shows as a flicker at every join.
- Transfers to the Mac: split with `-reset_timestamps 1` (with 0 the concat demuxer doubles the offsets), add
  `-nostdin` to ffmpeg inside shell `while read` loops, and commit a few files per call when the link is slow.
