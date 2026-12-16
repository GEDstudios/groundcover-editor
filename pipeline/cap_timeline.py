"""Apply a Cap project's own timeline to its screen and cursor, for screen-only recordings (often with an ElevenLabs voice).

Cap stores the user's edit in project-config.json: timeline segments with a speed (`timescale`, e.g. 0.25 for slow
motion) and the audio placed on that timeline (`audioSegments`, with `trimStart`). This writes, on that timeline's clock:
  src/display.mp4   the screen, 120 fps CFR, native size (the grid render_seg.py reads)
  src/cursor.json   moves and clicks retimed; the stop click at the very end is dropped
  src/mic.wav       the voice placed as on Cap's timeline: the ElevenLabs file given, else Cap's own audio segment
Then set project.json: display_offset 0, sources to these files, camera null, segments within the new length.

    python3 cap_timeline.py /path/to/Recording.cap [voice.mp3] [--tail 1.8] [--drop MS,MS]
--tail holds the last frame for that many seconds, so the outro can reveal over a still screen after the last word.
--drop removes clicks the page ignored (their down time in recording milliseconds, as in the Cap cursor log)."""
import json, os, subprocess, sys
import numpy as np
from plan import PROJECT_DIR

def _opt(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default
args = [a for i, a in enumerate(sys.argv[1:], 1) if not a.startswith('--') and sys.argv[i - 1] not in ('--tail', '--drop')]
CAP = args[0]; VOICE = args[1] if len(args) > 1 else None
TAIL = float(_opt('--tail', 1.8))
DROP_MS = [float(x) for x in _opt('--drop', '').split(',') if x.strip()]
P = lambda *a: os.path.join(PROJECT_DIR, *a)
cfg = json.load(open(os.path.join(CAP, 'project-config.json')))
meta = json.load(open(os.path.join(CAP, 'recording-meta.json')))
seg0 = meta['segments'][0]
if len(meta['segments']) > 1: sys.exit('cap_timeline.py handles single-segment recordings only')
SEGS = [(s['start'], s['end'], s['timescale']) for s in cfg['timeline']['segments'] if s.get('recordingSegment', 0) == 0]
LEN = sum((b - a) / k for a, b, k in SEGS)

def r2t(r):
    """recording time -> Cap timeline time (None if cut)"""
    t = 0.0
    for a, b, k in SEGS:
        if a <= r <= b: return t + (r - a) / k
        t += (b - a) / k
    return None

os.makedirs(P('src'), exist_ok=True)
# ---- cursor ----
c = json.load(open(os.path.join(CAP, seg0['cursor'])))
mv = [{**m, 'time_ms': r2t(m['time_ms'] / 1000) * 1000} for m in c['moves'] if r2t(m['time_ms'] / 1000) is not None]
before = [m for m in c['moves'] if m['time_ms'] / 1000 < SEGS[0][0]]
if before: mv.insert(0, {**before[-1], 'time_ms': 0.0})
cl = []
for k in c['clicks']:
    if any(abs(k['time_ms'] - d) < 50 for d in DROP_MS): continue
    t = r2t(k['time_ms'] / 1000)
    if t is not None: cl.append({**k, 'time_ms': t * 1000})
out = []
for k in cl:                                     # pair downs and ups, drop orphans
    if not k['down'] and (not out or not out[-1]['down']): continue
    out.append(k)
if out and out[-1]['down']: out.pop()
if len(out) >= 2 and out[-2]['time_ms'] / 1000 > LEN - 1.0:      # the click that stopped the recording
    print(f"dropped the stop click at {out[-2]['time_ms'] / 1000:.2f} s"); out = out[:-2]
json.dump({'moves': mv, 'clicks': out}, open(P('src', 'cursor.json'), 'w'))
print('clicks on the Cap timeline (s):', [round(k['time_ms'] / 1000, 3) for k in out if k['down']])

# ---- voice ----
aseg = [a for a in cfg['timeline'].get('audioSegments', []) if a.get('enabled', True)]
if VOICE or aseg:
    a = aseg[0] if aseg else {'start': 0.0, 'trimStart': 0.0}
    vo = VOICE or os.path.join(CAP, a['path'])
    cap_vo = os.path.join(CAP, a['path']) if aseg else None
    if VOICE and cap_vo and os.path.exists(cap_vo) and os.path.getsize(VOICE) != os.path.getsize(cap_vo):
        print('note: the voice given differs from the one on Cap\'s timeline; placing it with Cap\'s start and trim anyway')
    st, trim = max(0.0, a.get('start', 0.0)), a.get('trimStart', 0.0)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{trim:.6f}', '-i', vo, '-af', f'adelay={int(round(st * 1000))}:all=1,apad',
                    '-t', f'{LEN:.6f}', '-ar', '48000', '-ac', '1', '-c:a', 'pcm_s24le', P('src', 'mic.wav')], check=True)
    print('src/mic.wav: voice from', os.path.basename(vo))

# ---- screen ----
# fps=120 first turns Cap's variable-rate capture into a fixed grid, so every trim lands on an exact frame
parts, lab = [], ''
for i, (a, b, k) in enumerate(SEGS):
    parts.append(f'[s{i}]trim=start={a:.6f}:end={b:.6f},setpts=(PTS-STARTPTS)/{k}[p{i}]'); lab += f'[p{i}]'
fg = (f'[0:v]fps=120,split={len(SEGS)}' + ''.join(f'[s{i}]' for i in range(len(SEGS))) + ';' + ';'.join(parts) +
      f';{lab}concat=n={len(SEGS)}:v=1:a=0,fps=120,tpad=stop_mode=clone:stop_duration={TAIL}[v]')
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', os.path.join(CAP, seg0['display']['path']), '-filter_complex', fg, '-map', '[v]',
                '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '8', '-pix_fmt', 'yuv420p', '-g', '120', P('src', 'display.mp4')], check=True)
print(f'src/display.mp4: Cap timeline {LEN:.3f} s + {TAIL} s held at the end')
