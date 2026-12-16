"""Assemble recorder takes into a project (in place of a Cap recording): src/display.mp4 (3840x2160, 60 fps, on the
clip clock), src/cursor.json (the takes' mouse logs merged, Cap format) and build/cursor_steps.json (dense rig steps
with the cursor's entrance from the nearest edge). Then run rig_sample.js, check_motion.py and the usual steps.

project.json:
  "takes": [ {"dir": "takes/A", "from": 0.0, "to": 28.41, "first_frame_at": 0.5}, ... ]
      dir             a recorder output folder (take.mp4 + cursor.json)
      from, to        the stretch of the clip clock this take covers (cut 2-3 frames before the next page starts loading)
      first_frame_at  clip time of the take's frame 0 (before it, the first frame is held)
  "display_fps": 60, "camera": {"none": true, ...}   (screen-only video), "segments": [[0, <last to>]]
    python3 assemble_takes.py            everything
    python3 assemble_takes.py nodisplay  cursor files only (after a path change that left the picture alone)"""
import json, os, subprocess, math
import numpy as np

P = os.environ.get('GC_PROJECT') or os.getcwd()
PJ = json.load(open(os.path.join(P, 'project.json')))
FPS = 60
SEGS = [(os.path.join(P, t['dir']), t['from'], t['to'], t['first_frame_at']) for t in PJ['takes']]
CLIP_LEN = SEGS[-1][2]
SW, SH = 1280, 720          # rig stage units


def assemble():
    parts = []
    for i, (name, a, b, c0) in enumerate(SEGS):
        f0 = int(round((a - c0) * FPS)); n = int(round((b - a) * FPS))
        pad = max(0, -f0)                       # before the take's first frame: hold it
        vf = 'trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS' % (max(0, f0), max(0, f0) + n - pad)
        if pad:
            vf += ',tpad=start=%d:start_mode=clone' % pad
        out = os.path.join(P, 'build', 'seg%d.mp4' % i)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', os.path.join(name, 'take.mp4'), '-vf', vf, '-an',
                        '-c:v', 'libx264rgb', '-qp', '0', '-preset', 'veryfast', '-pix_fmt', 'rgb24', '-r', '60',
                        '-g', '60', out], check=True)
        parts.append(out)
    lst = os.path.join(P, 'build', 'segs.txt')
    open(lst, 'w').write(''.join("file '%s'\n" % p for p in parts))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy',
                    os.path.join(P, 'src', 'display.mp4')], check=True)


def merged_log():
    moves, clicks = [], []
    for name, a, b, c0 in SEGS:
        c = json.load(open(os.path.join(name, 'cursor.json')))
        if not any(abs(m['time_ms']) < 1 for m in c['moves']) and c['moves']:
            m0 = dict(c['moves'][0]); m0['time_ms'] = 0.0; c['moves'].insert(0, m0)
        for m in c['moves']:
            t = m['time_ms'] / 1000 + c0
            if t < a - 1e-6:
                continue
            if t < b:
                moves.append({'time_ms': t * 1000, 'x': m['x'], 'y': m['y'], 'cursor_id': '0'})
        for k in c['clicks']:
            t = k['time_ms'] / 1000 + c0
            if a - 1e-6 <= t < b + 0.2:
                clicks.append({'time_ms': t * 1000, 'down': k['down']})
    moves.sort(key=lambda m: m['time_ms']); clicks.sort(key=lambda k: k['time_ms'])
    json.dump({'moves': moves, 'clicks': clicks}, open(os.path.join(P, 'src', 'cursor.json'), 'w'))
    return moves, clicks


def enter(p):
    """Enter curve cubic-bezier(0,0,0,1): closed form, s = cbrt(p), e = 3s^2 - 2s^3"""
    s = p ** (1 / 3)
    return 3 * s * s - 2 * s ** 3


def steps(moves, clicks):
    T = np.array([m['time_ms'] / 1000 for m in moves]); X = np.array([m['x'] * SW for m in moves])
    Y = np.array([m['y'] * SH for m in moves])
    N = int(round(CLIP_LEN * FPS))
    first = (float(X[0]), float(Y[0]))
    # entrance: from beyond the nearest frame edge, straight in on the Enter curve over 0.67 s (40 frames)
    d = {'top': first[1], 'bottom': SH - first[1], 'left': first[0], 'right': SW - first[0]}
    edge = min(d, key=d.get)
    off = {'top': (first[0], -60), 'bottom': (first[0], SH + 60), 'left': (-60, first[1]), 'right': (SW + 60, first[1])}[edge]
    ENT = 40
    path = []
    for n in range(N + 1):
        t = n / FPS
        if n <= ENT:
            e = enter(n / ENT)
            p = (off[0] + (first[0] - off[0]) * e, off[1] + (first[1] - off[1]) * e)
        else:
            p = (float(np.interp(t, T, X)), float(np.interp(t, T, Y)))
        path.append([t, t, p[0], p[1]])
    ev = [(k['time_ms'] / 1000, 'down' if k['down'] else 'up') for k in clicks]
    ev.sort()
    out = [{'start': [path[0][2], path[0][3]]}]
    lastT, lastP, ei = 0.0, (path[0][2], path[0][3]), 0
    for n in range(1, N + 1):
        te = n / FPS
        while ei < len(ev) and ev[ei][0] <= te:
            tev, kind = ev[ei]
            if tev > lastT: out.append({'wait': tev - lastT}); lastT = tev
            out.append({kind: True}); ei += 1
        p = (path[n][2], path[n][3])
        if math.hypot(p[0] - lastP[0], p[1] - lastP[1]) >= 0.5:
            t0 = te - 1 / FPS
            if t0 > lastT + 1e-9: out.append({'wait': t0 - lastT}); lastT = t0
            d_ = max(te - lastT, 1e-4); out.append({'to': [p[0], p[1]], 'dur': d_}); lastT = lastT + d_; lastP = p   # a zero dur would mean 'default travel'
    out.append({'wait': max(0.0, N / FPS - lastT)})
    json.dump({'steps': out, 'path': path, 'intended': [[e[0]] for e in ev if e[1] == 'down'], 'entrance_edge': edge},
              open(os.path.join(P, 'build', 'cursor_steps.json'), 'w'))
    print('entrance from', edge, off, '->', first, '| presses', [round(e[0], 3) for e in ev if e[1] == 'down'])


if __name__ == '__main__':
    import sys
    os.makedirs(os.path.join(P, 'build'), exist_ok=True); os.makedirs(os.path.join(P, 'src'), exist_ok=True)
    mv, ck = merged_log()
    steps(mv, ck)
    if 'nodisplay' not in sys.argv:
        assemble()
