"""Rebuild the party-shop node CPU series (2-day and 1-day views) in data/charts3.json from envelopes traced on the
original's frames with tools/trace_bands.py. Upper band (Max/P90/Avg) and Min band share a 20-minute saw-tooth; at
night they merge into one line, as in the original.

    python3 ../../tools/trace_bands.py orig_2d.png --plot 1126 1785 500 602 --span <end-48h> 48 --step 600 --win 1.0 \
        --exclude <spike times> --out env2d.json
    python3 ../../tools/trace_bands.py orig_1d.png --plot 1128 1785 500 602 --span <end-24h> 24 --step 300 --win 0.75 \
        --exclude <spike times> --out env1d.json
    python3 node_fix.py env2d.json env1d.json
Then render a probe of both views and compare them with the original (tools/compare_panels.py) before recording."""
import json, os, sys, numpy as np
from datetime import datetime, timezone, timedelta
TZ = timezone(timedelta(hours=2))
F = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'charts3.json')
d = json.load(open(F))
def smooth(v, k):
    k = max(1, k); pad = np.pad(v, (k, k), mode='edge'); c = np.convolve(pad, np.ones(2 * k + 1) / (2 * k + 1), 'same')
    return c[k:-k]
def blend_s(P):
    return np.clip((P - 30.0) / 20.0, 0, 1)

# ---------- 2-day (alt series: hi on alternate 10-min points, lo on the others)
e2 = np.array(json.load(open(sys.argv[1]))['rows'])            # t, P, V, Gp, Gv  every 10 min
t2 = e2[:, 0]; P2 = smooth(e2[:, 1], 6); Gv2 = smooth(e2[:, 4], 6) + 1.0
for name in ('Max', 'P90', 'Avg', 'Min'):
    x = d['ps2d']['node'][name]
    tt = x['t0'] + np.arange(len(x['hi'])) * x['dt']
    P = np.interp(tt, t2, P2); Gv = np.interp(tt, t2, Gv2); s = blend_s(P)
    min_hi, min_lo = Gv + 11.0, Gv
    up_hi = s * P + (1 - s) * min_hi
    up_lo = s * (Gv + 7.0) + (1 - s) * min_lo
    if name == 'Min': hi, lo = min_hi, min_lo
    elif name == 'Avg': hi, lo = min_hi + 0.75 * (up_hi - min_hi), min_lo + 0.5 * (up_lo - min_lo)
    elif name == 'P90': hi, lo = up_hi, up_lo
    else: hi, lo = up_hi + 1.0 * s, up_lo
    x['hi'] = [round(float(v), 2) for v in hi]; x['lo'] = [round(float(v), 2) for v in lo]

# ---------- 1-day (5-min points; one tooth = 4 points, peaks where the old data peaked)
e1 = np.array(json.load(open(sys.argv[2]))['rows'])            # every 5 min
t1 = e1[:, 0]; P1 = smooth(e1[:, 1], 8); V1 = smooth(e1[:, 2], 8); Gv1 = smooth(e1[:, 4], 8) + 1.5
n = d['ps1d']['node']
ts = np.array([p[0] for p in n['Max']['v']])
old = {k: np.array([p[1] for p in n[k]['v']]) for k in ('Max', 'P90', 'Avg', 'Min')}
# phase: index within the 4-point tooth where the old Max peaked most often
ph = np.bincount([(i % 4) for i in range(1, len(ts) - 1) if old['P90'][i] >= old['P90'][i - 1] and old['P90'][i] >= old['P90'][i + 1]], minlength=4).argmax()
UP = [1.0, 0.18, 0.0, 0.09]; MN = [1.0, 0.0, 0.11, 0.69]; AV = [1.0, 0.1, 0.0, 0.35]
P = np.interp(ts, t1, P1); V = np.interp(ts, t1, V1); Gv = np.interp(ts, t1, Gv1); s = blend_s(P)
A = 12.0 + 2.0 * s
out = {k: [] for k in ('Max', 'P90', 'Avg', 'Min')}
spikes = [t for t, v in d['ps2d']['node']['Max']['spikes']]
for i, t in enumerate(ts):
    k = (i - ph) % 4
    mn = Gv[i] + MN[k] * A[i]
    up = V[i] + UP[k] * (P[i] - V[i])
    p90 = s[i] * up + (1 - s[i]) * mn
    p90 = max(p90, mn)
    avg = mn + (0.75 if k == 0 else 0.5) * (p90 - mn)
    mx = p90 + (1.0 * s[i] if k == 0 else 0.0)
    # spikes: Max flat at 100 % for three points, P90 ~85-89 %, Avg ramps 55-62 %
    for j, tc in enumerate(spikes):
        if -1 <= round((t - tc) / 300) <= 1:
            q = round((t - tc) / 300) + 1
            mx = 100.0; p90 = [85.0, 87.0, 89.0][q]; avg = [55.0, 59.0, 62.0][q]
    out['Max'].append(mx); out['P90'].append(p90); out['Avg'].append(avg); out['Min'].append(mn)
for k in out:
    n[k]['v'] = [[float(t), round(float(v), 2)] for t, v in zip(ts, out[k])]
json.dump(d, open(F, 'w'))
print('phase', ph, 'spikes in 1d', sum(1 for t in ts for tc in spikes if abs(t - tc) < 160))
