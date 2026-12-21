"""Chunked 4K renderer. The finished video's 60 fps timeline is cut into 2 s chunks (build/segs/seg_NNN.mp4), all encoded
with identical x264 settings so they join without re-encoding. A correction re-renders only the chunks it touches.
  timeline frames < tpl_a or >= tpl_b : from the template's short export (build/tpl.mp4, see template.py)
  timeline frames in between          : the compositor (screen + zooms + cursor + camera), straight from the sources

  python3 render_seg.py headtail          clip head + tail for the template's short export -> build/clip_short.mp4
  python3 render_seg.py match             colour-match the template's frames to the compositor's (before rendering template chunks)
  python3 render_seg.py all               every chunk
  python3 render_seg.py chunks 9 10 11    only these chunks
  python3 render_seg.py changed T0 T1     the chunks covering timeline seconds T0..T1
  python3 render_seg.py build             join chunks + build/mix.wav -> <project>/<output_name>
  python3 render_seg.py still 30.5 ...    PNG stills (timeline seconds) from the chunks -> build/qa/
  python3 render_seg.py frame 30.5 ...    PNG stills rendered directly by the compositor (no chunk needed; for checking before rendering)
Background jobs may be stopped when the calling shell ends: run batches that finish inside one call."""
import subprocess, json, sys, os, time, numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan import *
from cursor_draw import Cursor, cursor_colour

B = lambda *a: os.path.join(PROJECT_DIR, 'build', *a)
SEG = 120
X264 = ['-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-pix_fmt', 'yuv420p', '-profile:v', 'high',
        '-x264-params', 'keyint=120:min-keyint=120:scenecut=0:open-gop=0',
        '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv']
DW, DH = CW, CH
RX0, RY0 = min(CX0, ZB[0]), min(CY0, ZB[1])                     # the source region read: crop plus any zoom bounds beyond it
RW, RH = max(CX0 + CW, ZB[2]) - RX0, max(CY0 + CH, ZB[3]) - RY0
OX, OY = CX0 - RX0, CY0 - RY0                                     # crop origin inside the read region
_FILL, _STROKE = cursor_colour(PJ.get('cursor'))
CUR = Cursor(size=0.6, press_tilt=27 if PJ.get('cursor', {}).get('press', 'fun') == 'fun' else 20,
             fill=_FILL, stroke=_STROKE)
_ST = None
def ST():
    global _ST
    if _ST is None: _ST = json.load(open(B('cursor_states.json')))
    return _ST
def bounds():
    """tpl_bounds.json (written by template.py layout/mix) is the truth; tpl_map.json (written by export) adds the
    short-clip mapping, and is used only if it was made for the same bounds, so a stale export never wins."""
    bd = json.load(open(B('tpl_bounds.json')))
    if os.path.exists(B('tpl_map.json')):
        m = json.load(open(B('tpl_map.json')))
        if all(m.get(k) == bd[k] for k in ('clip0', 'tpl_a', 'tpl_b', 'n_tl')): return m
    return bd

class Sources:
    """sequential readers for the screen (DFPS CFR grid, 120 for Cap) and camera, starting near abs time ta0"""
    def __init__(self, ta0):
        self.d0 = max(0, int(round((ta0 - DOFF) * DFPS)) - 2); self.c0 = max(0, int(ta0 * 30) - 1)
        self.disp = subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f'{self.d0 / DFPS:.6f}', '-i', src('display'), '-vf', f'crop={RW}:{RH}:{RX0}:{RY0}',
                                      '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE, bufsize=10**8)
        self.cam = None if not HAS_CAM else subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f'{self.c0 / 30:.6f}', '-i', src('camera'), '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'],
                                    stdout=subprocess.PIPE, bufsize=10**8)
        self.db = np.empty(RW * RH * 3, np.uint8); self.cb = np.empty(CAM_W * CAM_H * 3, np.uint8); self.di = self.d0 - 1; self.ci = self.c0 - 1
    def _read(self, p, buf):
        mv = memoryview(buf); got = 0
        while got < len(buf):
            k = p.stdout.readinto(mv[got:])
            if not k: return False
            got += k
        return True
    def disp_frame(self, i):
        while self.di < i:
            if not self._read(self.disp, self.db): break
            self.di += 1
        f = self.db.reshape(RH, RW, 3)
        if BANNER: f[max(0, BANNER[1] - RY0):BANNER[3] - RY0, max(0, BANNER[0] - RX0):BANNER[2] - RX0] = 255
        return f
    def cam_frame(self, i):
        while self.ci < i:
            if not self._read(self.cam, self.cb): break
            self.ci += 1
        return self.cb.reshape(CAM_H, CAM_W, 3)
    def close(self):
        self.disp.kill()
        if self.cam: self.cam.kill()

def comp_frame(src_, n):
    """edited-clip frame n -> 4K BGR frame"""
    te = n / FPS; ta = e2a(te); out = np.empty((OUT_H, OUT_W, 3), np.uint8); e = cam_at(ta)
    if e > 0:
        z, cu, cv_ = zoom_at(ta); s_ = src_.disp_frame(int(round((ta - DOFF) * DFPS)))
        M = np.array([[DW / (OUT_W * z), 0, (cu - 0.5 / z) * DW + OX], [0, DH / (OUT_H * z), (cv_ - 0.5 / z) * DH + OY]], np.float32)
        cv2.warpAffine(s_, M, (OUT_W, OUT_H), dst=out, flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        x, y, tx, ty, rot, press = ST()[min(n, len(ST()) - 1)]; ox, oy = uv_to_out(x / 1280, y / 720, ta)
        CUR.draw(out, ox + (tx - x) * 3, oy + (ty - y) * 3, rot, press, 3)     # cursor keeps its size through zooms
    else:
        src_.disp_frame(int(round((ta - DOFF) * DFPS)))
    if not HAS_CAM: return out
    cf = src_.cam_frame(int(ta * 30))
    # camera rect: full frame -> bubble; size geometric, centre linear
    rw = OUT_W * (BUB / OUT_W) ** e; rh = OUT_H * (BUB / OUT_H) ** e
    bx, by = OUT_W - BUB_M - BUB / 2, OUT_H - BUB_M - BUB / 2
    rcx = OUT_W / 2 + (bx - OUT_W / 2) * e; rcy = OUT_H / 2 + (by - OUT_H / 2) * e
    # camera crop keeps the FULL camera height: only its width narrows and its centre slides to the speaker (no zoom)
    ch = CAM_H; cw = min(CAM_W, ch * rw / rh)
    ccx = CAM_W / 2 + (BUB_CROP[0] - CAM_W / 2) * e; ccy = CAM_H / 2
    ccx = min(max(ccx, cw / 2), CAM_W - cw / 2)
    x0, y0 = max(0, int(np.floor(rcx - rw / 2))), max(0, int(np.floor(rcy - rh / 2)))
    x1, y1 = min(OUT_W, int(np.ceil(rcx + rw / 2))), min(OUT_H, int(np.ceil(rcy + rh / 2)))
    s = cw / rw
    M = np.array([[s, 0, ccx - cw / 2 + (x0 - (rcx - rw / 2)) * s], [0, ch / rh, ccy - ch / 2 + (y0 - (rcy - rh / 2)) * ch / rh]], np.float32)
    layer = cv2.warpAffine(cf, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    if e <= 1e-6:
        out[:] = layer
    else:   # squircle mask: 1/exponent from 1/40 (near-rectangle) to 1/4.3, ~1 px soft edge, no shadow
        nexp = 1 / (1 / 40 + (1 / 4.3 - 1 / 40) * e)
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        X = (xx + 0.5 - rcx) / (rw / 2); Y = (yy + 0.5 - rcy) / (rh / 2)
        r = (np.abs(X) ** nexp + np.abs(Y) ** nexp) ** (1 / nexp)
        a = np.clip((1 - r) * min(rw, rh) / 2 + 0.5, 0, 1)[..., None]
        out[y0:y1, x0:x1] = (out[y0:y1, x0:x1].astype(np.float32) * (1 - a) + layer * a + 0.5).astype(np.uint8)
    return out

def encoder(path, extra_in=None):
    return subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{OUT_W}x{OUT_H}', '-r', '60', '-i', '-'] + (extra_in or []) +
                            ['-vf', 'scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv'] + X264 + ['-an', path], stdin=subprocess.PIPE)

def comp_chunks(chunks):
    bd = bounds(); first = chunks[0] * SEG - bd['clip0']; src_ = Sources(e2a(first / FPS))
    for c in chunks:
        t0 = time.time(); enc = encoder(B('segs', f'seg_{c:03d}.mp4'))
        for F in range(c * SEG, (c + 1) * SEG): enc.stdin.write(comp_frame(src_, F - bd['clip0']).tobytes())
        enc.stdin.close(); enc.wait(); print(f'chunk {c} ({c*2}-{c*2+2}s) {time.time()-t0:.1f}s', flush=True)
    src_.close()

XF_IN, XF_OUT = 30, 16        # frames of cross-blend before tpl_a (template -> compositor) and after tpl_b (compositor -> template)

def comp_yuv(frames, clip0):
    """compositor frames for these timeline frames, converted to I420 by ffmpeg exactly as the compositor chunks are
    (a writer thread feeds ffmpeg while the caller reads, so the pipes can't deadlock)"""
    import threading
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{OUT_W}x{OUT_H}', '-r', '60', '-i', '-',
                          '-vf', 'scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-'],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=10**8)
    def feed():
        s_ = Sources(e2a((frames[0] - clip0) / FPS))
        try:
            for F in frames: p.stdin.write(comp_frame(s_, F - clip0).tobytes())
        finally:
            s_.close(); p.stdin.close()
    th = threading.Thread(target=feed, daemon=True); th.start()
    for F in frames:
        buf = p.stdout.read(FS420)
        yield F, np.frombuffer(buf, np.uint8)
    th.join(); p.wait()

FS420 = OUT_W * OUT_H * 3 // 2
_BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) + 0.5) / 16
def _dither(h, w): return np.tile(_BAYER, (h // 4 + 1, w // 4 + 1))[:h, :w]
_DY, _DC = _dither(OUT_H, OUT_W), _dither(OUT_H // 2, OUT_W // 2)
def tpl_offsets():
    if not os.path.exists(B('tpl_color.json')): return None
    d = json.load(open(B('tpl_color.json'))); return d['dy'], d['du'], d['dv']
def apply_offsets(f, off):
    """add sub-level offsets per plane with a static ordered dither: the average moves by exactly the offset, without
    banding or flicker (an integer LUT would truncate a 0.4-level offset to 0 or -1)"""
    ny = OUT_W * OUT_H; nu = ny // 4
    y = f[:ny].reshape(OUT_H, OUT_W).astype(np.float32); u = f[ny:ny + nu].reshape(OUT_H // 2, OUT_W // 2).astype(np.float32)
    v = f[ny + nu:].reshape(OUT_H // 2, OUT_W // 2).astype(np.float32)
    y = np.floor(y + off[0] + _DY); u = np.floor(u + off[1] + _DC); v = np.floor(v + off[2] + _DC)
    return np.concatenate([np.clip(p, 0, 255).astype(np.uint8).ravel() for p in (y, u, v)])

def tpl_reader(f0, lut=False):
    return subprocess.Popen(['ffmpeg', '-v', 'error', '-ss', f'{f0 / 60:.6f}', '-i', B('tpl.mp4'),
                            '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-'], stdout=subprocess.PIPE, bufsize=10**8)
def read420(p):
    buf = p.stdout.read(FS420); return np.frombuffer(buf, np.uint8) if len(buf) == FS420 else None

def match():
    """The template draws the clip through Chrome's colour conversion, so its frames sit 1-2 levels off the compositor's.
    Compare both renders of the same footage just inside each join, in the encoded YUV domain, and save per-plane offsets
    (build/tpl_color.json) that the template chunks apply with an ordered dither (no RGB round trip)."""
    bd = bounds(); d = []; ny = OUT_W * OUT_H; nu = ny // 4
    for g in (list(range(bd['tpl_a'] - XF_IN, bd['tpl_a'])), list(range(bd['tpl_b'], bd['tpl_b'] + XF_OUT))):
        rd = tpl_reader(g[0] if g[0] < bd['tpl_a'] else g[0] - bd['shift'], lut=False)
        for F, c in comp_yuv(g, bd['clip0']):
            t = read420(rd)
            if (F - g[0]) % 3: continue
            d.append([c[:ny].mean() - t[:ny].astype(float).mean(), c[ny:ny + nu].mean() - t[ny:ny + nu].astype(float).mean(),
                      c[ny + nu:].mean() - t[ny + nu:].astype(float).mean()])
        rd.kill()
    d = np.array(d).mean(0)
    json.dump({'dy': float(d[0]), 'du': float(d[1]), 'dv': float(d[2])}, open(B('tpl_color.json'), 'w'))
    print('template colour offsets (compositor - template), Y U V:', d.round(2))

def yuv_encoder(path):
    # the frames are already Rec.709 YUV: tag the input as such, or ffmpeg 8 reads untagged YUV as BT.601 and converts it
    # to the BT.709 asked for below (a 3-6 level shift: the template's yellows came out duller and greener)
    return subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', f'{OUT_W}x{OUT_H}', '-r', '60',
                             '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv', '-i', '-'] +
                            X264 + ['-an', path], stdin=subprocess.PIPE)

def tpl_chunk(c):
    """template frames: timeline F < tpl_a from tpl frame F; F >= tpl_b from tpl frame F - shift, colour-matched with
    tpl_color.json. The chunk at each join cross-blends with the compositor's render of the same footage (smoothstep),
    so the switch can't be seen."""
    bd = bounds(); a = c * SEG; n = min(SEG, bd['n_tl'] - a); t0 = time.time(); off = tpl_offsets()
    f0 = a if a < bd['tpl_a'] else a - bd['shift']
    blend_in = a < bd['tpl_a'] <= a + n           # chunk ends at tpl_a: template -> compositor over its last XF_IN frames
    blend_out = a == bd['tpl_b']                  # chunk starts at tpl_b: compositor -> template over its first XF_OUT frames
    span = list(range(bd['tpl_a'] - XF_IN, bd['tpl_a'])) if blend_in else list(range(bd['tpl_b'], bd['tpl_b'] + XF_OUT)) if blend_out else []
    rd = tpl_reader(f0); enc = yuv_encoder(B('segs', f'seg_{c:03d}.mp4')); comp = comp_yuv(span, bd['clip0']) if span else None
    for F in range(a, a + n):
        t = read420(rd)
        if off: t = apply_offsets(t, off)
        if F in span:
            w = (F - span[0] + 1) / len(span) if blend_in else 1 - (F - span[0]) / len(span)
            w = w * w * (3 - 2 * w); _, cy = next(comp)
            t = (t.astype(np.float32) * (1 - w) + cy.astype(np.float32) * w + .5).astype(np.uint8)
        enc.stdin.write(t.tobytes())
    if comp:
        for _ in comp: pass
    enc.stdin.close(); enc.wait(); rd.kill()
    print(f'chunk {c} (template{", blended" if span else ""}) {time.time()-t0:.1f}s', flush=True)

def render(chunks):
    os.makedirs(B('segs'), exist_ok=True); bd = bounds()
    chunks = sorted(set(chunks)); tpl = [c for c in chunks if c * SEG < bd['tpl_a'] or c * SEG >= bd['tpl_b']]
    for c in tpl: tpl_chunk(c)
    run = []
    for c in [c for c in chunks if c not in tpl]:
        if run and c != run[-1] + 1: comp_chunks(run); run = []
        run.append(c)
    if run: comp_chunks(run)

def headtail():
    """the clip's first (tpl_a - clip0) frames and its last frames from (tpl_b - clip0), joined in ONE encode with exactly
    matching audio, for the template's short export. Container duration must equal frames/60 (template.py checks)."""
    import soundfile as sf
    bd = bounds(); head = bd['tpl_a'] - bd['clip0']; tail0 = bd['tpl_b'] - bd['clip0']
    a, sr = sf.read(B('voice.wav')); spf = sr / 60
    aud = np.concatenate([a[:int(round(head * spf))], a[int(round(tail0 * spf)):int(round(NCLIP * spf))]])
    sf.write(B('voice_short.wav'), aud, sr, subtype='PCM_16')
    n_all = head + NCLIP - tail0
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{OUT_W}x{OUT_H}', '-r', '60', '-i', '-',
                            '-i', B('voice_short.wav'), '-map', '0:v', '-map', '1:a', '-frames:v', str(n_all),
                            '-vf', 'scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv', '-c:v', 'libx264', '-preset', 'fast', '-crf', '12', '-pix_fmt', 'yuv420p',
                            '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-c:a', 'aac', '-b:a', '256k', '-ar', '48000',
                            B('clip_short.mp4')], stdin=subprocess.PIPE)
    for rng in (range(0, head), range(tail0, NCLIP)):
        src_ = Sources(e2a(rng.start / FPS))
        for n in rng: enc.stdin.write(comp_frame(src_, n).tobytes())
        src_.close()
    enc.stdin.close(); enc.wait()
    print(f'clip_short.mp4: {head} head + {NCLIP - tail0} tail frames')

def build():
    bd = bounds(); nch = (bd['n_tl'] + SEG - 1) // SEG
    missing = [c for c in range(nch) if not os.path.exists(B('segs', f'seg_{c:03d}.mp4'))]
    if missing: sys.exit(f'missing chunks {missing}')
    open(B('segs', 'list.txt'), 'w').write(''.join(f"file 'seg_{c:03d}.mp4'\n" for c in range(nch)))
    out = os.path.join(PROJECT_DIR, PJ.get('output_name', 'groundcover.mp4'))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', B('segs', 'list.txt'), '-i', B('mix.wav'),
                    '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-bsf:v', 'h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1', '-c:a', 'aac', '-b:a', '256k', '-shortest', '-movflags', '+faststart', out], check=True)
    print('built', out, os.path.getsize(out) // 1_000_000, 'MB')

def still(ts):
    os.makedirs(B('qa'), exist_ok=True)
    for t in ts:
        F = int(round(t * 60)); c = F // SEG
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{(F - c * SEG) / 60:.4f}', '-i', B('segs', f'seg_{c:03d}.mp4'), '-frames:v', '1', B('qa', f'still_{t:06.2f}.png')], check=True)
    print('stills in build/qa/')

def frame(ts):
    os.makedirs(B('qa'), exist_ok=True); bd = bounds()
    for t in ts:
        n = int(round(t * 60)) - bd['clip0']; src_ = Sources(e2a(n / FPS))
        cv2.imwrite(B('qa', f'frame_{t:06.2f}.png'), comp_frame(src_, n)); src_.close()
    print('frames in build/qa/')

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'all': render(range((bounds()['n_tl'] + SEG - 1) // SEG))
    elif cmd == 'chunks': render([int(x) for x in sys.argv[2:]])
    elif cmd == 'changed': render(range(int(float(sys.argv[2]) * 60) // SEG, int(np.ceil(float(sys.argv[3]) * 60 / SEG))))
    elif cmd == 'headtail': headtail()
    elif cmd == 'match': match()
    elif cmd == 'build': build()
    elif cmd == 'still': still([float(x) for x in sys.argv[2:]])
    elif cmd == 'frame': frame([float(x) for x in sys.argv[2:]])
