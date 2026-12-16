"""Side-by-side stills of the original video and a recorded take, panel by panel: original on top, take below.

Use it before delivering a re-record to check every panel that carries data against the original, not only the ones
the narration talks about: secondary charts (node CPU, memory), filter counts, info rows, picker values, read-out
format. That is where the last data errors hide.

    python3 compare_panels.py config.json OUT_DIR

config.json:
{
  "original": "original.mp4",
  "orig_box": [84, 44, 1835, 1035],     frame px of the original where the app's viewport is (its window content)
  "viewport": [1840, 1035],             the recorder's viewport, CSS px
  "takes": {"A": ["out/t14_A/take.mp4", 5.4], "B": ["out/t12_B/take.mp4", 35.45]},   take file, voice time of frame 0
  "pairs": [
    {"name": "facets_all", "orig_t": 11.0, "take": "A", "take_t": 14.0, "box": [219, 240, 480, 1035]},
    {"name": "node_2d", "orig_t": 56.3, "take": "C", "take_t": 57.2, "box": [1021, 440, 1815, 680], "orig_dy": -16}
  ]
}
box is in CSS px of the take; orig_dy shifts the original's crop (CSS px) when its layout sits higher or lower.
Pick moments where both show the same state and the cursor is off the panel.
"""
import json, os, subprocess, sys
from PIL import Image

cfg = json.load(open(sys.argv[1])); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
VW, VH = cfg['viewport']; ox0, oy0, ox1, oy1 = cfg['orig_box']
sx, sy = (ox1 - ox0) / VW, (oy1 - oy0) / VH


def grab(src, t, path):
    if not os.path.exists(path):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '%.4f' % (t + 0.001), '-i', src, '-frames:v', '1', path], check=True)
    return Image.open(path).convert('RGB')


for p in cfg['pairs']:
    o = grab(cfg['original'], p['orig_t'], os.path.join(out, '_o_%s.png' % p['name']))
    src, t0 = cfg['takes'][p['take']]
    n = grab(src, p['take_t'] - t0, os.path.join(out, '_n_%s.png' % p['name']))
    x0, y0, x1, y1 = p['box']; dy = p.get('orig_dy', 0); k = n.width / VW
    a = o.crop((ox0 + x0 * sx, oy0 + (y0 + dy) * sy, ox0 + x1 * sx, oy0 + (y1 + dy) * sy))
    b = n.crop((x0 * k, y0 * k, x1 * k, y1 * k))
    w = p.get('width', 1100); h = int(w * (y1 - y0) / (x1 - x0))
    a, b = a.resize((w, h)), b.resize((w, h))
    W = Image.new('RGB', (w, 2 * h + 8), (255, 0, 0)); W.paste(a, (0, 0)); W.paste(b, (0, h + 8))
    W.save(os.path.join(out, p['name'] + '.png')); print(p['name'], '->', os.path.join(out, p['name'] + '.png'))
