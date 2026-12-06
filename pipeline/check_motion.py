"""Checks two camera/cursor rules on the planned edit, before rendering (needs build/cursor_states.json):
  1. The cursor is either fully in the frame or fully out of it. It may cross an edge only while it is moving
     across the screen; it never rests, presses or lingers half cut by the frame edge.
     Fails on any press with the cursor cut, and on any cut stretch longer than MAX_CUT seconds.
  2. The camera never moves against the cursor: during each zoom move, the view centre's direction and the
     cursor's direction (both in screen-recording coordinates) must not oppose (cosine below AGAINST) while both move.
  python3 check_motion.py          exits 1 on any failure"""
import json, os, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan import *
from cursor_draw import Cursor
B = lambda *a: os.path.join(PROJECT_DIR, 'build', *a)
MAX_CUT, AGAINST, MIN_VIEW, MIN_CUR = 0.2, -0.3, 0.03, 0.03

ST = json.load(open(B('cursor_states.json')))
steps = json.load(open(B('cursor_steps.json')))
CUR = Cursor(size=0.6, press_tilt=27)
presses = []; t = 0.0; down = None
for s in steps['steps']:
    if 'wait' in s: t += s['wait']
    elif 'to' in s: t += s.get('dur', 0)
    elif s.get('down'): down = t
    elif s.get('up') and down is not None: presses.append((down, t)); down = None
fail = False

# ---------- 1. cursor in or out, never half ----------
state = []
for n, (x, y, tx, ty, rot, press) in enumerate(ST):
    te = n / FPS; ta = e2a(te)
    ox, oy = uv_to_out(x / 1280, y / 720, ta)
    (q1, q2), _ = CUR.project(ox + (tx - x) * 3, oy + (ty - y) * 3, rot, press, 3)
    p = np.vstack([q1, q2]); inside = (p[:, 0] >= 0) & (p[:, 0] < OUT_W) & (p[:, 1] >= 0) & (p[:, 1] < OUT_H)
    state.append('in' if inside.all() else 'out' if not inside.any() else 'cut')
runs, i = [], 0
while i < len(state):
    if state[i] == 'cut':
        j = i
        while j + 1 < len(state) and state[j + 1] == 'cut': j += 1
        runs.append((i / FPS, (j + 1) / FPS)); i = j + 1
    else: i += 1
for a, b in runs:
    pressed = [p for p in presses if p[0] <= b and p[1] >= a]
    bad = (b - a) > MAX_CUT or pressed
    if bad: fail = True
    print(f"{'FAIL' if bad else 'ok  '} cursor cut by the frame edge {a:6.2f}-{b:6.2f} s (edited clip){'  DURING A PRESS' if pressed else ''}")
if not runs: print('ok   cursor never cut by the frame edge')

# ---------- 2. camera never against the cursor ----------
for t0, t1, z, u, v in ZOOMS:
    ts = np.linspace(t0, t1, 31); worst = 1.0
    for a, b in zip(ts[:-1], ts[1:]):
        ea, eb = a2e(a), a2e(b)
        if ea is None or eb is None: continue
        dc = np.array(zoom_at(b)[1:]) - np.array(zoom_at(a)[1:])
        sa, sb = ST[min(len(ST) - 1, int(round(ea * FPS)))], ST[min(len(ST) - 1, int(round(eb * FPS)))]
        dm = np.array([(sb[0] - sa[0]) / 1280, (sb[1] - sa[1]) / 720])
        dt = b - a
        if np.linalg.norm(dc) / dt < MIN_VIEW or np.linalg.norm(dm) / dt < MIN_CUR: continue
        worst = min(worst, float(dc @ dm / (np.linalg.norm(dc) * np.linalg.norm(dm))))
    bad = worst < AGAINST
    if bad: fail = True
    print(f"{'FAIL' if bad else 'ok  '} zoom {t0:5.1f}-{t1:5.1f} -> {z} @ ({u}, {v}): " + ('cursor still during the move' if worst == 1.0 else f'worst direction match {worst:+.2f}'))
sys.exit(1 if fail else 0)
