"""Cursor paths for "50 Millicores Away From an SLA Breach" (re-record of "SLA Breach to Steady State", Dec 2026).

Times are on the OLD video's clock (its voice is kept whole). Positions are CSS px in the 1664x936 viewport, measured
with probes (mkfind.py, measure.js). The page clock runs on Nov 5 2026 (patches.py); each take's fake time continues
the previous one: 17:28:18 at old 5.4 s.

    python3 build_paths.py      -> paths/A.json ... paths/G.json and takes.json
Takes (old clock): A 5.4 monitors list -> drawer -> Issues 12h -> open the issue; B issue drawer -> drag over the
morning spike; C zoomed issue -> open the trace; D span drawer -> Raw -> Context (scrolls) -> Go to workload;
E workload page -> Auto Infra -> 6h -> drag over the afternoon dip; F 14:00-15:00 -> enable dialog (Cancel) ->
party-shop-auto; G party-shop-auto.
"""
import json, os, sys
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths
from paths import Path, go, click

paths.VH = 936.0
TZ = timezone(timedelta(hours=2))
T0_FAKE = datetime(2026, 11, 5, 17, 28, 18, tzinfo=TZ)
LAG = 0.5


def fake(t_old):
    return T0_FAKE + timedelta(seconds=t_old - 5.4)


def loc(hh, mm, ss=0):
    return datetime(2026, 11, 5, hh, mm, ss, tzinfo=TZ).timestamp()


def xt(rect, start, end, ts):
    x0, y0, w, h = rect
    return x0 + (ts - start) / (end - start) * w


def yv(rect, vmax, v):
    x0, y0, w, h = rect
    return y0 + h - v / vmax * h


def drag(P, t_down, t_up, x1, y1, hold=0.08):
    """press at the current point, travel to (x1, y1), release (Drag in the skill: press, beat, travel, beat, release)"""
    P.hold(t_down + hold)
    P.move(t_down + hold, t_up - hold, x1, y1)
    P.hold(t_up)
    P.presses.append([round(t_down - P.t0, 4), round(t_up - P.t0, 4)])


def lin(P, t, x, y):
    P.at(t, x, y, 'lin')


BASE = 'https://app.groundcover.com'
Q = 'backendId=groundcover&tenantUUID=93b46a65-bbef-4500-8c8a-43614041a7c3'
POST = os.path.join(HERE, 'post')
URL = {
    'A': BASE + '/monitors?' + Q + '&start=now-90m&end=now&filters=%255B%2522Party%2522%252C%2522Shop%2522%252C%2522%25C2%25B7%2522%252C%2522invite-worker%2522%252C%2522SLA%2522%252C%2522Breach%2522%255D',
    'B': open(os.path.join(POST, 'issue12_url.txt')).read().strip(),
    'C': open(os.path.join(POST, 'zoom_url.txt')).read().strip(),
    'D': open(os.path.join(POST, 'span_url.txt')).read().strip(),
    'E': open(os.path.join(POST, 'wl_url.txt')).read().strip(),
    'F': open(os.path.join(POST, 'wl_ai_1415.txt')).read().strip(),
    'G': open(os.path.join(POST, 'wl_auto_1415.txt')).read().strip(),
}
CUTS = {'A': (5.4, 31.1), 'B': (31.1, 46.8), 'C': (46.8, 53.55), 'D': (53.55, 108.25), 'E': (108.25, 135.05),
        'F': (135.05, 172.3), 'G': (172.3, 181.0)}


def take_a():
    P = Path(*CUTS['A'], (900, 420))
    go(P, 13.30, 808, 228); click(P, 13.55); P.load(13.66, 6)        # "We'll start in monitors" -> open the monitor
    go(P, 15.30, 357, 205)                                            # "tracks P95 response time"
    go(P, 16.90, 470, 205)                                            # "for Invite Worker"
    go(P, 19.30, 560, 205)                                            # "A service in our Party Shop demo"
    go(P, 21.20, 735, 205)                                            # "against a 200 ms SLA"
    go(P, 22.90, 552, 46)                                             # "It's normal right now"
    go(P, 24.30, 366, 117); click(P, 24.50); P.load(24.61, 4)         # Issues tab
    go(P, 25.70, 1150, 37); click(P, 25.85)                           # "widen the range" -> time picker
    P.type(26.10, '12h'); P.key(26.50, 'Enter'); P.load(26.52, 7)     # "to the last 12 hours"
    go(P, 27.45, 828, 315)                                            # "you can see it fired"
    go(P, 28.30, 1264, 315)                                           # "twice today"
    go(P, 29.70, 300, 500, shield=True)                               # "The issue has resolved"
    go(P, 30.70, 484, 476); click(P, 30.95)                           # "so let's open it"
    P.hold(CUTS['A'][1])
    return P


CH_B = (274, 213, 977, 190)


def take_b():
    t0, t1 = CUTS['B']
    end = fake(t0).timestamp() + LAG
    start = loc(5, 28)                                                # the 12 h axis starts on the minute
    x = lambda hh, mm: xt(CH_B, start, end, loc(hh, mm))
    P = Path(t0, t1, (484, 476))
    go(P, 32.60, x(10, 22), yv(CH_B, 2.8, 2.25), shield=True)         # "There are two spikes"
    go(P, 33.80, x(14, 22), yv(CH_B, 2.8, 2.25), shield=True)
    go(P, 35.10, 268, 382, shield=True)                               # "both well above the 0.2 second threshold"
    go(P, 36.40, 1592, 472, shield=True)                              # "The description explains the setup"
    go(P, 39.60, 1590, 522)                                           # "watches two copies of the same service"
    go(P, 42.60, 1488, 550)                                           # "only the copy without AI should ever fire"
    go(P, 45.80, x(10, 14), 330, shield=True)                         # "Let's zoom into the morning spike"
    drag(P, 45.90, 46.70, x(10, 31), 330)
    P.hold(t1)
    return P


CH_C = (274, 213, 977, 190)


def take_c():
    t0, t1 = CUTS['C']
    P = Path(t0, t1, P_END['B'])
    s, e = loc(10, 19), loc(10, 26, 37)
    go(P, 48.00, xt(CH_C, s, e, loc(10, 22)), yv(CH_C, 2.4, 2.13), shield=True)   # "P95 latency reached about two seconds"
    go(P, 50.90, 1160, 728, shield=True)                              # "Each trace in that window"
    lin(P, 52.20, 1160, 830)                                          # "took a second or more"
    go(P, 53.25, 400, 721); click(P, 53.42)                           # "I'll open one."
    P.hold(t1)
    return P


def take_d():
    t0, t1 = CUTS['D']
    P = Path(t0, t1, (400, 721))
    P.load(t0 + 0.02, 3)
    go(P, 54.60, 382, 92)                                             # "It's a GET request"
    go(P, 55.60, 300, 128)                                            # "from the guests' service"
    go(P, 57.10, 426, 92)                                             # "It returned a 200"
    go(P, 58.90, 586, 128)                                            # "but it took 1.1 seconds"
    go(P, 60.90, 575, 483)                                            # "Nothing in the request itself looks wrong"
    go(P, 62.90, 615, 167); click(P, 63.10); P.load(63.21, 3)         # "The raw span"
    go(P, 65.60, 660, 790)                                            # "ties this request to the exact pod"
    go(P, 67.20, 566, 848)                                            # "and container"
    go(P, 68.70, 916, 167); click(P, 68.90); P.load(69.01, 8)         # "The context tab"
    go(P, 72.40, 596, 380, shield=True)                               # "Throughput" (10:13, ~1.1K)
    go(P, 73.60, 732, 392, shield=True)                               # "dropped by about half" (10:21, ~500)
    go(P, 75.20, 1447, 375, shield=True)                              # "while P50"
    go(P, 76.20, 1447, 333, shield=True)                              # "and P95 latency climbed"
    go(P, 77.80, 733, 702, shield=True)                               # "Invite Worker's own CPU"
    go(P, 79.30, 1413, 708, shield=True)                              # "and memory look ordinary"
    go(P, 81.00, 933, 600, shield=True)                               # "nothing about the service changed"
    P.hold(82.30); P.scroll(82.30, 83.50, 520)                        # "what changed on its node?"
    go(P, 86.40, 677, 437, shield=True)                               # "the node CPU jumps to its full"
    P.hold(89.20); lin(P, 91.80, 818, 437)                            # "eight cores at about 10:17 ... 10 minutes"
    go(P, 92.90, 933, 600, shield=True)                               # "The noisy neighbor's view"
    P.hold(93.00); P.scroll(93.00, 94.00, 380)
    go(P, 96.60, 757.7, 440, shield=True)                             # "It's Pinata ... six of the node's eight CPUs"
    go(P, 106.90, 401, 121, shield=True); click(P, 107.10)            # "Let's check what Invite Worker requests"
    go(P, 107.90, 468, 280); click(P, 108.10)                         # Go to workload invite-worker
    P.hold(t1)
    return P


CPU = (295, 493, 615, 108)          # Auto Infra tab, CPU usage plot
NODE = (279, 770, 631, 108)         # Auto Infra tab, Node CPU utilization plot
PRES = (995, 493, 631, 108)         # CPU pressure
INFRA_CPU = (295, 298, 615, 108)    # Infrastructure tab, CPU usage plot


def take_e():
    t0, t1 = CUTS['E']
    P = Path(t0, t1, (468, 280))
    P.load(t0 + 0.02, 6)
    end = fake(t0).timestamp() + LAG; start = loc(16, 0)
    go(P, 109.50, 541.8, 468, shield=True); click(P, 109.70)          # "At P ninety five" -> P95 only
    go(P, 111.20, xt(INFRA_CPU, start, end, loc(17, 22, 30)), yv(INFRA_CPU, 800, 478.8), shield=True)  # "almost 480"
    go(P, 114.00, 456, 156, shield=True); click(P, 114.20); P.load(114.31, 6)   # "On the Auto Infra tab"
    go(P, 116.60, xt(CPU, start, end, loc(17, 5)), yv(CPU, 800, 50), shield=True)   # "the blue dashed line ... fifty"
    go(P, 120.20, xt(CPU, start, end, loc(17, 10)), yv(CPU, 800, 500), shield=True) # "about a tenth of what it uses"
    go(P, 122.30, xt(NODE, start, end, loc(17, 10)), yv(NODE, 100, 40), shield=True)  # "On a quiet node"
    go(P, 125.00, 1367, 26, shield=True); click(P, 125.20)            # "Under contention" -> time picker
    P.type(125.50, '6h'); P.key(125.85, 'Enter'); P.load(125.87, 7)
    end6 = fake(t0).timestamp() + LAG + (125.87 - t0); start6 = end6 - 6 * 3600
    start6 -= start6 % 120                                            # the 6 h axis starts on an even minute
    go(P, 129.00, xt(CPU, start6, end6, loc(16, 30)), yv(CPU, 800, 579), shield=True)   # "The purple line ... 579"
    go(P, 134.30, xt(CPU, start6, end6, loc(14, 0)), 560, shield=True)                 # "Here's the afternoon incident"
    drag(P, 134.40, 135.00, xt(CPU, start6, end6, loc(15, 0)), 560)
    P.hold(t1)
    return P


def take_f():
    t0, t1 = CUTS['F']
    P = Path(t0, t1, P_END['E'])
    P.load(t0 + 0.02, 6)
    s, e = loc(14, 0), loc(15, 0)
    go(P, 136.90, xt(NODE, s, e, loc(14, 22)), yv(NODE, 100, 100) + 2, shield=True)   # "While the node was at 100%"
    go(P, 138.90, xt(CPU, s, e, loc(14, 12)), yv(CPU, 800, 497.1), shield=True)       # "from about five hundred"
    go(P, 141.40, xt(CPU, s, e, loc(14, 22, 15)), yv(CPU, 800, 137.4), shield=True)   # "to under one hundred fifty"
    go(P, 144.20, xt(PRES, s, e, loc(14, 22)), yv(PRES, 100, 46.75), shield=True)     # "it was waiting for it"
    go(P, 147.60, 1581, 80, shield=True); click(P, 147.80); P.load(147.91, 3)          # "Before you enable" -> switch
    go(P, 149.20, 1022, 372)                                          # "it shows exactly what will change"
    go(P, 152.30, 792, 404)                                           # "CPU request goes from 50 to 579"
    go(P, 156.60, 842, 433)                                           # "memory request goes from 128 down to about 89"
    go(P, 161.90, 840, 460)                                           # "This workload will cost more"
    go(P, 163.20, 794, 506)                                           # impact
    go(P, 168.60, 852, 545)                                           # "Changes roll out gradually ... turn it off"
    go(P, 169.90, 1007, 598); click(P, 170.05)                        # Cancel (never Enable)
    go(P, 171.25, 379, 80, shield=True); click(P, 171.38)             # namespace (shielded: no pressure read-out as the dialog closes)
    go(P, 172.06, 401, 193); click(P, 172.16)                         # party-shop-auto
    P.hold(t1)
    return P


def take_g():
    t0, t1 = CUTS['G']
    P = Path(t0, t1, (401, 193))
    P.load(t0 + 0.02, 6)
    s, e = loc(14, 0), loc(15, 0)
    go(P, 173.90, 1585, 88, shield=True)                              # "the copy with AI turned on"
    go(P, 177.00, xt(NODE, s, e, loc(14, 22)), yv(NODE, 100, 100) + 2, shield=True)   # "During the same node spike"
    go(P, 178.30, xt(CPU, s, e, loc(14, 22)), yv(CPU, 800, 520), shield=True)         # "its CPU usage held steady"
    lin(P, 179.70, xt(CPU, s, e, loc(14, 26)), yv(CPU, 800, 520))
    P.hold(t1)
    return P


P_END = {}
if __name__ == '__main__':
    os.makedirs(os.path.join(HERE, 'paths'), exist_ok=True)
    takes = {}
    for name, fn in (('A', take_a), ('B', take_b), ('C', take_c), ('D', take_d), ('E', take_e), ('F', take_f),
                     ('G', take_g)):
        P = fn(); P_END[name] = P.keys[-1][1:3]
        out = P.sample()
        json.dump(out, open(os.path.join(HERE, 'paths', name + '.json'), 'w'))
        t0 = CUTS[name][0]
        takes[name] = {'url': URL[name], 'fake_time': fake(t0).isoformat(timespec='milliseconds'),
                       'viewport': [1664, 936], 'path': 'paths/%s.json' % name, 'init': 'post/demo_name.js'}
        print(name, 'frames', len(out['steps']), 'presses:', [round(a + P.t0, 2) for a, b in out['presses']],
              'end', [round(v, 1) for v in P_END[name]])
    json.dump(takes, open(os.path.join(HERE, 'takes.json'), 'w'), indent=1)
