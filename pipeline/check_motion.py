"""Checks two camera/cursor rules on the planned edit, before rendering (needs build/cursor_states.json):
  1. The cursor stays fully inside the frame (after its entrance from off-frame, the first 0.67 s). Plan the camera so it never leaves: zoom out while the cursor travels
     somewhere the view doesn't cover, and back in once it has arrived. Where leaving can't be avoided, list the span
     in project.json 'cursor_out_ok' ([[t0, t1], ...], edited-clip seconds); there it may be fully out, but never
     half cut for longer than MAX_CUT seconds (crossing an edge) and never cut during a press.
  3. The clip ends fully zoomed out (the last camera move returns to full screen).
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
OK_OUT = [tuple(x) for x in PJ.get('cursor_out_ok', [])] + [(0.0, 0.67)]     # + the entrance from off-frame (skill: Cursor)
def allowed(t): return any(a <= t <= b for a, b in OK_OUT)
runs, i = [], 0
while i < len(state):
    if state[i] != 'in':
        j = i
        while j + 1 < len(state) and state[j + 1] != 'in': j += 1
        runs.append((i, j + 1)); i = j + 1
    else: i += 1
for i0, i1 in runs:
    a, b = i0 / FPS, i1 / FPS
    pressed = [p for p in presses if p[0] <= b and p[1] >= a and any(state[k] == 'cut' for k in range(max(i0, int(p[0] * FPS)), min(i1, int(p[1] * FPS) + 1)))]
    cut = [k for k in range(i0, i1) if state[k] == 'cut']; longest, c = 0, 0
    for k in range(i0, i1): c = c + 1 if state[k] == 'cut' else 0; longest = max(longest, c)
    ok_span = allowed(a) and allowed(b)
    bad = (not ok_span) or longest / FPS > MAX_CUT or bool(pressed)
    if bad: fail = True
    why = 'DURING A PRESS' if pressed else ('half cut too long' if longest / FPS > MAX_CUT else ('allowed (the entrance, or cursor_out_ok)' if ok_span else 'leaves the frame'))
    print(f"{'FAIL' if bad else 'ok  '} cursor not fully in frame {a:6.2f}-{b:6.2f} s (edited clip): {why}")
if not runs: print('ok   cursor fully in frame throughout')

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
# ---------- 3. end fully zoomed out ----------
zend = zoom_at(e2a(len(ST) / FPS))[0]
if zend > 1.0001: fail = True
print(f"{'FAIL' if zend > 1.0001 else 'ok  '} clip ends at zoom {zend:.2f} (must end fully zoomed out)")
sys.exit(1 if fail else 0)
