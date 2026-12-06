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
HAS_CAM = bool(PJ.get('camera')) and bool(PJ['sources'].get('camera'))   # screen-only recordings (voiceover) have no camera
_CJ = PJ.get('camera') or {}
CAM = [tuple(c) for c in _CJ.get('moves', [])]
BUB = _CJ.get('bubble_px', 406); BUB_M = _CJ.get('margin_px', 80)
CAM_W, CAM_H = _CJ.get('size', [1920, 1080])
# bubble framing = full-screen framing: a square of the FULL camera height, centred on the speaker (measured, see analyze.py)
BUB_CROP = (_CJ.get('subject_x', CAM_W / 2), CAM_H / 2, CAM_H)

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

# Drift: while the view holds between moves it keeps pushing in slowly (linear), so the camera is never dead still.
# Each move starts from the drifted view and lands exactly on its framing; the drift then restarts from there.
_DR = PJ.get('drift') or {}
DRIFT_RATE, DRIFT_MAX = float(_DR.get('rate', 0.0)), float(_DR.get('max', 0.04))
def _clampc(c, h): return min(max(c, h), 1 - h)
def _drifted(z, cu, cv, hold, span):
    """The view after drifting for `hold` seconds of a hold `span` seconds long. The rate is slowed for long
    holds so the drift reaches DRIFT_MAX only as the hold ends: the camera never stops moving.
    A view resting against a frame edge stays against it, so the push-in never cuts into what that edge was framing."""
    cu, cv = _clampc(cu, 0.5 / z), _clampc(cv, 0.5 / z)
    if z <= 1.0001 and not _DR.get('when_full', False): return z, cu, cv     # the whole screen holds still
    rate = min(DRIFT_RATE, DRIFT_MAX / span) if span > 0 else DRIFT_RATE
    zd = z * (1.0 + min(rate * max(hold, 0.0), DRIFT_MAX))
    h, hd, eps = 0.5 / z, 0.5 / zd, 0.005
    def anchor(c):
        if c - h <= eps and c + h >= 1 - eps: return c          # the whole frame: push in on the centre
        if c - h <= eps: return c - h + hd                     # keep the view's edge where it is
        if c + h >= 1 - eps: return c + h - hd
        return c
    return zd, anchor(cu), anchor(cv)
def zoom_at(ta):
    """(z, cu, cv): size interpolated geometrically, centre linearly, on the Move curve; clamped to the frame"""
    z, cu, cv, hold0 = 1.0, 0.5, 0.5, 0.0
    for t0, t1, z1, u1, v1 in ZOOMS:
        if ta <= t0: break
        zs, us, vs = _drifted(z, cu, cv, t0 - hold0, t0 - hold0)   # the view as the drift left it
        u1, v1 = _clampc(u1, 0.5 / z1), _clampc(v1, 0.5 / z1)
        e = ease((min(ta, t1) - t0) / (t1 - t0))
        zz = zs * (z1 / zs) ** e; uu = us + (u1 - us) * e; vv = vs + (v1 - vs) * e
        if ta < t1:
            h = 0.5 / zz
            return zz, _clampc(uu, h), _clampc(vv, h)
        z, cu, cv, hold0 = z1, u1, v1, t1
    nxt = [t0 for t0, *_ in ZOOMS if t0 >= ta]
    end = nxt[0] if nxt else SEGS[-1][1]
    return _drifted(z, cu, cv, ta - hold0, end - hold0)

DISP_W, DISP_H = PJ.get('display_size', [3456, 2234])      # native screen-recording size (analyze.py prints it)
def disp_to_uv(x, y):
    return (x * DISP_W - CX0) / CW, (y * DISP_H - CY0) / CH
def uv_to_out(u, v, ta):
    z, cu, cv = zoom_at(ta)
    return ((u - cu) * z + 0.5) * OUT_W, ((v - cv) * z + 0.5) * OUT_H

def cam_at(ta):
    """0 = full screen, 1 = bubble"""
    if not HAS_CAM: return 1.0
    s = 0.0
    for t0, t1, st in CAM:
        tgt = 1.0 if st == 'bubble' else 0.0
        if ta <= t0: break
        e = ease((min(ta, t1) - t0) / (t1 - t0)); s = s + (tgt - s) * e
        if ta < t1: break
        s = tgt
    return s
