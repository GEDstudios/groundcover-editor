"""Second-stage edit for recordings whose screen and voice are separate tracks (an ElevenLabs voice over a screen-only
Cap recording): retime the screen and the voice independently, onto one edited clock E, before the rest of the
pipeline runs on E. Reads project.json 'edit':
  "edit": {"in": {"display": "src/display.mp4", "cursor": "src/cursor.json", "mic": "src/mic.wav"},
           "screen": [["hold", t, d], ["seg", a, b], ["freeze", a, b], ...],
               hold = freeze the frame (and mouse) at T=t for d s; seg = play T a..b;
               freeze = show the frame at T=a for b-a s while the mouse plays a..b (clicks inside are dropped: the screen
               can't react). Cut back to live only where the change is hidden (off-view, or at a zoom's peak speed).
           "cursor_pin": [[e0, e1], ...]   (optional, E clock) the mouse stays where it was at e0 until e1
           "voice":  [["sil", d], ["vo", a, b|null], ...]}       sil = d s of silence; vo = play the voice a..b (null = to the end)
Writes the 'sources' files of project.json (display, cursor, mic). Cuts in the voice get 12 ms fades.
  python3 edit.py [--video]"""
import json, os, subprocess, sys
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan import PJ, PROJECT_DIR
P = lambda p: os.path.join(PROJECT_DIR, p)
ED = PJ['edit']; EDL = [tuple(x) for x in ED['screen']]; VO = [tuple(x) for x in ED.get('voice', [['vo', 0.0, None]])]

def t2e(t):
    e = 0.0
    for k, a, b in EDL:
        if k in ('seg', 'freeze'):
            if a <= t <= b: return (e + t - a) if k == 'seg' else None
            e += b - a
        else: e += b
    return None

c = json.load(open(P(ED['in']['cursor'])))
mv = sorted(c['moves'], key=lambda m: m['time_ms'])
MT = np.array([m['time_ms'] / 1000 for m in mv])
def pos_at(t):
    """the mouse at T=t, interpolated (a hold shows the frame at t, so the cursor must sit where it was at t)"""
    i = int(np.clip(np.searchsorted(MT, t, side='right') - 1, 0, len(mv) - 1)); j = min(i + 1, len(mv) - 1)
    if j == i or MT[j] == MT[i]: return {**mv[i]}
    f = (t - MT[i]) / (MT[j] - MT[i]); return {**mv[i], 'x': mv[i]['x'] + (mv[j]['x'] - mv[i]['x']) * f, 'y': mv[i]['y'] + (mv[j]['y'] - mv[i]['y']) * f}
out, e = [], 0.0
for k, a, b in EDL:
    if k in ('seg', 'freeze'):
        out.append({**pos_at(a), 'time_ms': e * 1000})
        for m in mv:
            t = m['time_ms'] / 1000
            if a < t < b: out.append({**m, 'time_ms': (e + t - a) * 1000})
        e += b - a
        out.append({**pos_at(b), 'time_ms': e * 1000 - 0.5})
    else:
        p = pos_at(a); out.append({**p, 'time_ms': e * 1000}); out.append({**p, 'time_ms': (e + b) * 1000 - 0.5}); e += b
for e0, e1 in ED.get('cursor_pin', []):
    ts = np.array([m['time_ms'] / 1000 for m in out])
    i0 = int(np.searchsorted(ts, e0, side='right') - 1); j1 = int(np.searchsorted(ts, e1))
    p0 = out[max(0, i0)]; p1 = out[min(len(out) - 1, j1)]
    keep = [m for m in out if not (e0 <= m['time_ms'] / 1000 <= e1)]
    keep += [{**p0, 'time_ms': e0 * 1000}, {**p0, 'time_ms': e1 * 1000}]
    out = sorted(keep, key=lambda m: m['time_ms'])
cl = []
for k in c['clicks']:
    te = t2e(k['time_ms'] / 1000)
    if te is not None: cl.append({**k, 'time_ms': te * 1000})
fixed = []
for k in cl:       # keep only complete down/up pairs
    if not k['down'] and (not fixed or not fixed[-1]['down']): continue
    fixed.append(k)
if fixed and fixed[-1]['down']: fixed.pop()
json.dump({'moves': out, 'clicks': fixed}, open(P(PJ['sources']['cursor']), 'w'))
print(f'edited screen length {e:.3f} s; clicks (E):', [round(k['time_ms'] / 1000, 3) for k in fixed if k['down']])

a, sr = sf.read(P(ED['in']['mic'])); parts = []; nf = int(0.012 * sr); ramp = np.linspace(0, 1, nf)
for it in VO:
    if it[0] == 'sil': parts.append(np.zeros(int(round(it[1] * sr))))
    else:
        s = a[int(round(it[1] * sr)): None if it[2] is None else int(round(it[2] * sr))].copy()
        s[:nf] *= ramp; s[-nf:] *= ramp[::-1]; parts.append(s)
v = np.concatenate(parts)
sf.write(P(PJ['sources']['mic']), v, sr, subtype='PCM_24')
print(f'voice length {len(v) / sr:.3f} s')

if '--video' in sys.argv:
    fg, lab = [], ''
    for i, (k, a, b) in enumerate(EDL):
        if k == 'freeze': k, b = 'hold', b - a
        if k == 'seg': fg.append(f'[s{i}]trim=start={a:.6f}:end={b:.6f},setpts=PTS-STARTPTS[p{i}]')
        else: fg.append(f'[s{i}]trim=start={a:.6f}:end={a + 1/120:.6f},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={b - 1/120:.6f}[p{i}]')
        lab += f'[p{i}]'
    g = f'[0:v]split={len(EDL)}' + ''.join(f'[s{i}]' for i in range(len(EDL))) + ';' + ';'.join(fg) + f';{lab}concat=n={len(EDL)}:v=1:a=0,fps=120[v]'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', P(ED['in']['display']), '-filter_complex', g, '-map', '[v]', '-c:v', 'libx264', '-preset', 'veryfast',
                    '-crf', '8', '-pix_fmt', 'yuv420p', '-g', '120', P(PJ['sources']['display'])], check=True)
    print('wrote', PJ['sources']['display'])
