"""Hybrid cursor path (see the skill: 'The cursor over a screen recording: hybrid').
The real mouse, exactly, wherever the screen reacts to it or it is on something interactive: hover states, tooltips and
crosshairs near it, any system cursor other than the plain arrow (hand over links and buttons, I-beam, crosshair), and
0.4 s around every press. Designed straight Move-curve hops between rests only through idle travel. Clicks at the
recorded times. Writes build/cursor_steps.json for rig_sample.js.
Needs build/disp_g.npy from analyze.py.   python3 cursor_path.py

Clock: cursor.json and the screen recording don't share an exact clock. project.json 'cursor_clock_offset' is the time
to add to a display frame's time to get the cursor-log time it shows (+0.022 s measured on Cap: a chart crosshair, drawn
at the real mouse, matched the log to 2 px at that offset and drifted 21 px without it). analyze.py estimates it."""
import json, os, numpy as np
from plan import *
B = lambda *a: os.path.join(PROJECT_DIR, 'build', *a)

C = json.load(open(src('cursor')))
CLK = PJ.get('cursor_clock_offset', 0.022)
SHIFT = DOFF - CLK                       # cursor-log time + SHIFT = abs time of the frame that shows it
MT = np.array([m['time_ms'] / 1000 for m in C['moves']]) + SHIFT
MX = np.array([m['x'] for m in C['moves']]); MY = np.array([m['y'] for m in C['moves']])
MID = [str(m.get('cursor_id', '0')) for m in C['moves']]
def raw_disp(t):
    """the logged mouse, linearly interpolated between samples (not held: holding lags up to a sample)"""
    return float(np.interp(t, MT, MX)), float(np.interp(t, MT, MY))
def raw_stage(t):
    x, y = raw_disp(t); u, v = disp_to_uv(x, y); return u * 1280, v * 720

# ---------- 1. reactive frames from the footage ----------
A = np.load(B('disp_g.npy')).astype(np.int16); GH, GW = A.shape[1:]
react = []
for i in range(len(A) - 1):
    d = np.abs(A[i + 1] - A[i])
    coarse = d > 14
    if coarse.mean() >= 0.04: continue
    ta = (i + 1) / 30 + DOFF
    x, y = raw_disp(ta); px, py = x * GW, y * GH
    x0, x1 = int(max(0, px - 70)), int(min(GW, px + 70)); y0, y1 = int(max(0, py - 35)), int(min(GH, py + 20))
    box = coarse[y0:y1, x0:x1].sum()
    b0, b1 = int(max(0, py - 5)), int(min(GH, py + 5))
    band = (d[b0:b1] > 6).sum()
    if box >= 4 or band >= 40: react.append(ta)
# interactive moments: any system cursor but the plain arrow (the most common id), and presses
def arrow_ids():
    """ids of the plain arrow: from project.json, else the Cap project's recording-meta.json (shape names), else '0'"""
    if PJ.get('arrow_cursor_ids'): return set(map(str, PJ['arrow_cursor_ids']))
    d = os.path.dirname(os.path.realpath(src('cursor')))
    for _ in range(5):
        m = os.path.join(d, 'recording-meta.json')
        if os.path.exists(m):
            cur = json.load(open(m)).get('cursors', {})
            ids = {k for k, v in cur.items() if 'arrow' in str(v.get('shape', '')).lower()}
            if ids: return ids
        d = os.path.dirname(d)
    return {'0'}
ARROWS = arrow_ids(); print('plain-arrow cursor ids:', sorted(ARROWS))
spans = [[t - 0.2, t + 0.2] for t in react]
for i in range(len(MT) - 1):
    if MID[i] not in ARROWS: spans.append([MT[i] - 0.15, MT[i + 1] + 0.15])
for c in C['clicks']:
    if c.get('down'): t = c['time_ms'] / 1000 + SHIFT; spans.append([t - 0.4, t + 0.4])
spans.sort(); iv = []
for a, b in spans:
    if iv and a - iv[-1][1] < 0.5: iv[-1][1] = max(iv[-1][1], b)
    else: iv.append([a, b])
print('real-path intervals (reactive, interactive cursor, presses):', [(round(a, 2), round(b, 2)) for a, b in iv])

# ---------- 2. real path: exact, with a 10 ms zero-lag smoothing against sensor jitter ----------
HZ = 240; T_END = SEGS[-1][1] + 0.5
ts = np.arange(0, T_END, 1 / HZ)
raw = np.array([raw_stage(t) for t in ts])
k = np.exp(-0.5 * (np.arange(-6, 7) / (0.010 * HZ)) ** 2); k /= k.sum()       # symmetric Gaussian: no lag
pad = np.pad(raw, ((6, 6), (0, 0)), mode='edge')
sm = np.stack([np.convolve(pad[:, j], k, 'valid') for j in range(2)], 1)
spd = np.r_[0, np.hypot(*np.diff(sm, axis=0).T) * HZ]
def sm_at(t): return sm[min(len(ts) - 1, max(0, int(round(t * HZ))))]
def spd_at(t): return spd[min(len(ts) - 1, max(0, int(round(t * HZ))))]
SLOW = 100.0  # 150px/s at 1080 in stage units

# ---------- 3. extend real stretches to a resting join ----------
ext = []
for a, b in iv:
    a = max(0, a); b = min(T_END - 0.3, b)
    while a > 0 and spd_at(a) >= SLOW: a -= 1 / HZ
    while b < T_END - 0.3 and spd_at(b) >= SLOW: b += 1 / HZ
    if ext and a <= ext[-1][1]: ext[-1][1] = max(ext[-1][1], b)
    else: ext.append([a, b])
print('real stretches:', [(round(a, 2), round(b, 2)) for a, b in ext])

# ---------- clicks ----------
DROP = set(int(x) for x in PJ.get('clicks_drop_ms', []))  # presses the page ignored, etc.; presses after the last segment are dropped anyway
cl = C['clicks']; clicks = []
for i in range(0, len(cl), 2):
    d, u = cl[i]['time_ms'] / 1000 + SHIFT, cl[i + 1]['time_ms'] / 1000 + SHIFT
    if int(cl[i]['time_ms']) in DROP or d > SEGS[-1][1] - 0.2: continue
    clicks.append([d, max(u, d + 0.10)])
print('clicks:', clicks)

# ---------- 4. designed stretches ----------
def travel(p, q):
    d = np.hypot(q[0] - p[0], q[1] - p[1]) / 720
    return float(np.clip(0.48 + 0.68 * d, 0.54, 1.29))
def lingers(a, b):
    """rest stops: raw mouse stays within 40 units (60px@1080) for >= 0.6s"""
    tt = np.arange(a, b, 1 / 60); P = np.array([raw_stage(t) for t in tt]); out = []; i = 0
    while i < len(tt):
        j = i
        while j + 1 < len(tt) and np.hypot(*(P[j + 1] - P[i])) <= 40: j += 1
        if tt[j] - tt[i] >= 0.6:
            out.append((tt[i], tt[j], P[i:j + 1].mean(0))); i = j + 1
        else: i += 1
    return out
designed = []   # list of (a, b, moves=[(t0,t1,p0,p1)]) or None -> real
gaps = []; prev = 0.0
for a, b in ext:
    if a > prev + 1e-6: gaps.append((prev, a))
    prev = b
if prev < SEGS[-1][1]: gaps.append((prev, SEGS[-1][1]))
REST = 0.375
plans = []
for a, b in gaps:
    Pa = sm_at(a); Pb = sm_at(b) if b < SEGS[-1][1] else np.array(raw_stage(b))
    stops = []; last = Pa
    for ls, le, p in lingers(a, b):
        if np.hypot(*(p - last)) < 26.7: continue
        stops.append([ls, le, p]); last = p
    while stops and np.hypot(*(stops[-1][2] - Pb)) < 26.7: stops.pop()
    gclicks = [c for c in clicks if a < c[0] < b]
    CUTS = [(SEGS[i][1], SEGS[i + 1][0]) for i in range(len(SEGS) - 1)]
    def depart(t, p):
        """first time after t that the real mouse is more than 40 units from p"""
        for tt in np.arange(t, b, 1 / 60):
            if np.hypot(*(np.array(raw_stage(tt)) - p)) > 40: return tt
        return b
    def schedule(stops):
        moves = []; cur = Pa; avail = a + (0.1 if a > 0 else 0.5); cur_le = depart(a, Pa)
        seq = [(s[0], s[1], s[2]) for s in stops] + [(b, b, Pb)]
        owner = []  # which sequence index each click belongs to (-1 = Pa)
        for c0, c1 in gclicks:
            o = -1
            for k, (ls, le, p) in enumerate(seq):
                if c0 >= ls - 0.3: o = k
            owner.append(o)
        for (c0, c1), o in zip(gclicks, owner):
            if o == -1: avail = max(avail, c1 + REST)
        for k, (ls, le, p) in enumerate(seq):
            if np.hypot(*(p - cur)) < 0.5: continue
            T = travel(cur, p)
            final = k == len(seq) - 1
            latest = (b - T) if final else (le - REST - T)
            for (c0, c1), o in zip(gclicks, owner):
                if o == k: latest = min(latest, c0 - REST - T)
            start = max(avail, min(cur_le, latest))
            for ca, cb in CUTS:      # never move across a cut
                if start < cb and start + T > ca:
                    start = cb if cb <= latest + 1e-9 else ca - T
            if start < avail - 1e-9 or start > latest + 1e-9: return ('fail', k)
            if start < cur_le - 0.15: return ('fail', k)   # would leave before the real mouse (hover state left behind)
            arrive = start + T
            moves.append((start, arrive, cur.copy(), p.copy()))
            cur = p; cur_le = le
            avail = arrive + REST
            for (c0, c1), o in zip(gclicks, owner):
                if o == k: avail = max(avail, c1 + REST)
        return moves
    st = list(stops); mv = schedule(st)
    while isinstance(mv, tuple) and st:
        k = mv[1]; k = min(k, len(st) - 1)
        print(f'   drop stop {st[k][0]:.2f}-{st[k][1]:.2f} at ({st[k][2][0]:.0f},{st[k][2][1]:.0f})')
        st.pop(k); mv = schedule(st)
    if isinstance(mv, tuple): mv = None
    print('   stops kept:', [(round(x[0],2), round(x[1],2)) for x in st])
    plans.append((a, b, mv, Pa, Pb))
    print(f'designed {a:6.2f}-{b:6.2f}: ' + ('REAL (no fit)' if mv is None else
          ' | '.join(f'{m[0]:.2f}->{m[1]:.2f} ({m[2][0]:.0f},{m[2][1]:.0f})->({m[3][0]:.0f},{m[3][1]:.0f})' for m in mv)))

# ---------- lockstep: on the real path the cursor shows the moment of the screen frame on screen ----------
# The screen recording only captures a frame when something changes (often ~30 fps); a 60 fps cursor runs up to a frame
# ahead of the hover states under it. The renderer reads the screen on a 120 fps grid (ffmpeg CFR: an input frame with
# time p lands on grid index round(p * DFPS) and is repeated until the next one), so find that frame for each output time.
import subprocess
_PTS = np.array(sorted(float(x.strip(',')) for x in subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries', 'frame=pts_time',
                '-of', 'csv=p=0', src('display')], capture_output=True, text=True).stdout.split() if x.strip(',')))
_GRID = np.round(_PTS * DFPS).astype(int)
def shown_abs(ta):
    k = int(round((ta - DOFF) * DFPS)); j = np.searchsorted(_GRID, k, side='right') - 1
    return float(_PTS[max(0, j)]) + DOFF
def in_real(t): return any(a <= t < b for a, b in ext)

# ---------- smooth mode (project.json cursor.mode = 'smooth') ----------
# Instead of designed hops: the real path everywhere, heavily smoothed (zero-lag Gaussian, cursor.sigma s) through idle
# travel and exact (cursor.sigma_react s) wherever the screen reacts to the mouse, it is on something interactive, or it
# presses; the two blend over cursor.ramp s so the hand-off never jumps.
_CUR = PJ.get('cursor') or {}
SMOOTH = _CUR.get('mode') == 'smooth'
if SMOOTH:
    def _gauss(x, sigma):
        r = int(np.ceil(3 * sigma * HZ)); kk = np.exp(-0.5 * (np.arange(-r, r + 1) / (sigma * HZ)) ** 2); kk /= kk.sum()
        pp = np.pad(x, ((r, r), (0, 0)), mode='edge')
        return np.stack([np.convolve(pp[:, j], kk, 'valid') for j in range(2)], 1)
    HEAVY = _gauss(raw, float(_CUR.get('sigma', 0.12)))
    # reactive: lightly smoothed. 0.04 s keeps the tip within ~5 units (7 px at 1080) across its path 99% of the time,
    # and at most ~50 ms along it, so hover states, tooltips and crosshairs stay under the tip
    LIGHT = _gauss(raw, float(_CUR.get('sigma_react', 0.04)))
    RAMP = float(_CUR.get('ramp', 0.3))
    inside = np.zeros(len(ts), bool)
    for a, b in iv: inside[(ts >= a) & (ts < b)] = True
    # distance (s) to the nearest reactive sample, then a smoothstep ramp
    idx = np.where(inside)[0]
    if len(idx):
        pos = np.searchsorted(idx, np.arange(len(ts)))
        dl = np.abs(np.arange(len(ts)) - idx[np.clip(pos - 1, 0, len(idx) - 1)]); dr = np.abs(idx[np.clip(pos, 0, len(idx) - 1)] - np.arange(len(ts)))
        dist = np.minimum(dl, dr) / HZ
    else: dist = np.full(len(ts), 1e9)
    x = np.clip(1 - dist / RAMP, 0, 1); W = x * x * (3 - 2 * x)
    BLEND = W[:, None] * LIGHT + (1 - W[:, None]) * HEAVY
    print(f'smooth mode: sigma {_CUR.get("sigma", 0.12)} s idle, {_CUR.get("sigma_react", 0.04)} s reactive; reactive share {W.mean():.0%}')
    def _blend_at(t): return BLEND[min(len(ts) - 1, max(0, int(round(t * HZ))))]

def final_pos(t):
    if SMOOTH: return _blend_at(shown_abs(t) if W[min(len(ts) - 1, max(0, int(round(t * HZ))))] > 0.5 else t)
    for a, b, mv, Pa, Pb in plans:
        if a <= t < b and mv is not None:
            p = Pa
            for t0, t1, p0, p1 in mv:
                if t < t0: return p
                if t < t1:
                    e = float(MOVE(np.array((t - t0) / (t1 - t0)))); return p0 + (p1 - p0) * e
                p = p1
            return p
    return sm_at(shown_abs(t) if in_real(t) else t)

# ---------- 5. dense steps on the edited clock ----------
N = int(round(DUR * FPS)); steps = []; lastT = 0.0; lastP = None; path = []
events = []
for c0, c1 in clicks:
    e0, e1 = a2e(c0), a2e(c1)
    if e0 is None or e1 is None: print('click on cut footage dropped', c0); continue
    events.append((e0, 'down')); events.append((e1, 'up'))
events.sort()
ei = 0
for n in range(N + 1):
    te = n / FPS; ta = e2a(te); p = final_pos(ta); path.append([te, ta, float(p[0]), float(p[1])])
    while ei < len(events) and events[ei][0] <= te:
        tev, kind = events[ei]
        if tev > lastT: steps.append({'wait': tev - lastT}); lastT = tev
        steps.append({kind: True}); ei += 1
    if lastP is None:
        steps.append({'start': [float(p[0]), float(p[1])]}); lastP = p; continue
    if np.hypot(*(p - lastP)) >= 0.5:
        t0 = te - 1 / FPS
        if t0 > lastT + 1e-9: steps.append({'wait': t0 - lastT}); lastT = t0
        steps.append({'to': [float(p[0]), float(p[1])], 'dur': te - lastT}); lastT = te; lastP = p
steps.append({'wait': max(0.0, N / FPS - lastT)})
json.dump({'steps': steps, 'path': path, 'intended': [[e[0]] for e in events if e[1] == 'down'],
           'plans': [(a, b, None if mv is None else [(m[0], m[1]) for m in mv]) for a, b, mv, _, _ in plans],
           'real': ext}, open(B('cursor_steps.json'), 'w'))
print('steps', len(steps), 'frames', N + 1, 'edited duration', DUR)
