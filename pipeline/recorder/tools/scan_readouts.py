"""Find every moment a chart read-out is on screen in a recorded take, and flag the ones outside the intended beats.

A groundcover chart read-out puts a dark time label (e.g. "5m Nov 05, 03:00:00") on the chart's x-axis strip. This
scans that strip in every frame (20 fps by default) and groups the hits into intervals.

    python3 scan_readouts.py TAKE.mp4 --start 56.6 --strip 603 628 [--split 1010] [--expect expect.json]

  --start   voice-clock time of the take's first frame (so intervals read on the same clock as the beat list)
  --strip   CSS y range of the x-axis label strip under the charts (measure.js: plot bottom + ~2 .. + ~27)
  --split   CSS x that separates the left and right chart columns (labels them L / R)
  --expect  JSON [[t0, t1], ...] of the beats where a read-out is meant to show; anything outside fails (exit 1)
Read-outs during cursor travel are the usual offenders: use go(..., shield=True) in paths.py for those moves.
"""
import argparse, json, subprocess, sys
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument('take'); ap.add_argument('--start', type=float, default=0.0)
ap.add_argument('--strip', type=float, nargs=2, default=[603, 628]); ap.add_argument('--split', type=float, default=1010)
ap.add_argument('--fps', type=int, default=20); ap.add_argument('--width', type=int, default=3840)
ap.add_argument('--viewport-w', type=float, default=1840); ap.add_argument('--expect')
a = ap.parse_args()
k = a.width / a.viewport_w
y0, y1 = int(a.strip[0] * k), int(a.strip[1] * k); h = max(2, (y1 - y0) // 4)
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', a.take, '-vf', 'fps=%d,crop=%d:%d:0:%d,scale=960:%d' % (a.fps, a.width, y1 - y0, y0, h),
                      '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], capture_output=True, check=True).stdout
n = len(raw) // (960 * h)
fr = np.frombuffer(raw, np.uint8)[:n * 960 * h].reshape(n, h, 960)
hits = []
for i in range(n):
    cols = np.where((fr[i] < 60).sum(axis=0) >= h * 0.6)[0]
    if len(cols) > 15:
        x = cols.mean() * (a.width / 960) / k
        hits.append((a.start + i / a.fps, 'L' if x < a.split else 'R', x))
iv = []
for t, side, x in hits:
    if iv and iv[-1][2] == side and t - iv[-1][1] < 1.5 / a.fps: iv[-1][1] = t
    else: iv.append([t, t, side])
exp = json.load(open(a.expect)) if a.expect else None
bad = []
for t0, t1, side in iv:
    ok = exp is None or any(e0 - 0.15 <= t0 and t1 <= e1 + 0.15 for e0, e1 in exp)
    print('%7.2f-%7.2f  %s  %s' % (t0, t1, side, '' if ok else '<- outside the beats'))
    if not ok: bad.append((t0, t1))
sys.exit(1 if bad else 0)
