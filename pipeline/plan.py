"""The edit plan, read from project.json. Every other script imports this.
Clocks: 'abs' = recording clock (mic / camera / cursor.json); display file time = abs - display_offset;
'edited' = the main clip after cuts; 'timeline' = the finished video (template intro + clip + outro)."""
import json, os, numpy as np

PROJECT_DIR = os.environ.get('GC_PROJECT', os.getcwd())
PJ = json.load(open(os.path.join(PROJECT_DIR, 'project.json')))
def src(key): return os.path.join(PROJECT_DIR, PJ['sources'][key])

DOFF = PJ['display_offset']
OUT_W, OUT_H, FPS = 3840, 2160, 60
CX0, CY0, CW, CH = PJ['screen_crop']          # even values only: ffmpeg rounds odd crops on yuv420 and the frame size drifts
BANNER = PJ.get('banner_fill')                # native px x0,y0,x1,y1 filled with page white (demo-site banner), or null
SEGS = [tuple(s) for s in PJ['segments']]
VOICE_END = PJ['voice_end']
ZOOMS = [tuple(z) for z in PJ['zooms']]
HAS_CAM = bool(PJ.get('camera')) and bool(PJ['sources'].get('camera'))   # screen-only recordings: camera null
_C = PJ['camera'] if HAS_CAM else {'moves': [], 'bubble_px': 406, 'margin_px': 80, 'subject_x': 960}
CAM = [tuple(c) for c in _C['moves']]
BUB = _C['bubble_px']; BUB_M = _C['margin_px']
CAM_W, CAM_H = _C.get('size', [1920, 1080])
# bubble framing = full-screen framing: a square of the FULL camera height, centred on the speaker (measured, see analyze.py)
BUB_CROP = (_C['subject_x'], CAM_H / 2, CAM_H)
# Zoomed-in views may use the whole recorded screen, not only the 16:9 crop: native px [x0, y0, x1, y1] (default = the crop).
# A Mac screen is taller than 16:9, so the rows below the crop hold real UI (a click near the bottom stays in view when zoomed).
ZB = PJ.get('zoom_bounds') or [CX0, CY0, CX0 + CW, CY0 + CH]
ZU0, ZV0, ZU1, ZV1 = (ZB[0] - CX0) / CW, (ZB[1] - CY0) / CH, (ZB[2] - CX0) / CW, (ZB[3] - CY0) / CH
DRIFT = PJ.get('drift')        # {'rate': 0.006, 'max': 0.04}: slow linear push-in while zoomed in (skill: Plan zooms); null = none

def _starts():
    out, acc = [], 0.0
    for a, b in SEGS: out.append(acc); acc += b - a
    return out, acc
_STARTS, DUR = _starts()
NCLIP = int(round(DUR * 60))          # main clip frames; every clip file and the voice are exactly NCLIP/60 s long
CLIP_LEN = NCLIP / 60

def e2a(te):
    for (a, b), s in zip(SEGS, _STARTS):
        if te < s + (b - a) or (a, b) == SEGS[-1]: return a + (te - s)
def a2e(ta):
    for (a, b), s in zip(SEGS, _STARTS):
        if a <= ta <= b: return s + (ta - a)
    return None

def bez(x1, y1, x2, y2):
    def f(x):
        x = np.clip(x, 0, 1); lo, hi = np.zeros_like(x, dtype=float), np.ones_like(x, dtype=float)
        for _ in range(40):
            m = (lo + hi) / 2; b = 3*(1-m)**2*m*x1 + 3*(1-m)*m*m*x2 + m**3
            lo = np.where(b < x, m, lo); hi = np.where(b < x, hi, m)
        t = (lo + hi) / 2; return 3*(1-t)**2*t*y1 + 3*(1-t)*t*t*y2 + t**3
    return f
MOVE = bez(.7, 0, .3, 1)
def ease(x): return float(MOVE(np.array(x)))

def _drift(z1, held, hold_len):
    """push-in factor for a view at zoom z1 held for `held` s of a `hold_len` s hold. Full screen stays still.
    Linear at DRIFT.rate per second; on holds long enough to pass DRIFT.max the rate is slowed so it never stops."""
    if not DRIFT or z1 <= 1.0001 or held <= 0: return 1.0
    r, m = DRIFT['rate'], DRIFT['max']
    if hold_len and hold_len * r > m: r = m / hold_len
    return 1.0 + r * held

def zoom_at(ta):
    """(z, cu, cv): size interpolated geometrically, centre linearly, on the Move curve; clamped to the frame.
    While zoomed in, the held view drifts in slowly (DRIFT); the next move starts from the drifted size, so nothing jumps."""
    z, cu, cv = 1.0, 0.5, 0.5
    for i, (t0, t1, z1, u1, v1) in enumerate(ZOOMS):
        if ta <= t0: break
        e = ease((min(ta, t1) - t0) / (t1 - t0))
        z = z * (z1 / z) ** e; cu = cu + (u1 - cu) * e; cv = cv + (v1 - cv) * e
        if ta < t1: break
        nxt = ZOOMS[i + 1][0] if i + 1 < len(ZOOMS) else ta
        hold_len = (nxt - t1) if i + 1 < len(ZOOMS) else None
        z = z1 * _drift(z1, min(ta, nxt) - t1, hold_len); cu, cv = u1, v1
    h = 0.5 / z
    return z, min(max(cu, ZU0 + h), ZU1 - h), min(max(cv, ZV0 + h), ZV1 - h)

DISP_W, DISP_H = PJ.get('display_size', [3456, 2234])      # native screen-recording size (analyze.py prints it)
def disp_to_uv(x, y):
    return (x * DISP_W - CX0) / CW, (y * DISP_H - CY0) / CH
def uv_to_out(u, v, ta):
    z, cu, cv = zoom_at(ta)
    return ((u - cu) * z + 0.5) * OUT_W, ((v - cv) * z + 0.5) * OUT_H

def cam_at(ta):
    """0 = full screen, 1 = bubble"""
    s = 0.0
    for t0, t1, st in CAM:
        tgt = 1.0 if st == 'bubble' else 0.0
        if ta <= t0: break
        e = ease((min(ta, t1) - t0) / (t1 - t0)); s = s + (tgt - s) * e
        if ta < t1: break
        s = tgt
    return s
