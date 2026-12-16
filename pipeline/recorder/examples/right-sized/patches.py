"""Response rewrites for the recording browser only (nothing in the tenant changes). Reloaded for every job.

Everything shown matches the original video (recorded Nov 5 2026, 17:33 Asia/Jerusalem):
- Autonomous Infra (cluster full-loop-demo): answered from data/rows.json, the cluster's 65 workloads with the 22 rows
  visible in the original set exactly (10 optimized, 12 available) and the hidden rows balanced so every total and
  percentage matches (-$850.59 / -$85.37 / -$935.96; 52% / 26% / 43%, 4%, 47%; under-provisioned 8 + 2).
  Facets as in the original.
- cake-api charts (party-shop-auto, party-shop): request and desired request as read off the original's charts, usage
  lines digitized from its frames (data/charts.json), on the requested time grid.
"""
import json, math, os, re
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROWS = json.load(open(os.path.join(HERE, 'data', 'rows.json')))
CH = json.load(open(os.path.join(HERE, 'data', 'charts.json')))
CLUSTER = 'full-loop-demo'
MiB = 1048576
E = datetime(2026, 11, 5, 15, 33, 43, tzinfo=timezone.utc).timestamp()      # the original's "now"
S2 = E - 48 * 3600
H = 3600.0
# the original's facet lists for the clusters other than full-loop-demo
OTHER_CLUSTERS = {'demo': 89, 'production': 52}


# ------------------------------------------------------------------ Autonomous Infra queries
def parse(q):
    head = q.split('|')[0]
    flt = {k: v.strip('"') for k, v in re.findall(r'([a-z_]+):("[^"]*"|[^\s|]+)', head)}
    return flt, q


def match(r, flt):
    for k, v in flt.items():
        if k == 'cluster' and r['cluster'] != v: return False
        if k == 'status' and r['status'] != v: return False
        if k == 'namespace' and r['namespace'] != v: return False
        if k in ('workload', 'name') and r['name'] != v: return False
        if k == 'enabled' and str(r['activated']).lower() != v: return False
        if k == 'under_provisioned' and str(r['under_provisioned']).lower() != v: return False
        if k == 'env' and r['env'] != v: return False
        if k == 'kind' and r['kind'] != v: return False
    return True


def facet(rows, cat, status):
    vals = {}
    for r in rows:
        if cat == 'workload': k = r['name']
        elif cat == 'namespace': k = r['namespace']
        elif cat == 'cluster': k = r['cluster']
        elif cat == 'enabled': k = 'true' if r['activated'] else 'false'
        elif cat == 'learning': k = 'false'
        elif cat == 'bounded_by': k = 'not_bounded'
        else: continue
        vals[k] = vals.get(k, 0) + 1
    if cat == 'cluster' and status != 'optimized':
        vals.update(OTHER_CLUSTERS)
    return vals


def autoinfra(q, data):
    if CLUSTER not in q and 'cake-api' not in q:
        return None
    flt, _ = parse(q)
    rows = [r for r in ROWS if match(r, flt)]
    status = flt.get('status')
    m = re.search(r'stats by \((\w+)\) (.+)', q)
    if 'facet_options' in q:
        cats = re.search(r'facet_options \(([^)]*)\)', q).group(1).replace(' ', '').split(',')
        base = [r for r in ROWS if match(r, {k: v for k, v in flt.items() if k != 'cluster'})]
        return {'data': [{'category': c, 'isEstimated': False, 'values': facet(base if c == 'cluster' else rows, c, status)}
                         for c in cats], 'valueFieldHints': []}
    if m:
        by, aggs = m.group(1), m.group(2)
        groups = {}
        for r in rows:
            key = {'status': r['status'], 'enabled': r['activated']}.get(by, r.get(by))
            groups.setdefault(key, []).append(r)
        out = []
        names = re.findall(r'(count|sum)\(([\w]*)\)\s+(\w+)', aggs)
        for key, g in groups.items():
            row = {by: key}
            for fn, field, alias in names:
                row[alias] = len(g) if fn == 'count' else round(sum(x[field] for x in g), 4)
            out.append(row)
        return {'data': out, 'valueFieldHints': [a for _, _, a in names]}
    # row lists
    rows = sorted(rows, key=lambda r: (r['est_monthly_impact_usd'], r['namespace'], r['name']))
    mo = re.search(r'offset (\d+)', q); ml = re.search(r'limit (\d+)', q)
    off = int(mo.group(1)) if mo else 0
    lim = int(ml.group(1)) if ml else len(rows)
    return {'data': rows[off:off + lim], 'valueFieldHints': []}


# ------------------------------------------------------------------ charts
def steps_at(t, steps):
    v = steps[0][1]
    for t0, val in steps:
        if t >= t0: v = val
    return v


PSA_REQ = [(0, 537), (S2 + 21.27 * H, 476), (S2 + 45.78 * H, 444)]
PSA_DES = [(0, 529), (S2 + 8.45 * H, 525), (S2 + 16.46 * H, 522), (S2 + 21.27 * H, 476), (S2 + 27.4 * H, 459), (S2 + 45.78 * H, 444)]
PS_REQ = [(0, 2000), (S2 + 44.9 * H, 470), (E - 0.7 * H, 433)]
PS_DES = [(0, 1080), (S2 + 18.72 * H, 970), (S2 + 21.26 * H, 810), (S2 + 24.0 * H, 680), (S2 + 27.0 * H, 660),
          (S2 + 29.52 * H, 540), (S2 + 41.9 * H, 470), (E - 0.7 * H, 433)]
PSA_MEM_REQ = [(0, 150 * MiB)]
PSA_MEM_DES = [(0, 150 * MiB)]
PS_MEM_REQ = [(0, 1024 * MiB), (S2 + 44.9 * H, 155 * MiB)]
PS_MEM_DES = [(0, 155 * MiB)]
# exact values the original's tooltips showed
PINS = {('ps', 'Max'): [(datetime(2026, 11, 4, 4, 0, tzinfo=timezone.utc).timestamp(), 190.0),
                       (datetime(2026, 11, 4, 18, 0, tzinfo=timezone.utc).timestamp(), 280.0)]}


PIN_W = 70 * 60.0
PIN_RATIO = {'Max': 1.0, 'P90': 0.93, 'Avg': 0.85, 'Min': 0.76}


def view_for(ns, span):
    if ns == 'party-shop-auto':
        return 'psa12h' if span <= 13 * H else 'psa2d'
    return 'ps1d' if span <= 25 * H else 'ps2d'


def sample(arr, start, end, t):
    n = len(arr)
    f = (t - start) / (end - start) * (n - 1)
    if f <= 0: return arr[0]
    if f >= n - 1: return arr[-1]
    i = int(f); w = f - i
    return arr[i] * (1 - w) + arr[i + 1] * w


def usage_at(view, series, t):
    v = CH['usage'][view]
    a = v['usage'][series]
    val = sample(a, v['start'], v['end'], t)
    # outliers from dashed lines in the source: keep within 1.35x of the Avg line
    avg = sample(v['usage']['Avg'], v['start'], v['end'], t)
    if series != 'Min':
        val = min(val, max(avg * 1.35, avg + 40))
    return val


def grid(b):
    start = datetime.fromisoformat(b['start'].replace('Z', '+00:00')).timestamp()
    end = datetime.fromisoformat(b['end'].replace('Z', '+00:00')).timestamp()
    st = b.get('step', '5m'); mult = {'s': 1, 'm': 60, 'h': 3600}[st[-1]]
    step = int(st[:-1]) * mult
    t = math.ceil(start / step) * step
    ts = []
    while t <= end + 1:
        ts.append(int(t)); t += step
    return start, end, ts


CH3 = json.load(open(os.path.join(HERE, 'data', 'charts3.json')))
# tooltip pins: (view, panel, series, epoch, value) -- the values the original's tooltips read
def _loc(d, hh, mm):
    return datetime(2026, 11, d, hh, mm, tzinfo=timezone(timedelta(hours=2))).timestamp()


# values the original's chart tooltips read out (series, time, value); the traced lines pass exactly through them
PINS3 = [
    ('psa2d', 'cpu', 'Min', _loc(5, 8, 10), 169.8),
    ('psa2d', 'cpu', 'Min', _loc(4, 18, 50), 326.1),
    ('psa2d', 'cpu', 'Max', _loc(5, 1, 0), 231.2),
    ('psa2d', 'cpu', 'Min', _loc(4, 19, 10), 328.0),
    ('ps2d', 'cpu', 'Max', _loc(4, 6, 40), 200.0),
    ('ps2d', 'cpu', 'Max', _loc(4, 6, 0), 190.0),
    ('ps2d', 'cpu', 'Max', _loc(4, 5, 50), 160.0),
    ('ps2d', 'cpu', 'Max', _loc(4, 5, 40), 150.0),
    ('ps2d', 'cpu', 'Max', _loc(4, 5, 30), 150.0),
    ('ps1d', 'cpu', 'Min', _loc(4, 20, 5), 280.0),
    ('ps1d', 'cpu', 'Avg', _loc(4, 19, 50), 380.0),
    ('ps1d', 'cpu', 'Max', _loc(4, 19, 25), 510.0),
]


def sval(d, t):
    k = d['kind']
    if k == 'const': return d['v']
    if k == 'steps':
        val = d['v'][0][1]
        for tt, x in d['v']:
            if t >= tt: val = x
            else: break
        return val
    if k == 'pts':
        P = d['v']
        if t <= P[0][0]: return P[0][1]
        if t >= P[-1][0]: return P[-1][1]
        lo, hi = 0, len(P) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if P[mid][0] <= t: lo = mid
            else: hi = mid
        a, b = P[lo], P[hi]; w = (t - a[0]) / (b[0] - a[0])
        return a[1] * (1 - w) + b[1] * w
    f = (t - d['t0']) / d['dt']
    def lerp(a):
        n = len(a)
        if f <= 0: return a[0]
        if f >= n - 1: return a[-1]
        i = int(f); w = f - i
        return a[i] * (1 - w) + a[i + 1] * w
    if k == 'col': return lerp(d['v'])
    if k == 'alt':
        for tc, pv in d.get('spikes', []):
            g = tc - (tc % 600)          # the two 10-minute points either side of the traced peak
            if abs(t - g) < 1 or abs(t - g - 600) < 1: return pv
        hi = ((int(round(t)) - d['hi_at']) % d['period']) == 0
        return lerp(d['hi'] if hi else d['lo'])


def ordered(view, panel, data, ts):
    """all series at ts, pins applied, and Max >= P90 >= Avg >= Min kept at every point"""
    vals = {name: [float(sval(d, t)) for t in ts] for name, d in data.items()}
    for pv, pp, pn, pt, pval in PINS3:
        if pv == view and pp == panel:
            for i, t in enumerate(ts):
                if abs(t - pt) < 1: vals[pn][i] = pval
    if all(k in vals for k in ('Max', 'P90', 'Avg', 'Min')):
        for i in range(len(ts)):
            mx, p9, av, mn = vals['Max'][i], vals['P90'][i], vals['Avg'][i], vals['Min'][i]
            pinned = [pn for pv, pp, pn, pt, pval in PINS3 if pv == view and pp == panel and abs(ts[i] - pt) < 1]
            if 'Min' in pinned: av = max(av, mn); p9 = max(p9, av); mx = max(mx, p9)
            elif 'Max' in pinned: p9 = min(p9, mx); av = min(av, p9); mn = min(mn, av)
            elif 'Avg' in pinned: p9 = max(p9, av); mx = max(mx, p9); mn = min(mn, av)
            else:
                mn = min(mn, av); p9 = max(p9, av); mx = max(mx, p9)
            vals['Max'][i], vals['P90'][i], vals['Avg'][i], vals['Min'][i] = mx, p9, av, mn
    return vals


def view3(ns, span):
    if ns == 'party-shop-auto':
        return 'psa12h' if span < 20 * H else 'psa2d'
    return 'ps1d' if span < 30 * H else 'ps2d'


def chart(b):
    q = b.get('promql', '')
    mns = re.search(r'namespace=\\?"([\w-]+)\\?"', q)
    ns = mns.group(1) if mns else None
    if ns not in ('party-shop-auto', 'party-shop'):
        return None
    if 'cake-api' not in q and 'node_stat' not in q and 'pressure_stat' not in q:
        return None
    start, end, ts = grid(b)
    view = view3(ns, end - start)
    out = []
    if 'auto_infra_series' in q:
        panel = 'cpu' if 'cpu_request' in q else 'mem'
        data = CH3[view][panel]
        # the server's own order (its palette follows the order): Avg, Desired request, Max, P90, Request, Min
        vals = ordered(view, panel, data, ts)
        for name in ('Avg', 'Desired request', 'Max', 'P90', 'Request', 'Min'):
            out.append({'metric': {'auto_infra_series': name}, 'velocity': [[t, repr(round(float(v), 4))] for t, v in zip(ts, vals[name])]})
        return {'velocities': out, 'promql': q}
    if 'node_stat' in q:
        panel = 'node' if 'node_rt_m_cpu' in q else 'nmem'
        vals = ordered(view, panel, CH3[view][panel], ts)
        for name in ('Avg', 'Max', 'P90', 'Min'):   # same order as the usage panel, so the palette lines up
            out.append({'metric': {'node_stat': name}, 'velocity': [[t, repr(round(min(100.0, float(v)), 3))] for t, v in zip(ts, vals[name])]})
        return {'velocities': out, 'promql': q}
    if 'pressure_stat' in q:
        for s in ('Max', 'P90'):
            out.append({'metric': {'pressure_stat': s}, 'velocity': [[t, '0'] for t in ts]})
        return {'velocities': out, 'promql': q}
    return None


def patch(url, body, data, job):
    if job.get('no_patch'):
        return None
    try:
        b = json.loads(body) if body else {}
    except ValueError:
        b = {}
    if '/api/autoinfra/' in url:
        return autoinfra(b.get('query', ''), data)
    if '/api/metrics/query-range' in url:
        return chart(b)
    return None
