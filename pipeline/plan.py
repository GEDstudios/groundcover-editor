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
CAM = [tuple(c) for c in PJ['camera']['moves']]
NO_CAM = bool(PJ['camera'].get('none'))          # screen-only video (no speaker): screen always shown, no camera layer
DFPS = PJ.get('display_fps', 120)               # frame grid of the screen file (Cap: 120; recorded takes: 60)
DRIFT = PJ.get('zoom_drift', 0.006)             # linear push-in per second while zoomed in (skill: ~0.6%/s, at most 4%)
DRIFT_MAX = 0.04
BUB = PJ['camera']['bubble_px']; BUB_M = PJ['camera']['margin_px']
CAM_W, CAM_H = PJ['camera'].get('size', [1920, 1080])
# bubble framing = full-screen framing: a square of the FULL camera height, centred on the speaker (measured, see analyze.py)
BUB_CROP = (PJ['camera']['subject_x'], CAM_H / 2, CAM_H)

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

def _drift(z, held):
    """slow linear push-in while zoomed in; slowed on long holds so it never stops, capped at 4%"""
    if z <= 1.0001 or held <= 0: return 1.0
    return 1 + DRIFT_MAX * (1 - np.exp(-DRIFT * held / DRIFT_MAX))

def zoom_at(ta):
    """(z, cu, cv): size interpolated geometrically, centre linearly, on the Move curve; clamped to the frame.
    While a zoomed-in view holds, it pushes in slowly (linear, ~0.6%/s, at most 4%); the next move starts from there."""
    z, cu, cv = 1.0, 0.5, 0.5; held_from = None
    for t0, t1, z1, u1, v1 in ZOOMS:
        if ta <= t0: break
        if held_from is not None: z = z * _drift(z, t0 - held_from)
        e = ease((min(ta, t1) - t0) / (t1 - t0))
        z = z * (z1 / z) ** e; cu = cu + (u1 - cu) * e; cv = cv + (v1 - cv) * e
        if ta < t1: held_from = None; break
        z, cu, cv = z1, u1, v1; held_from = t1
    if held_from is not None and ta > held_from:
        h0 = 0.5 / z; z = z * _drift(z, ta - held_from); h = 0.5 / z
        # a view resting against a frame edge stays against it while it pushes in
        if abs(cu - h0) < 1e-3: cu = h
        elif abs(cu - (1 - h0)) < 1e-3: cu = 1 - h
        if abs(cv - h0) < 1e-3: cv = h
        elif abs(cv - (1 - h0)) < 1e-3: cv = 1 - h
    h = 0.5 / z
    return z, min(max(cu, h), 1 - h), min(max(cv, h), 1 - h)

DISP_W, DISP_H = PJ.get('display_size', [3456, 2234])      # native screen-recording size (analyze.py prints it)
def disp_to_uv(x, y):
    return (x * DISP_W - CX0) / CW, (y * DISP_H - CY0) / CH
def uv_to_out(u, v, ta):
    z, cu, cv = zoom_at(ta)
    return ((u - cu) * z + 0.5) * OUT_W, ((v - cv) * z + 0.5) * OUT_H

def cam_at(ta):
    """0 = full screen, 1 = bubble"""
    if NO_CAM: return 1.0
    s = 0.0
    for t0, t1, st in CAM:
        tgt = 1.0 if st == 'bubble' else 0.0
        if ta <= t0: break
        e = ease((min(ta, t1) - t0) / (t1 - t0)); s = s + (tgt - s) * e
        if ta < t1: break
        s = tgt
    return s
