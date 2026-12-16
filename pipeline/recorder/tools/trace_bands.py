"""Trace a band chart from a frame of the original video: the envelopes of its lines over time.

Charts like Node CPU utilization draw several series (Max, P90, Avg, Min) as overlapping saw-teeth. Recreating them
point by point from a 1080p frame is impossible, but their envelopes are measurable: per column, the topmost and the
bottommost coloured pixel. Over a window of a few teeth:
  P   = high percentile of the top curve     (peaks of the upper band)
  V   = low percentile of the top curve      (valleys of the upper band; reliable only when teeth are >= ~8 px wide)
  Gp  = high percentile of the bottom curve  (not the Min peaks: the bottom curve rarely reaches them)
  Gv  = low percentile of the bottom curve   (valleys of the lowest band)
Rebuild the series from these with a model, then CHECK it by rendering a probe and comparing with compare_panels.py.
Lessons from the right-sized example (examples/right-sized/node_fix.py):
  - where the bands merge in the original (quiet night hours), make the series identical, or ordered clamping
    (Max >= P90 >= Avg >= Min) collapses them into flat shelves;
  - keep a constant tooth amplitude for the lowest band, and blend the upper band into it as P approaches it;
  - spikes (a series at 100 %) are separate: give them the original's shape (flat top) and exclude them here.

    python3 trace_bands.py FRAME.png --plot X0 X1 Y100 Y0 --span START_TS HOURS [--step 600] [--win 1.0]
        [--exclude TS ...] --out envelopes.json
  --plot  frame px: first and last data column, the 100 % and 0 % gridline rows
"""
import argparse, json
import numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument('frame'); ap.add_argument('--plot', type=float, nargs=4, required=True)
ap.add_argument('--span', type=float, nargs=2, required=True); ap.add_argument('--step', type=float, default=600)
ap.add_argument('--win', type=float, default=1.0, help='window in hours'); ap.add_argument('--exclude', type=float, nargs='*', default=[])
ap.add_argument('--exclude-min', type=float, default=25); ap.add_argument('--out', required=True)
a = ap.parse_args()
x0, x1, y100, y0 = [int(round(v)) for v in a.plot]
im = np.asarray(Image.open(a.frame).convert('RGB')).astype(int)
r, g, b = im[:, :, 0], im[:, :, 1], im[:, :, 2]
coloured = (((im.max(2) - im.min(2)) > 12) | (im.max(2) < 200))
yellow = (r > 160) & (g > 180) & (b < 150) & (g > b + 60)
grid = set(range(y100 - 2, y100 + 3)) | set(range((y100 + y0) // 2 - 2, (y100 + y0) // 2 + 3)) | set(range(y0 - 2, y0 + 4))
pct = lambda y: (y0 - y) / (y0 - y100) * 100
T, B = [], []
for x in range(x0, x1 + 1):
    ys = [y for y in range(y100 + 3, y0 - 2) if coloured[y, x] and not yellow[y, x] and y not in grid]
    T.append(min(ys) if ys else np.nan); B.append(max(ys) if ys else np.nan)
T, B = np.array(T, float), np.array(B, float)
start, hours = a.span
tt = start + (np.arange(x0, x1 + 1) - x0) / (x1 - x0) * hours * 3600
bad = np.zeros(len(tt), bool)
for tc in a.exclude: bad |= np.abs(tt - tc) < a.exclude_min * 60
rows = []
for t in np.arange(start, start + hours * 3600 + 1, a.step):
    m = (np.abs(tt - t) < a.win * 1800) & ~bad & ~np.isnan(T)
    if m.sum() < 4: rows.append([t, None, None, None, None]); continue
    rows.append([t, pct(np.percentile(T[m], 8)), pct(np.percentile(T[m], 92)), pct(np.percentile(B[m], 8)), pct(np.percentile(B[m], 92))])
A = np.array([[np.nan if v is None else v for v in r_] for r_ in rows], float)
for k in range(1, 5):
    ok = ~np.isnan(A[:, k]); A[:, k] = np.interp(A[:, 0], A[ok, 0], A[ok, k])
json.dump({'columns': ['t', 'P', 'V', 'Gp', 'Gv'], 'rows': A.round(3).tolist()}, open(a.out, 'w'))
print('wrote', a.out, len(A), 'rows')
