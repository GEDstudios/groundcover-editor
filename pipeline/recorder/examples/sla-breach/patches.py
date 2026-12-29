import os
"""Response rewriting for "50 Millicores Away From an SLA Breach" (recording browser only; nothing in the tenant changes).

The old video was recorded on Nov 5 2026 (~17:28 Asia/Jerusalem). That data is past the tenant's retention, but the
same Party Shop scenario still runs every 4 hours. So the page runs on a Nov 5 clock (job fake_time), every request is
shifted forward by SHIFT to query the same hours on Dec 20 2026, and every time in the live window that comes back is
shifted back by SHIFT, so the page shows Nov 5 throughout. Both dates are UTC+02:00 in Asia/Jerusalem, so wall-clock
hours match exactly.

Then FIXES rewrite what still differs from the old video (see fixes()).
"""
import json, re
from datetime import datetime, timezone, timedelta

SHIFT = 45 * 86400                                    # Nov 5 -> Dec 20
OLD_LO = datetime(2026, 10, 25, tzinfo=timezone.utc).timestamp()   # page-side (old) window
OLD_HI = datetime(2026, 11, 8, tzinfo=timezone.utc).timestamp()
NEW_LO, NEW_HI = OLD_LO + SHIFT, OLD_HI + SHIFT        # tenant-side (live) window

ISO = re.compile(r'(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}:\d{2})(\.\d+)?(Z|[+-]\d{2}:\d{2})')
NUM = re.compile(r'(?<![\w.])(1\d{9})(\d{3}|\d{6}|\d{9})?(?![\w.])')    # epoch s, ms, us or ns


def _iso_shift(m, d, lo, hi):
    frac, tz = m.group(3) or '', m.group(4)
    t = datetime.fromisoformat(m.group(1) + 'T' + m.group(2) + (tz if tz != 'Z' else '+00:00'))
    ts = t.timestamp()
    if not (lo <= ts < hi):
        return m.group(0)
    t2 = t + timedelta(seconds=d)
    if tz == 'Z':
        return t2.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S') + frac + 'Z'
    return t2.strftime('%Y-%m-%dT%H:%M:%S') + frac + tz


def _num_shift(m, d, lo, hi):
    s, rest = int(m.group(1)), m.group(2) or ''
    if not (lo <= s < hi):
        return m.group(0)
    return str(s + d) + rest


def shift_text(text, d, lo, hi):
    text = ISO.sub(lambda m: _iso_shift(m, d, lo, hi), text)
    return NUM.sub(lambda m: _num_shift(m, d, lo, hi), text)


# the span the old video opens: its ids are shown; the live span in its place answers for it
SPAN_OLD = {'traceId': '26a06d79e4970ac90107c8c793743b55', 'spanId': '096460fd3b2f4a5e',
            'time': '2026-11-05T08:26:37.222256173Z', 'latency': 1.076644736,
            'body': '{"service": "invite-worker", "token": "c64c3f0ec5ccf013", "elapsed_ms": 973.4}'}
_IDS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ids.json')
IDS = json.load(open(_IDS_FILE)) if os.path.exists(_IDS_FILE) else {}   # old id -> live id, filled when the trace table is patched (kept on disk, so a take can open the span drawer from its URL)


def _ids_to_live(t):
    for o, l in IDS.items(): t = t.replace(o, l)
    return t


def _ids_to_old(t):
    for o, l in IDS.items(): t = t.replace(l, o)
    return t


def request(url, body, job):
    if '/api/' not in url:
        return None
    if '/k8s/context/events' in url and job.get('events_unshifted'):
        return None
    if '%3A' in url:      # times in a query string are URL-encoded
        u2 = re.sub(r'\d{4}-\d{2}-\d{2}T\d{2}%3A\d{2}%3A\d{2}(\.\d+)?Z', lambda m: shift_text(
            m.group(0).replace('%3A', ':'), SHIFT, OLD_LO, OLD_HI).replace(':', '%3A'), url)
        u2 = _ids_to_live(shift_text(u2, SHIFT, OLD_LO, OLD_HI))
    else:
        u2 = _ids_to_live(shift_text(url, SHIFT, OLD_LO, OLD_HI))
    b2 = _ids_to_live(shift_text(body, SHIFT, OLD_LO, OLD_HI)) if body else None
    if u2 == url and (b2 is None or b2 == body):
        return None
    return u2, b2


def patch(url, body, data, job):
    return None                      # everything goes through patch_text


def patch_text(url, body, text, job):
    if not text or '/api/' not in url:
        return None
    t = shift_text(text, -SHIFT, NEW_LO, NEW_HI)
    return fixes(url, body, t, job)


# ------------------------------------------------------------------ differences from the old video
L = lambda hh, mm, ss=0: datetime(2026, 11, 5, hh, mm, ss, tzinfo=timezone(timedelta(hours=2))).timestamp()
MON = '2bb084b7-e27f-42f9-ab42-d2f1417d5c51'
# Dec 20 has an incident every 4 hours, so a 12 h window shows three; the old video's Nov 5 had two (10:15, 14:15).
# The 06:15 one is flattened: each point in KILL takes the value of the point one hour earlier.
KILL = (L(6, 0), L(6, 50))
ISO_UTC = lambda ts: datetime.fromtimestamp(ts, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _flatten(series):
    """series: [[ts, value], ...] (ts in s or ms)"""
    if not series or not isinstance(series, list): return False
    try:
        pts = [(float(p[0]), p) for p in series if isinstance(p, list) and len(p) == 2]
    except (TypeError, ValueError):
        return False
    if len(pts) != len(series): return False
    ms = pts and pts[0][0] > 1e11
    by = {round(t / (1000 if ms else 1)): p for t, p in pts}
    hit = False
    for t, p in pts:
        ts = t / (1000 if ms else 1)
        if KILL[0] <= ts < KILL[1]:
            cands = [by.get(round(ts - 3600)), by.get(round(ts + 3600))]
            cands = [c for c in cands if c is not None]
            vals = [c[1] for c in cands if c[1] is not None]
            if vals: p[1] = vals[0]
            elif cands: p[1] = None
            elif p[1] is not None: p[1] = '0' if isinstance(p[1], str) else 0
            hit = True
    return hit


def _walk(o):
    hit = False
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ('velocity', 'thresholdInputVelocity', 'values', 'value', 'data') and isinstance(v, list) and _flatten(v):
                hit = True
            else:
                hit = _walk(v) or hit
    elif isinstance(o, list):
        for v in o:
            hit = _walk(v) or hit
    return hit


# the old video's zoomed spike: p95 per minute, 10:19-10:25, read off its frames (y = 2 at 154 px above 0)
P95_OLD = {L(10, 19): 1.95, L(10, 20): 1.87, L(10, 21): 1.83, L(10, 22): 2.13, L(10, 23): 1.84, L(10, 24): 2.18,
           L(10, 25): 2.03}
# the old video's trace table (newest first) when zoomed to 10:19-10:26
TRACES_OLD = [('08:26:37.222', 1.076644736), ('08:26:37.221', 0.865), ('08:26:37.176', 1.2), ('08:26:37.105', 1.6),
              ('08:26:36.966', 1.2), ('08:26:36.879', 1.0), ('08:26:36.852', 1.1)]


def _p95_points(data):
    hit = False
    for ser in data if isinstance(data, list) else data.get('data') or []:
        if not isinstance(ser, dict): continue
        m = ser.get('metric') or {}
        if m.get('namespace') == 'party-shop-auto': continue
        if m.get('metric_name') not in (None, 'value') or m.get('state') not in (None, 'Alerting', 'Pending'): continue
        for p in ser.get('velocity') or []:
            v = P95_OLD.get(int(float(p[0])))
            if v is not None and p[1] is not None:
                p[1] = str(v) if isinstance(p[1], str) else v; hit = True
    return hit


def _sse_traces(text):
    out = []
    for line in text.split('\n'):
        if line.startswith('data:') and '"traces"' in line:
            d = json.loads(line[5:])
            tr = d.get('traces') or []
            if tr and tr[0].get('workload') == 'invite-worker' and tr[0].get('time', '').startswith('2026-11-05T08:26:37'):
                if tr[0]['traceId'] != SPAN_OLD['traceId']:   # already mapped back when IDS is known
                    IDS[SPAN_OLD['traceId']] = tr[0]['traceId']; IDS[SPAN_OLD['spanId']] = tr[0]['spanId']
                    json.dump(IDS, open(_IDS_FILE, 'w'))
                for t, (hms, lat) in zip(tr, TRACES_OLD):
                    t['time'] = '2026-11-05T' + hms + '000000Z'; t['latency'] = lat
                tr[0]['time'] = SPAN_OLD['time']
                tr[0]['traceId'] = SPAN_OLD['traceId']; tr[0]['spanId'] = SPAN_OLD['spanId']
                line = 'data:' + json.dumps(d)
        out.append(line)
    return '\n'.join(out)


def _span(d):
    if not isinstance(d, dict): return
    for k, v in list(d.items()):
        if isinstance(v, dict): _span(v)
    if d.get('spanId') == SPAN_OLD['spanId'] or d.get('span_id') == SPAN_OLD['spanId']:
        for k in ('time', '_time'):
            if k in d: d[k] = SPAN_OLD['time']
        for k in ('latency', 'duration_seconds'):
            if k in d: d[k] = SPAN_OLD['latency']
        r = d.get('response')
        if isinstance(r, dict) and 'body' in r:
            r['body'] = SPAN_OLD['body']; r['bodySizeBytes'] = len(SPAN_OLD['body'])


POD = 'invite-worker-765d74fd75-qpljx'
POD_START = L(10, 13)          # the pod started Nov 5 10:12:39: the old video's container charts begin there
REQ_SCALE = 16.099 / 15.617    # the old Context tab read "Requests (~16.099/s)"


def _cut_before(o, t0):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == 'velocity' and isinstance(v, list):
                o[k] = [p for p in v if not (isinstance(p, list) and p and isinstance(p[0], (int, float)) and p[0] < t0)]
            else:
                _cut_before(v, t0)
    elif isinstance(o, list):
        for v in o: _cut_before(v, t0)


def _scale(o, f):
    for ser in o if isinstance(o, list) else []:
        for p in ser.get('velocity') or []:
            if p[1] is not None: p[1] = str(round(float(p[1]) * f))


# Nov 5 10:12: the rollout that started the pod the old video shows. The tenant no longer keeps these events
# (retention), so they are written back from the old video's Context tab (its first five rows, word for word).
def _ev(ts, inst, kind, reason, msg, n):
    return {'uid': '9%018d' % n, 'normalized_uid': '6f1c2a%02d-5b7e-4c1d-9a3f-0e8b7d6c5a4%d' % (n, n % 10),
            'timestamp': ts, 'object_uid': '3d0f6c2e-8a41-4b7e-9c55-1e2d3f4a5b%02d' % n, 'namespace': 'party-shop',
            'instance': inst, 'object_kind': kind, 'type': 'Normal', 'reason': reason, 'message': msg, 'exitCode': '',
            'createdTimestamp': ts.replace('.000', ''), 'workload': 'invite-worker', 'env': 'prod',
            'cluster': 'full-loop-demo', 'raw': json.dumps({'reason': reason, 'message': msg, 'type': 'Normal',
            'involvedObject': {'kind': kind, 'namespace': 'party-shop', 'name': inst}})}


OLD_PODQ = 'invite-worker-845fcff75b'
ROLLOUT = [
    ('2026-11-05T08:12:40Z', 'invite-worker', 'Deployment', 'ScalingReplicaSet', 'Scaled down replica set %s from 1 to 0' % OLD_PODQ),
    ('2026-11-05T08:12:40Z', OLD_PODQ + '-mn49g', 'Pod', 'Killing', 'Stopping container invite-worker'),
    ('2026-11-05T08:12:40Z', OLD_PODQ, 'ReplicaSet', 'SuccessfulDelete', 'Deleted pod: %s-mn49g' % OLD_PODQ),
    ('2026-11-05T08:12:39Z', POD, 'Pod', 'Created', 'Container created'),
    ('2026-11-05T08:12:39Z', POD, 'Pod', 'Pulled', 'Container image "python:3.12-slim" already present on machine and can be accessed by the pod'),
    ('2026-11-05T08:12:39Z', POD, 'Pod', 'Started', 'Container started'),
    ('2026-11-05T08:12:38Z', POD, 'Pod', 'Scheduled', 'Successfully assigned party-shop/%s to ip-192-168-77-121.ec2.internal' % POD),
    ('2026-11-05T08:12:38Z', 'invite-worker-765d74fd75', 'ReplicaSet', 'SuccessfulCreate', 'Created pod: ' + POD),
    ('2026-11-05T08:12:38Z', 'invite-worker', 'Deployment', 'ScalingReplicaSet', 'Scaled up replica set invite-worker-765d74fd75 from 0 to 1'),
]


def _rollout_events(body, data):
    try:
        q = json.loads(body)
        lo = datetime.fromisoformat(q['start'].replace('Z', '+00:00')).timestamp()
        hi = datetime.fromisoformat(q['end'].replace('Z', '+00:00')).timestamp()
    except Exception:
        return False
    ev = [_ev(*r, n=i + 1) for i, r in enumerate(ROLLOUT)
          if lo <= datetime.fromisoformat(r[0].replace('Z', '+00:00')).timestamp() <= hi]
    if not ev or not isinstance(data.get('events'), list):
        return False
    data['events'] = ev + [e for e in data['events'] if e.get('timestamp', '') < ev[-1]['timestamp']]
    return True


# Auto Infra's recommendation for invite-worker as the old video showed it: 579 mCPU, 88.84 MiB, $1.52, +$11.85
# (the costs per mCPU and per byte are the live ones, so the parts still add up)
MIB = 1048576
AI_OLD = {'party-shop': dict(cpu=579, mem=int(round(88.84 * MIB)), cost=1.52),
          'party-shop-auto': dict(cpu=579, mem=int(round(89.6 * MIB)), cost=13.38)}


def _autoinfra(d):
    hit = False
    for row in d.get('data') or []:
        o = AI_OLD.get(row.get('namespace'))
        if row.get('name') != 'invite-worker' or not o or 'desired_cpu_millicores' not in row: continue
        dc, dm = row['impact_cpu_millicores'], row['impact_memory_bytes']
        k_cpu = row['est_monthly_impact_cpu_usd'] / dc if dc else 0.02263
        k_mem = row['est_monthly_impact_memory_usd'] / dm if dm else 2.9234e-9
        oc, om = row['original_cpu_millicores'], row['original_memory_bytes']
        row['desired_cpu_millicores'], row['desired_memory_bytes'] = o['cpu'], o['mem']
        row['impact_cpu_millicores'], row['impact_memory_bytes'] = o['cpu'] - oc, o['mem'] - om
        row['est_monthly_impact_cpu_usd'] = k_cpu * (o['cpu'] - oc)
        row['est_monthly_impact_memory_usd'] = k_mem * (o['mem'] - om)
        row['est_monthly_impact_usd'] = row['est_monthly_impact_cpu_usd'] + row['est_monthly_impact_memory_usd']
        if row.get('activated'):
            row['est_monthly_cost_usd'] = o['cost']
        else:
            row['est_monthly_cost_usd'] = row['est_monthly_original_cost_usd'] = o['cost']
        hit = True
    return hit


def _ai_lines(b, d):
    """the Auto Infra tab's request lines for invite-worker: Desired request at the old recommendation (579 mCPU,
    88.84 / 89.6 MiB); in party-shop-auto, where it was applied, the Request line too"""
    try:
        q = json.loads(b).get('promql', '')
    except ValueError:
        return False
    m = re.search(r'namespace="([^"]+)"', q)
    o = AI_OLD.get(m.group(1)) if m else None
    if not o or 'workload="invite-worker"' not in q: return False
    v = o['cpu'] if 'cpu_request' in q else o['mem']
    hit = False
    for s in d.get('velocities') or []:
        name = (s.get('metric') or {}).get('auto_infra_series')
        if name == 'Desired request' or (name == 'Request' and m.group(1) == 'party-shop-auto'):
            s['velocity'] = [[p[0], str(v)] for p in s['velocity']]; hit = True
    return hit


def fixes(url, body, text, job):
    text = _ids_to_old(text)
    b = body or ''
    if url.split('?')[0].endswith('/api/rbac/member'):
        # the old video's account could open the enable dialog; this one is view-only for Auto Infra. Display only:
        # the server still refuses, and the recorder blocks every write call anyway.
        try:
            d = json.loads(text); d.setdefault('FeaturePermissions', {})['autonomous_infra'] = 'edit'
            return json.dumps(d)
        except ValueError:
            pass
    if '/autoinfra/' in url and 'invite-worker' in text:
        try:
            d = json.loads(text)
            if _autoinfra(d): text = json.dumps(d)
        except ValueError:
            pass
    if '/metrics/query-range' in url and 'auto_infra_series' in b and 'invite-worker' in b:
        try:
            d = json.loads(text)
            if _ai_lines(b, d): text = json.dumps(d)
        except ValueError:
            pass
    if ('/k8s/context/events' in url or '/k8s/v2/events-over-time' in url) and 'invite-worker' in b:
        try:
            d = json.loads(text)
            if _rollout_events(b, d): text = json.dumps(d)
        except ValueError:
            pass
    if POD in b and ('/metrics/query-range' in url or '/pod/container/usage' in url) and 'container' in b:
        try:
            d = json.loads(text); _cut_before(d, POD_START); text = json.dumps(d)
        except ValueError:
            pass
    if 'sum(total_counter) Requests' in b and 'server:invite-worker' in b and 'server_namespace:party-shop ' in b + ' ':
        try:
            d = json.loads(text); _scale(d, REQ_SCALE); text = json.dumps(d)
        except ValueError:
            pass
    if SPAN_OLD['spanId'] in text and not text.startswith('event:'):
        try:
            d = json.loads(text); _span(d); text = json.dumps(d)
        except ValueError:
            pass
    if text.startswith('event:'):
        return _sse_traces(text) if 'invite-worker' in (body or '') else text
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if 'invite-worker' in (body or '') and 'quantile(0.95' in (body or '') or 'fingerprint:a229b2d31796b429' in (body or ''):
        _p95_points(data)
        text = json.dumps(data)
    changed = _walk(data)
    now = datetime.fromisoformat(job['fake_time']).timestamp() if job.get('fake_time') else None

    def mon(m):
        nonlocal changed
        if not isinstance(m, dict) or m.get('uuid', m.get('monitorId')) != MON: return
        # the old video's monitor had never been edited: no "Last updated"
        if m.get('updatedAt'): m['updatedAt'] = m.get('createdAt'); changed = True
        if 'lastResolved' in m:                  # the issue resolved after the 14:15 incident
            m['lastResolved'] = m['lastStateStart'] = ISO_UTC(L(14, 29, 50)); changed = True
        if now and m.get('lastEvaluationTimestamp'):
            m['lastEvaluationTimestamp'] = ISO_UTC(now - 40); changed = True

    if isinstance(data, dict):
        for r in data.get('results') or []: mon(r)
        for r in (data.get('monitors') or {}).values(): mon(r)
        mon(data)
    # no notifications were sent on Nov 5 (the old drawer and issue page show none)
    if 'workload:dispatch-center' in (body or '') and '*send*' in (body or ''):
        data = {'data': [{'count_all_result': 0}], 'valueFieldHints': ['count_all_result']} if 'count()' in body \
            else {'data': [], 'valueFieldHints': []}
        changed = True
    return json.dumps(data) if changed else text
