"""Cursor paths for "Right-Sized by Default" (Dec 2026, delivered version): the worked example of a narration-timed
re-record. Every click, hover and chart read-out lands on the words it illustrates.

Times are on the ORIGINAL video's clock (the old voice), with the cut line ", and eight of them are under-provisioned"
(old 22.90-25.04) removed: every beat after it is 2.14 s earlier. Positions are CSS px in the 1840x1035 viewport,
measured on the live page with measure.js probes. The data on screen is the original video's (patches.py, content.js,
data/); chart read-outs are points on those lines, chosen to show what the narration says.

    python3 build_paths.py OUT_DIR      -> OUT_DIR/A.json, B.json, C.json (copy into the recorder's paths/)
Takes: A old 5.4-33.31 (Autonomous Infrastructure), B 33.31-54.46 (cake-api / party-shop-auto),
C 54.46-78.46 (cake-api / party-shop); B and C keep their own timing, so their paths use the old clock and the edit
places them 2.14 s earlier.
"""
import json, os, sys
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..'))   # paths.py
sys.path.insert(0, HERE)                              # this video's patches.py (not the recorder's default)
from paths import Path, go, click, Chart, trace
import patches as PT

TZ = timezone(timedelta(hours=2))
CH = json.load(open(os.path.join(HERE, 'data', 'charts3.json')))


def loc(d, hh, mm):
    return datetime(2026, 11, d, hh, mm, tzinfo=TZ).timestamp()


def chart(view, rect, vmax, hours, fake_time, picked_at, take_start, lag=0.5):
    """axis end = the page clock when the range was picked: fake_time + lag + (click time - take start)"""
    value = lambda s, ts: PT.ordered(view, 'cpu', CH[view]['cpu'], [ts])[s][0]
    return Chart(rect, vmax, hours, fake_time.timestamp() + lag + (picked_at - take_start), value)


FAKE_B = datetime(2026, 11, 5, 17, 33, 46, 850000, tzinfo=TZ)
FAKE_C = datetime(2026, 11, 5, 17, 34, 8, 150000, tzinfo=TZ)

# ---------------------------------------------------------------- page targets (measure.js probes)
TAB = {'All': (239.3, 121), 'Available': (346.2, 121), 'Optimized': (477.1, 121)}
BESIDE = {   # just right of each big figure, on its vertical centre (pointing beside a value, never over it)
    'current': (480, 214), 'available': (862, 214), 'desired': (1275, 214),
    'cpu_card': (440, 249), 'mem_card': (808, 249), 'impact_pct': (1556, 292), 'impact_c': (1684, 249),
}
CHIP = (340, 80)                                   # "cluster:full-loop-demo"
CELL_CAKE = (1093, 404)                            # Optimized tab, cake-api CPU request "2 cores -> 0.44 cores"
CELL_THANK = (1074, 909)                           # thank-you-cards CPU request "100m -> 751m"
ROW_CAKE = (540, 385)                              # cake-api (party-shop-auto) workload name
PICK_B, PICK_C = (1661.4, 27), (1668.9, 27)        # time picker button (12 hours / 2 days)
OPT_2D, OPT_1D = (1629, 400), (1629, 364)          # "Last 2 days", "Last 1 day" in the open list
LEG_DES = (390, 663)                               # "Desired request" legend text (its copy icon is at 440-454)
NS_DD, NS_PS = (391, 80), (379, 157)               # namespace dropdown, option "party-shop"
TOGGLE = (1755, 80)                                # Auto Infra switch (hovered, never clicked)

CUT = 25.04 - 22.90
sh = lambda t: t - CUT


def take_a():
    P = Path(5.4, sh(35.45), (980, 300))
    go(P, 11.20, *CHIP)                                # "Here's our demo cluster"
    go(P, 12.62, *TAB['All']); click(P, 12.85)         # "Across all sixty-five workloads"
    go(P, 15.10, *BESIDE['desired'])                   # "it could cut about $936 a month"
    go(P, 17.55, *TAB['Available']); click(P, 17.85)   # "Fifty-five workloads aren't managed yet"
    go(P, 21.30, *BESIDE['available'])                 # "would save another eighty-five dollars a month."
    go(P, sh(25.40), *TAB['Optimized']); click(P, sh(25.65))   # "The other ten are already autonomous"
    go(P, sh(27.65), *BESIDE['current'])               # "saving eight hundred fifty dollars a month"
    go(P, sh(30.30), *CELL_CAKE)                       # "Most of their requests went down"
    go(P, sh(31.95), *CELL_THANK)                      # "but thank-you-cards went up"
    go(P, sh(34.95), *ROW_CAKE); click(P, sh(35.20))   # "Here's Cake API in Party Shop Auto"
    P.hold(sh(35.45))
    return P


def take_b():
    P = Path(35.45, 56.6, ROW_CAKE)
    go(P, 38.45, *BESIDE['cpu_card'])                  # "Its CPU request dropped from two cores to 444 millicores"
    go(P, 43.30, *BESIDE['mem_card'])                  # "and its memory from 1 GB to 150 MiB"
    go(P, 47.30, *BESIDE['impact_pct'])                # "That makes it seventy-eight percent cheaper"
    go(P, 48.05, *PICK_B); click(P, 48.25)             # time picker
    go(P, 49.20, *OPT_2D); click(P, 49.45)             # "Over two days"
    go(P, 50.85, *LEG_DES, shield=True); click(P, 51.00)        # "the purple desired request" (shown alone)
    ch = chart('psa2d', (295, 493, 703, 108), 600.0, 48, FAKE_B, 49.45, 35.45)
    ts0, ts1 = loc(3, 19, 0), loc(5, 12, 0)
    go(P, 51.75, *ch.xy(ts0, ch.val('Desired request', ts0)))
    trace(P, ch, 'Desired request', 51.75, 53.60, ts0, ts1, 600)   # "steps down as the usage pattern becomes clear"
    P.hold(53.80)
    go(P, 55.00, *NS_DD, shield=True); click(P, 55.25)          # "Here's the same service"
    go(P, 56.20, *NS_PS); click(P, 56.45)              # "in Party Shop"
    P.hold(56.6)
    return P


def take_c():
    P = Path(56.6, 80.6, NS_PS)
    go(P, 58.35, *PICK_C); click(P, 58.55)             # time picker
    go(P, 59.40, *OPT_1D); click(P, 59.55)             # "For most of the day"
    ch = chart('ps1d', (283, 493, 715, 108), 2200.0, 24, FAKE_C, 59.55, 56.6)
    t_req = loc(5, 3, 0)
    go(P, 61.25, *ch.xy(t_req, 2000), shield=True)                   # "its request sat at two cores" -> Request 2 CPU
    t_max = loc(4, 21, 20)
    go(P, 62.95, *ch.xy(t_max, ch.val('Max', t_max)), shield=True)   # "less than half a core" -> Max 0.37 CPU
    ts0, ts1 = loc(4, 17, 50), loc(5, 10, 30)
    go(P, 64.60, *ch.xy(ts0, ch.val('Desired request', ts0)), shield=True)
    trace(P, ch, 'Desired request', 64.60, 66.90, ts0, ts1, 300)    # "The desired request kept adjusting the whole time"
    t_pre, t_post = loc(5, 14, 15), loc(5, 14, 40)
    go(P, 68.15, *ch.xy(t_pre, 2000), shield=True)                  # "Once it was applied, the request"
    x, y = ch.xy(t_post, ch.val('Request', t_post))
    go(P, 69.30, x, y - 0.15, 0.54, shield=True)                    # "dropped to match" -> Request 0.48 CPU
    go(P, 70.90, *BESIDE['impact_c'], shield=True)                  # "saving $152 a month on this one service"
    go(P, 74.60, *TOGGLE)                              # "Every workload is sized to what it actually uses"
    P.hold(80.6)
    return P


if __name__ == '__main__':
    out_dir = sys.argv[1] if len(sys.argv) > 1 else '.'
    os.makedirs(out_dir, exist_ok=True)
    for name, fn in (('A', take_a), ('B', take_b), ('C', take_c)):
        P = fn(); out = P.sample()
        json.dump(out, open(os.path.join(out_dir, name + '.json'), 'w'))
        print(name, 'frames', len(out['steps']), 'presses (voice clock):', [round(a + P.t0, 2) for a, b in out['presses']])
