"""Retime the screen and the voice independently, before the normal pipeline runs: hold still frames, cut stretches of
screen (a loading state, a stutter), and add pauses to the voice, so lines land on what they describe. The voice audio
itself is never changed, only placed.

project.json:
  "edit": {
    "screen": [["hold", 0.56, 1.06], ["seg", 0.56, 28.05], ["seg", 29.55, 37.05], ["hold", 37.05, 5.13], ["seg", 37.05, 48.367]],
    "voice":  [["sil", 0.5], ["vo", 0.0, 22.29], ["sil", 1.9], ["vo", 22.29, null]]
  }
Times are on the clock of the current sources. "seg" plays a..b; "hold" freezes the frame (and the cursor) at t for d
seconds; "sil" is d seconds of silence; "vo" is the voice from a to b (null = to the end).
Reads src/display.mp4, src/cursor.json, src/mic.wav; writes src/display_e.mp4, src/cursor_e.json, src/mic_e.wav.
Point project.json "sources" at the _e files, then rerun analyze.py and everything after it.

    python3 edit_retime.py [--no-video]"""
import json, os, subprocess, sys
import numpy as np, soundfile as sf
from plan import PJ, PROJECT_DIR

P = lambda *a: os.path.join(PROJECT_DIR, *a)
EDL = [tuple(x) for x in PJ['edit']['screen']]
VO = [tuple(x) for x in PJ['edit'].get('voice', [['vo', 0.0, None]])]

def t2e(t):
    e = 0.0
    for k, a, b in EDL:
        if k == 'seg':
            if a <= t <= b: return e + t - a
            e += b - a
        else: e += b
    return None

c = json.load(open(P('src', 'cursor.json')))
mv = sorted(c['moves'], key=lambda m: m['time_ms'])
def pos_at(t):
    p = None
    for m in mv:
        if m['time_ms'] / 1000 <= t: p = m
        else: break
    return p or mv[0]
out, e = [], 0.0
for k, a, b in EDL:
    if k == 'seg':
        for m in mv:
            t = m['time_ms'] / 1000
            if a <= t < b: out.append({**m, 'time_ms': (e + t - a) * 1000})
        e += b - a
    else:   # the cursor rests where it was, for the whole hold
        p = pos_at(a); out.append({**p, 'time_ms': e * 1000}); out.append({**p, 'time_ms': (e + b) * 1000 - 0.5}); e += b
cl = [{**k, 'time_ms': t2e(k['time_ms'] / 1000) * 1000} for k in c['clicks'] if t2e(k['time_ms'] / 1000) is not None]
json.dump({'moves': out, 'clicks': cl}, open(P('src', 'cursor_e.json'), 'w'))
print(f'edited screen {e:.3f} s; clicks at', [round(k['time_ms'] / 1000, 3) for k in cl if k['down']])

a, sr = sf.read(P('src', 'mic.wav')); parts = []
for it in VO:
    if it[0] == 'sil': parts.append(np.zeros((int(round(it[1] * sr)),) + a.shape[1:]))
    else: parts.append(a[int(round(it[1] * sr)): None if it[2] is None else int(round(it[2] * sr))])
v = np.concatenate(parts); sf.write(P('src', 'mic_e.wav'), v, sr, subtype='PCM_24')
print(f'edited voice {len(v) / sr:.3f} s')

if '--no-video' not in sys.argv:
    fg, lab = [], ''
    for i, (k, a, b) in enumerate(EDL):
        if k == 'seg': fg.append(f'[s{i}]trim=start={a:.6f}:end={b:.6f},setpts=PTS-STARTPTS[p{i}]')
        else: fg.append(f'[s{i}]trim=start={a:.6f}:end={a + 1/120:.6f},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={b - 1/120:.6f}[p{i}]')
        lab += f'[p{i}]'
    g = f'[0:v]split={len(EDL)}' + ''.join(f'[s{i}]' for i in range(len(EDL))) + ';' + ';'.join(fg) + f';{lab}concat=n={len(EDL)}:v=1:a=0,fps=120[v]'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', P('src', 'display.mp4'), '-filter_complex', g, '-map', '[v]', '-c:v', 'libx264',
                    '-preset', 'veryfast', '-crf', '8', '-pix_fmt', 'yuv420p', '-g', '120', P('src', 'display_e.mp4')], check=True)
    print('src/display_e.mp4 written')
