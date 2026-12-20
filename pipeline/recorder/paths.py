"""Cursor paths for recorder takes: the beat list as code.

A take's path is a list of keys on the voice clock (seconds of the edited voice, or of the old video when its timing
is kept). Each beat moves the cursor so that it lands on its target on the words that name it. Moves follow the
groundcover cursor's travel: straight lines on cubic-bezier(.7,0,.3,1) over clamp(0.48 + 0.68 d, 0.54, 1.29) s, d in
frame heights. sample() writes every 60 fps frame (the recorder would otherwise interpolate across holds).

    from paths import Path, go, click, Chart, trace
    P = Path(5.4, 35.45, (980, 300))                  # take from 5.4 s to 35.45 s, mouse starts at (980, 300)
    go(P, 11.20, 340, 80)                             # arrive at the cluster filter at 11.20 s
    go(P, 12.62, 239, 121); click(P, 12.85)           # press the All tab on "all"
    go(P, 61.25, *ch.xy(ts, 2000), shield=True)       # land on a chart point; no read-outs while travelling
    json.dump(P.sample(), open('paths/v1_A.json', 'w'))

Output: {"fps":60,"steps":[[t,x,y]...],"presses":[[td,tu]...],"evals":[[t,js]...],"loads":[],"end":T,"t_old0":t0}
with t relative to the take's first frame. Positions are CSS px of the recorder's viewport.
"""
import json, math
from datetime import datetime, timezone, timedelta

FPS = 60


def bez(x1, y1, x2, y2):
    def f(x):
        if x <= 0: return 0.0
        if x >= 1: return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(40):
            m = (lo + hi) / 2
            b = 3 * (1 - m) ** 2 * m * x1 + 3 * (1 - m) * m * m * x2 + m ** 3
            if b < x: lo = m
            else: hi = m
        t = (lo + hi) / 2
        return 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3
    return f


EASE = bez(.7, 0, .3, 1)


class Path:
    def __init__(self, t_start, t_end, start_xy):
        self.t0, self.t1 = t_start, t_end
        self.keys = [(t_start, start_xy[0], start_xy[1], 'hold')]
        self.presses, self.loads, self.evals, self.keys_, self.wheels = [], [], [], [], []

    def at(self, t, x, y, how='lin'):
        """be at (x, y) at time t; how = interpolation used to arrive here from the previous key"""
        assert t >= self.keys[-1][0] - 1e-9, (t, self.keys[-1])
        self.keys.append((t, x, y, how))

    def hold(self, t):
        _, x, y, _ = self.keys[-1]
        self.at(t, x, y, 'lin')

    def move(self, t_start, t_end, x, y):
        self.hold(t_start)
        self.at(t_end, x, y, 'ease')

    def press(self, t, hold=0.10):
        self.presses.append([round(t - self.t0, 4), round(t - self.t0 + hold, 4)])

    def eval(self, t, js):
        """run page JS at exactly this frame (e.g. force a tooltip on or off)"""
        self.evals.append([round(t - self.t0, 4), js])

    def tip(self, t, text, on):
        """force a tooltip through content.js's window.__gcTip (keyboard focus), for exact tooltip timing"""
        self.eval(t, "() => window.__gcTip(%s, %s)" % (json.dumps(text), 'true' if on else 'false'))

    def key(self, t, k):
        """a key at exactly this frame: one character is typed, a name ('Enter', 'Backspace') is pressed"""
        self.keys_.append([round(t - self.t0, 4), k])

    def type(self, t, text, every=0.1):
        """type text one character per `every` seconds, starting at t"""
        for i, ch in enumerate(text):
            self.key(t + i * every, ch)

    def scroll(self, t0, t1, dy):
        """scroll by dy CSS px between t0 and t1 with the move ease (whole px per frame; the cursor must rest over the
        scrolling area)"""
        n = max(1, int(round((t1 - t0) * FPS))); done = 0
        for i in range(1, n + 1):
            want = int(round(dy * EASE(i / n)))
            if want != done:
                self.wheels.append([round(t0 + i / FPS - self.t0, 4), want - done]); done = want

    def load(self, t, seconds=4):
        """after a click that loads data: let the network run in real time for `seconds` before stepping on"""
        self.loads.append([round(t - self.t0, 4), seconds])

    def sample(self):
        steps, k = [], 0
        n = int(round((self.t1 - self.t0) * FPS))
        for i in range(n + 1):
            t = self.t0 + i / FPS
            while k + 1 < len(self.keys) and self.keys[k + 1][0] <= t:
                k += 1
            if k + 1 >= len(self.keys):
                x, y = self.keys[-1][1:3]
            else:
                a, b = self.keys[k], self.keys[k + 1]
                u = 0 if b[0] == a[0] else (t - a[0]) / (b[0] - a[0])
                e = EASE(u) if b[3] == 'ease' else u
                x, y = a[1] + (b[1] - a[1]) * e, a[2] + (b[2] - a[2]) * e
            steps.append([round(i / FPS, 4), round(x, 2), round(y, 2)])
        return {'fps': FPS, 'steps': steps, 'presses': self.presses, 'loads': self.loads, 'evals': self.evals, 'keys': self.keys_, 'wheels': self.wheels,
                'end': round(self.t1 - self.t0, 4), 't_old0': self.t0}


# ---------------------------------------------------------------- beats
VH = 1035.0   # viewport height in CSS px; set paths.VH for another viewport


def travel(p, q):
    d = math.hypot(q[0] - p[0], q[1] - p[1]) / VH
    return min(1.29, max(0.54, 0.48 + 0.68 * d))


SHIELD_ON = ("() => { let o = document.getElementById('__gcShield'); if (!o) { o = document.createElement('div'); "
             "o.id = '__gcShield'; o.style.cssText = 'position:fixed;inset:0;z-index:2147483647;background:transparent'; "
             "document.body.appendChild(o); } return 'shield on'; }")
SHIELD_OFF = "() => { const o = document.getElementById('__gcShield'); if (o) o.remove(); return 'shield off'; }"


def go(P, arrive, x, y, dur=None, shield=False):
    """arrive at (x, y) at `arrive`, leaving from where the cursor rests.
    shield=True: nothing under the cursor reacts while it travels (no chart read-outs or hover flashes in passing);
    the page is live again 0.1 s before the cursor lands, so the target still reacts. Use it for every move that
    crosses a chart or any hover target that is not the point of the beat."""
    _, x0, y0, _ = P.keys[-1]
    dur = dur or travel((x0, y0), (x, y))
    P.move(arrive - dur, arrive, x, y)
    if shield:
        P.eval(arrive - dur + 0.02, SHIELD_ON)
        P.eval(arrive - 0.10, SHIELD_OFF)


def click(P, t, hold=0.10):
    P.hold(t)
    P.press(t, hold)
    P.hold(t + hold)


# ---------------------------------------------------------------- charts
class Chart:
    """A time-series chart on the page: maps (timestamp, value) to CSS px.
    rect = plot area (x0, y_top, width, height) measured with measure.js; vmax = top of the value axis; hours = span.
    The axis ends at the page's clock when the range was chosen: fake_time + lag + (time of the click - take start).
    value(series, ts) -> the series' value at ts (from the data the page is served), used to land exactly on a line."""
    def __init__(self, rect, vmax, hours, axis_end_ts, value=None):
        self.rect, self.vmax, self.hours, self.end, self.value = rect, vmax, hours, axis_end_ts, value

    def xy(self, ts, v):
        x0, y0, w, h = self.rect
        x = x0 + (ts - (self.end - self.hours * 3600)) / (self.hours * 3600) * w
        return x, y0 + h - v / self.vmax * h

    def ts_at(self, x):
        x0, y0, w, h = self.rect
        return self.end - self.hours * 3600 + (x - x0) / w * self.hours * 3600

    def val(self, series, ts):
        return self.value(series, ts)


def snap(ts, step):
    return round(ts / step) * step


def trace(P, ch, series, t0, t1, ts0, ts1, step, dy=0.0):
    """slide along a series from ts0 to ts1 between t0 and t1, landing on its grid points (keys at 30 fps):
    the read-out follows the line, e.g. a step line stepping down"""
    n = int(round((t1 - t0) * 30))
    for k in range(n + 1):
        u = k / n
        e = u * u * (3 - 2 * u)
        ts = snap(ts0 + (ts1 - ts0) * e, step)
        x, y = ch.xy(ts, ch.val(series, ts))
        t = t0 + k / 30
        tf = P.t0 + round((t - P.t0) * FPS) / FPS
        if tf > P.keys[-1][0] + 1e-6:
            P.at(tf, x, y + dy)


def local_ts(y, mo, d, hh, mm, utc_offset_h=2):
    return datetime(y, mo, d, hh, mm, tzinfo=timezone(timedelta(hours=utc_offset_h))).timestamp()
