"""Read the footage before deciding anything. Writes build/analysis.json and contact sheets into build/qa/.
  - screen events: runs of frame change (clicks, page loads, scrolls), each with the real mouse position
  - clicks from cursor.json
  - camera: the speaker's horizontal centre and head top, measured over time (sets camera.subject_x), and whether
    the top rows are clean backdrop
  - a contact sheet of the screen every 0.5 s with the real mouse marked
  python3 analyze.py"""
import os, json, subprocess, numpy as np, cv2
from plan import PJ, PROJECT_DIR, src, DOFF
B = lambda *a: os.path.join(PROJECT_DIR, 'build', *a)
os.makedirs(B('qa'), exist_ok=True)

def probe(path):
    o = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries', 'stream=width,height:format=duration', '-of', 'json', path],
                       capture_output=True, text=True).stdout
    j = json.loads(o); return j['streams'][0]['width'], j['streams'][0]['height'], float(j['format']['duration'])

C = json.load(open(src('cursor')))
MT = np.array([m['time_ms'] / 1000 for m in C['moves']]); MX = np.array([m['x'] for m in C['moves']]); MY = np.array([m['y'] for m in C['moves']])
def mouse(t):
    i = int(np.clip(np.searchsorted(MT, t, side='right') - 1, 0, len(MT) - 1)); return float(MX[i]), float(MY[i])

# ---------- screen: frame difference at 30 fps, 480 wide ----------
DWN, DHN, DDUR = probe(src('display')); h = int(round(480 * DHN / DWN / 2)) * 2
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', src('display'), '-vf', f'fps=30,scale=480:{h},format=gray', '-f', 'rawvideo', '-'],
                     capture_output=True).stdout
A = np.frombuffer(raw, np.uint8).reshape(-1, h, 480).astype(np.int16)
np.save(B('disp_g.npy'), A.astype(np.uint8))
frac = (np.abs(np.diff(A, axis=0)) > 14).mean(axis=(1, 2)); t = (np.arange(len(frac)) + 1) / 30
runs, i = [], 0
while i < len(frac):
    if frac[i] > 0.002:
        j = i
        while j + 1 < len(frac) and (frac[j + 1] > 0.002 or (j + 2 < len(frac) and frac[j + 2] > 0.002)): j += 1
        a = float(t[i] + DOFF); runs.append({'t0': round(a, 2), 't1': round(float(t[j] + DOFF), 2), 'max_pct': round(float(frac[i:j + 1].max() * 100), 2),
                                             'kind': 'page change / scroll' if frac[i:j + 1].max() > 0.03 else 'local change', 'mouse': mouse(a)})
        i = j + 1
    else: i += 1
clicks = [{'down': c['time_ms'] / 1000, 'mouse': mouse(c['time_ms'] / 1000)} for c in C['clicks'] if c['down']]

# ---------- camera: speaker position (bubble crop centre = median over the whole recording) ----------
subject, CWN, CHN = None, None, None
if PJ.get('camera') and PJ['sources'].get('camera'):
    CWN, CHN, CDUR = probe(src('camera'))
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', src('camera'), '-vf', 'fps=5,scale=480:-2', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
    ch = len(raw) // (480 * 3)
    cam = np.frombuffer(raw, np.uint8)[: (len(raw) // (480 * 270 * 3)) * 480 * 270 * 3].reshape(-1, 270, 480, 3).astype(int) if CHN * 480 // CWN == 270 else None
    k = CWN / 480
    bg = cam[:, 0:6].reshape(-1, 3).mean(0)                               # backdrop colour from the top rows
    fg = np.abs(cam - bg).sum(3) > 60
    tops, xs = [], []
    for f in fg:
        rows = np.nonzero(f[:, 60:420].sum(1) > 3)[0]
        if not len(rows): continue
        top = rows[0]; cols = np.nonzero(f[top:top + 40, :].sum(0) > 2)[0]
        tops.append(top * k); xs.append(cols.mean() * k)
    tops, xs = np.array(tops), np.array(xs)
    subject = {'subject_x_median': int(np.median(xs)), 'subject_x_range': [int(xs.min()), int(xs.max())],
               'head_top_px': {'min': int(tops.min()), 'median': int(np.median(tops))},
               'top_rows_clean': bool(fg[:, :int(tops.min() / k) - 2].sum() == 0),
               'bubble_note': 'bubble = square of full camera height centred on subject_x_median; check head fits inside the squircle'}
    half = CHN / 2
    if xs.min() - half < 0 or xs.max() + half > CWN: subject['warning'] = 'speaker moves near the frame edge; check the bubble crop at the extremes'

# ---------- cursor clock: which cursor-log time does each screen frame show? ----------
# On frames where the screen changes locally while the mouse moves (hover states, crosshairs), the change sits under the
# mouse. Score candidate offsets by the distance from the predicted mouse to the nearest changed pixel. Weak on its own
# (Cap measured +0.022 s against a chart crosshair, 2 px); use it to confirm project.json cursor_clock_offset.
clock = None
SKIP_CLOCK = PJ.get('skip_clock_estimate', False)   # the estimate decodes every frame at 864 wide: too much memory on a 120 fps CFR source
pts = [] if SKIP_CLOCK else np.array(sorted(float(x.strip(',')) for x in subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries', 'frame=pts_time',
               '-of', 'csv=p=0', src('display')], capture_output=True, text=True).stdout.split() if x.strip(',')))
Wc, Hc = 864, int(round(864 * DHN / DWN / 2)) * 2
raw = b'' if SKIP_CLOCK else subprocess.run(['ffmpeg', '-v', 'error', '-i', src('display'), '-fps_mode', 'passthrough', '-vf', f'scale={Wc}:{Hc},format=gray', '-f', 'rawvideo', '-'], capture_output=True).stdout
P = np.frombuffer(raw, np.uint8).reshape(-1, Hc, Wc); pts = pts[:len(P)]
cand = []
for i in range(1, len(P)):
    dmask = np.abs(P[i].astype(np.int16) - P[i - 1]) > 12; f = dmask.mean()
    if 0.00005 < f < 0.02:
        v = np.hypot(np.interp(pts[i] + .06, MT, MX) - np.interp(pts[i] - .06, MT, MX), np.interp(pts[i] + .06, MT, MY) - np.interp(pts[i] - .06, MT, MY))
        if v > 0.004: ys, xs = np.nonzero(dmask); cand.append((pts[i], xs, ys))
def _score(dd):
    s = 0
    for p, xs, ys in cand:
        x = np.interp(p + dd, MT, MX) * Wc; y = np.interp(p + dd, MT, MY) * Hc
        s += min(np.abs(xs - x).min(), 50) + min(np.abs(ys - y).min(), 50)
    return s / max(1, len(cand))
if len(cand) > 30:
    sc = sorted((_score(dd), dd) for dd in np.arange(-0.06, 0.0801, 0.005))
    clock = {'estimate': round(float(sc[0][1]), 3), 'frames_used': len(cand), 'score_spread': round(float(sc[-1][0] - sc[0][0]), 2)}

json.dump({'cursor_clock': clock, 'screen_events': runs, 'clicks': clicks, 'camera': subject, 'display': [DWN, DHN, DDUR], 'camera_size': [CWN, CHN]},
          open(B('analysis.json'), 'w'), indent=1)
print(json.dumps({'clicks': clicks, 'camera': subject, 'cursor_clock': clock}, indent=1))
print('\nscreen events:'); [print(f"  {r['t0']:6.2f}-{r['t1']:6.2f} {r['kind']:22s} {r['max_pct']:5.2f}%  mouse {r['mouse'][0]:.3f},{r['mouse'][1]:.3f}") for r in runs if r['max_pct'] > 0.5]

# ---------- contact sheets: every 0.5 s, mouse in red, clicks in blue ----------
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', src('display'), '-vf', 'fps=2,scale=640:-2', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], capture_output=True).stdout
W = 640; Hh = int(round(640 * DHN / DWN / 2)) * 2
fr = np.frombuffer(raw, np.uint8).reshape(-1, Hh, W, 3)
per = 20
for s in range(0, len(fr), per):
    tiles = []
    for i in range(s, min(s + per, len(fr))):
        im = fr[i].copy(); tt = i / 2 + DOFF; x, y = mouse(tt)
        cv2.circle(im, (int(x * W), int(y * Hh)), 9, (0, 0, 255), 3)
        if any(abs(c['down'] - tt) < 0.5 for c in clicks): cv2.rectangle(im, (int(x * W) - 14, int(y * Hh) - 14), (int(x * W) + 14, int(y * Hh) + 14), (255, 0, 0), 3)
        cv2.putText(im, f'{tt:.1f}', (6, 22), 0, 0.7, (0, 0, 255), 2); tiles.append(im)
    while len(tiles) % 4: tiles.append(np.full_like(tiles[0], 255))
    sheet = np.vstack([np.hstack(tiles[r:r + 4]) for r in range(0, len(tiles), 4)])
    cv2.imwrite(B('qa', f'contact_{s // per:02d}.jpg'), sheet, [cv2.IMWRITE_JPEG_QUALITY, 80])
print('contact sheets in build/qa/')
