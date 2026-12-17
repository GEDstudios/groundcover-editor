"""Python port of CursorRig.draw: same paths, same matrix chain, same 3D press projection."""
import re, sys, numpy as np, cv2

PATH1 = 'M13.815 21.6622C12.0603 16.2417 17.2392 11.0491 22.7126 12.8903L53.6268 23.2904C60.5686 25.6259 59.7153 35.7058 52.4796 36.8408L42.2643 38.4436C41.4093 38.5778 40.7375 39.2467 40.5998 40.1012L38.7232 51.7434C37.574 58.8659 27.7051 59.8031 25.2354 53.0242L13.9038 21.9208L13.815 21.6622Z'
PATH2 = 'M18.6019 20.2096C18.0281 18.6346 19.53 17.0949 21.1188 17.6294L52.0327 28.0301C54.0161 28.6974 53.7723 31.5772 51.705 31.9015L37.9069 34.0661C37.0519 34.2002 36.3802 34.869 36.2424 35.7235L33.7871 50.947C33.4589 52.9821 30.6391 53.25 29.9335 51.3131L18.6019 20.2096Z'
HX, HY = 14, 20

def sample(d, per=24):
    toks = re.findall(r'[MCLZ]|-?[\d.]+', d); i = 0; pts = []; cur = None; cmd = None
    while i < len(toks):
        if toks[i] in 'MCLZ': cmd = toks[i]; i += 1
        if cmd == 'Z': break
        if cmd == 'M': cur = np.array([float(toks[i]), float(toks[i + 1])]); pts.append(cur); i += 2; cmd = 'L'
        elif cmd == 'L': cur = np.array([float(toks[i]), float(toks[i + 1])]); pts.append(cur); i += 2
        elif cmd == 'C':
            c = [np.array([float(toks[i + 2 * k]), float(toks[i + 2 * k + 1])]) for k in range(3)]; i += 6
            for s in np.linspace(0, 1, per)[1:]:
                pts.append((1 - s) ** 3 * cur + 3 * (1 - s) ** 2 * s * c[0] + 3 * (1 - s) * s * s * c[1] + s ** 3 * c[2])
            cur = c[2]
    return np.array(pts) - [HX, HY]
P1, P2 = sample(PATH1), sample(PATH2)

def rz(deg):
    a = np.radians(deg); c, s = np.cos(a), np.sin(a)
    m = np.eye(4); m[0, 0], m[0, 1], m[1, 0], m[1, 1] = c, -s, s, c; return m
def ry(deg):
    a = np.radians(deg); c, s = np.cos(a), np.sin(a)
    m = np.eye(4); m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c; return m

# The cursor is yellow, or black when asked for. It no longer follows the intro's colour.
CURSOR_COLOURS = {'yellow': ('#EAB20B', '#FDF4D8'), 'black': ('#000000', '#FFFFFF')}

def cursor_colour(cfg):
    """(fill, stroke) from project.json "cursor": {"colour": "yellow" | "black"}, yellow by default.
    Older projects with "fill"/"stroke" keep black if they had it; any other fill is drawn yellow."""
    cfg = cfg or {}
    name = cfg.get('colour')
    if name is None:
        fill = str(cfg.get('fill', '')).upper()
        name = 'black' if fill == '#000000' else 'yellow'
        if fill and fill not in ('#EAB20B', '#000000'):
            print(f'note: cursor fill {fill} is no longer used; drawing the yellow cursor', file=sys.stderr)
    if name not in CURSOR_COLOURS:
        raise SystemExit(f"cursor colour must be 'yellow' or 'black', not {name!r}")
    return CURSOR_COLOURS[name]

def hexbgr(h): h = h.lstrip('#'); return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))

class Cursor:
    def __init__(self, size=0.6, depth=700, tilt_axis=47, press_tilt=27, shrink=0.0, fill='#EAB20B', stroke='#FDF4D8'):
        self.size, self.depth, self.axis, self.tilt, self.shrink = size, depth, tilt_axis, press_tilt, shrink
        self.fill, self.stroke = hexbgr(fill), hexbgr(stroke)
    def project(self, X, Y, rot, press, k):
        sc = k * self.size * (1 - self.shrink * press)
        T = np.eye(4); T[0, 3], T[1, 3] = X, Y
        S = np.diag([sc, sc, sc, 1.0])
        Pm = np.eye(4); Pm[3, 2] = -1 / self.depth
        M = T @ S @ rz(np.degrees(rot)) @ Pm @ rz(self.axis) @ ry(self.tilt * press) @ rz(-self.axis)
        out = []
        for P in (P1, P2):
            h = np.c_[P, np.zeros(len(P)), np.ones(len(P))] @ M.T
            out.append(h[:, :2] / h[:, 3:4])
        return out, sc
    def draw(self, img, X, Y, rot, press, k, ss=4):
        """draw onto BGR uint8 img in place; X,Y = tip position in img px"""
        (q1, q2), sc = self.project(X, Y, rot, press, k)
        allp = np.vstack([q1, q2])
        pad = 3 * sc + 4
        x0, y0 = int(np.floor(allp[:, 0].min() - pad)), int(np.floor(allp[:, 1].min() - pad))
        x1, y1 = int(np.ceil(allp[:, 0].max() + pad)), int(np.ceil(allp[:, 1].max() + pad))
        H, W = img.shape[:2]
        X0, Y0, X1, Y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
        if X1 <= X0 or Y1 <= Y0: return
        w, h = (x1 - x0) * ss, (y1 - y0) * ss
        col = np.zeros((h, w, 3), np.float32); al = np.zeros((h, w), np.float32)
        def pts(q): return np.round((q - [x0, y0]) * ss * 16).astype(np.int32).reshape(-1, 1, 2)
        m = np.zeros((h, w), np.uint8); cv2.fillPoly(m, [pts(q1)], 255, cv2.LINE_AA, shift=4)
        a = m / 255.0; col[:] = 0; col += np.array(self.fill, np.float32) * a[..., None]; al = a.copy()
        m2 = np.zeros((h, w), np.uint8); cv2.fillPoly(m2, [pts(q2)], 255, cv2.LINE_AA, shift=4)
        a2 = m2 / 255.0
        col = col * (1 - a2[..., None]) + np.array(self.fill, np.float32) * a2[..., None]; al = al + a2 * (1 - al)
        m3 = np.zeros((h, w), np.uint8)
        cv2.polylines(m3, [pts(q2)], True, 255, max(1, int(round(3 * sc * ss))), cv2.LINE_AA, shift=4)
        a3 = m3 / 255.0
        col = col * (1 - a3[..., None]) + np.array(self.stroke, np.float32) * a3[..., None]; al = al + a3 * (1 - al)
        col = cv2.resize(col, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
        al = cv2.resize(al, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
        # al is coverage; col is premultiplied colour
        sl = (slice(Y0 - y0, Y1 - y0), slice(X0 - x0, X1 - x0))
        roi = img[Y0:Y1, X0:X1].astype(np.float32)
        roi = roi * (1 - al[sl][..., None]) + col[sl]
        img[Y0:Y1, X0:X1] = np.clip(roi + 0.5, 0, 255).astype(np.uint8)
