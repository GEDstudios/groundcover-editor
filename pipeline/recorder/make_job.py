"""Write a recorder job into ./jobs (the running recorder picks it up within a second).

  python3 make_job.py probe NAME --url URL [--post steps.json] [--eval measure.js] [--fake-time ISO]
  python3 make_job.py take  NAME --url URL --path paths/A.json --fake-time ISO [--pre-hover 1.5] [--dry 30]
common: --init content.js (page overrides, repeatable)  --viewport 1920 1080  --settle 5  --live (no response patching)

A probe opens the page, runs the post steps (clicks, waits; see impl.py), evaluates the JS (default measure.js: rects of
tabs, cards, cells, plots, legend, picker...) and saves out/NAME.json + out/NAME.png. Measure every target this way
before writing a path. A take records out/NAME/take.mp4 + cursor.json + meta.json, frame-stepped at 60 fps, 2x scale.
--dry N rehearses the take instead: a small JPG every N frames and cursor.json, no video.
fake_time sets the page's clock: charts and "last N hours" ranges end there, and it advances 1/60 s per frame.
"""
import argparse, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('kind', choices=['probe', 'take']); ap.add_argument('name')
ap.add_argument('--url', required=True); ap.add_argument('--path'); ap.add_argument('--fake-time')
ap.add_argument('--post'); ap.add_argument('--eval', default=os.path.join(HERE, 'measure.js'))
ap.add_argument('--init', action='append', default=[]); ap.add_argument('--no-canvasfix', action='store_true'); ap.add_argument('--viewport', type=int, nargs=2, default=[1920, 1080])
ap.add_argument('--settle', type=float, default=5); ap.add_argument('--pre-hover', type=float, default=1.5)
ap.add_argument('--live', action='store_true'); ap.add_argument('--calls', action='store_true'); ap.add_argument('--dry', type=int, default=0)
a = ap.parse_args()
job = {'type': a.kind, 'url': a.url, 'viewport': a.viewport, 'dsf': 3840 / a.viewport[0], 'settle': a.settle,
       'init_js': [open(f).read() for f in a.init]}
if a.fake_time: job['fake_time'] = a.fake_time
if a.live: job['no_patch'] = True
if a.no_canvasfix: job['no_canvasfix'] = True
if a.kind == 'probe':
    job['eval'] = open(a.eval).read(); job['calls'] = a.calls
    if a.post: job['post'] = json.load(open(a.post))
else:
    if not (a.path and a.fake_time): ap.error('a take needs --path and --fake-time')
    job['path'] = a.path; job['pre_hover'] = a.pre_hover
    if a.dry: job['dry'] = a.dry
os.makedirs(os.path.join(HERE, 'jobs'), exist_ok=True)
out = os.path.join(HERE, 'jobs', a.name + '.json')
json.dump(job, open(out, 'w')); print('queued', out)
