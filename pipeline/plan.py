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
# Camera (the speaker). A screen-only video has none: "camera": null, or {"none": true}, or no sources.camera.
_CJ = PJ.get('camera') or {}
HAS_CAM = bool(_CJ) and not _CJ.get('none') and bool(PJ['sources'].get('camera'))
NO_CAM = not HAS_CAM
CAM = [tuple(c) for c in _CJ.get('moves', [])]
BUB = _CJ.get('bubble_px', 406); BUB_M = _CJ.get('margin_px', 80)
CAM_W, CAM_H = _CJ.get('size', [1920, 1080])
# bubble framing = full-screen framing: a square of the FULL camera height, centred on the speaker (measured, see analyze.py)
BUB_CROP = (_CJ.get('subject_x', CAM_W / 2), CAM_H / 2, CAM_H)
DFPS = PJ.get('display_fps', 120)               # frame grid of the screen file (Cap: 120; recorded takes: 60)
# Zoomed-in views may use the whole recorded screen, not only the 16:9 crop: native px [x0, y0, x1, y1] (default = the crop).
# A Mac screen is taller than 16:9, so the rows below the crop hold real UI (a click near the bottom stays in view when zoomed).
ZB = PJ.get('zoom_bounds') or [CX0, CY0, CX0 + CW, CY0 + CH]
ZU0, ZV0, ZU1, ZV1 = (ZB[0] - CX0) / CW, (ZB[1] - CY0) / CH, (ZB[2] - CX0) / CW, (ZB[3] - CY0) / CH
# Drift (skill: Plan zooms): while zoomed in, the view pushes in slowly and linearly, about 0.6%/s, at most 4%, slowed on
# long holds so it never stops; a view resting against an edge stays against it; full screen holds still.
#   "drift": {"rate": 0.006, "max": 0.02, "when_full": false}   (default when absent);  "drift": null or false = none.
#   The older "zoom_drift": <rate> still works.
_DR = PJ['drift'] if 'drift' in PJ else {'rate': PJ.get('zoom_drift', 0.006)}
_DR = _DR or {}
# A view whose edges sit in narrow gaps between lines of text can have a smaller cap of its own, by zoom size:
#   "drift_max_at": {"1.25": 0.007}
DRIFT_MAX_AT = {round(float(k), 4): float(v) for k, v in (PJ.get('drift_max_at') or {}).items()}
DRIFT_RATE, DRIFT_MAX, DRIFT_FULL = float(_DR.get('rate', 0.0)), float(_DR.get('max', 0.02)), bool(_DR.get('when_full', False))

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

def _clamp(cu, cv, z):
    """keep a view of zoom z inside the zoom bounds"""
    h = 0.5 / z
    return min(max(cu, ZU0 + h), ZU1 - h), min(max(cv, ZV0 + h), ZV1 - h)

def _drifted(z, cu, cv, hold, span):
    """The view after drifting for `hold` s of a hold `span` s long. On long holds the rate is slowed so the drift
    reaches its cap only as the hold ends: the camera never stops. A view resting against an edge of the zoom bounds
    stays against it, so the push-in never cuts into what that edge was framing."""
    cu, cv = _clamp(cu, cv, z)
    if hold <= 0 or DRIFT_RATE <= 0 or (z <= 1.0001 and not DRIFT_FULL): return z, cu, cv
    dmax = DRIFT_MAX_AT.get(round(z, 4), DRIFT_MAX)
    rate = min(DRIFT_RATE, dmax / span) if span > 0 else DRIFT_RATE
    zd = z * (1.0 + min(rate * hold, dmax))
    h, hd, eps = 0.5 / z, 0.5 / zd, 0.005
    def anchor(c, lo, hi):
        if c - h <= lo + eps and c + h >= hi - eps: return c     # the whole width: push in on the centre
        if c - h <= lo + eps: return c - h + hd                  # keep the view's edge where it is
        if c + h >= hi - eps: return c + h - hd
        return c
    return zd, anchor(cu, ZU0, ZU1), anchor(cv, ZV0, ZV1)

def zoom_at(ta):
    """(z, cu, cv) at abs time ta: size interpolated geometrically, centre linearly, on the Move curve; kept inside the
    zoom bounds. Between moves a zoomed-in view drifts (above); each move starts from the drifted view, so nothing jumps."""
    z, cu, cv, hold0 = 1.0, 0.5, 0.5, 0.0
    for t0, t1, z1, u1, v1 in ZOOMS:
        if ta <= t0: break
        zs, us, vs = _drifted(z, cu, cv, t0 - hold0, t0 - hold0)     # the view as the drift left it
        u1, v1 = _clamp(u1, v1, z1)
        e = ease((min(ta, t1) - t0) / (t1 - t0))
        zz = zs * (z1 / zs) ** e; uu = us + (u1 - us) * e; vv = vs + (v1 - vs) * e
        if ta < t1: return (zz,) + _clamp(uu, vv, zz)
        z, cu, cv, hold0 = z1, u1, v1, t1
    nxt = [t0 for t0, *_ in ZOOMS if t0 >= ta]
    return _drifted(z, cu, cv, ta - hold0, (nxt[0] if nxt else SEGS[-1][1]) - hold0)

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
