"""Fails if the cursor is not fully inside the frame (after its entrance; spans in project.json cursor_out_ok are exempt)
or if a zoom/pan moves against the cursor.   python3 check_motion.py"""
import json, os, sys, numpy as np
from plan import *
B = lambda *a: os.path.join(PROJECT_DIR, 'build', *a)
ST = json.load(open(B('cursor_states.json')))
OK = [tuple(x) for x in PJ.get('cursor_out_ok', [])] + [(0, 0.67)]       # the entrance
L, U, R, D = 25, 36, 86, 74          # cursor body around the tip, 4K px at size 0.6 (artwork 62x61, hotspot 14,20)
bad, against = [], []
prev = None
for n, (x, y, tx, ty, rot, press) in enumerate(ST):
    t = n / FPS
    ox, oy = uv_to_out(tx / 1280, ty / 720, t)
    if not any(a <= t <= b for a, b in OK):
        if ox - L < 0 or oy - U < 0 or ox + R > OUT_W or oy + D > OUT_H: bad.append((round(t, 2), int(ox), int(oy)))
    z, cu, cv = zoom_at(t)
    if prev is not None:
        pz, pu, pv, px, py = prev
        vu, vv = (cu - pu) * FPS, (cv - pv) * FPS                # view centre speed (frame units/s)
        cx, cy = (tx / 1280 - px) * FPS, (ty / 720 - py) * FPS   # cursor speed (screen units/s)
        if np.hypot(vu, vv) > 0.02 and np.hypot(cx, cy) > 0.05 and (vu * cx + vv * cy) / (np.hypot(vu, vv) * np.hypot(cx, cy)) < -0.2:
            against.append(round(t, 2))
    prev = (z, cu, cv, tx / 1280, ty / 720)
def spans(ts):
    out = []
    for t in ts:
        if out and t - out[-1][1] < 0.05: out[-1][1] = t
        else: out.append([t, t])
    return out
print('cursor outside frame:', spans([b[0] for b in bad])[:20], bad[:5])
print('zoom against cursor:', spans(against)[:20])
sys.exit(1 if bad or against else 0)
