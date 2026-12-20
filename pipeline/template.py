"""Drive the groundcover editor template (../index.html) headless with Playwright + Chrome.
It only renders what the template owns: the intro (+ name tags) and the outro.

  python3 template.py layout            -> build/tpl_layout.json (timeline facts: clip start, tag ends, outro start)
  python3 template.py mix               -> build/mix.wav   full-length audio mix (voice levelled, music ducked) from a light proxy
  python3 template.py cleanvoice        -> build/clean_voice.wav  the same cleaned voice without music, clip clock (Product Page)
  python3 template.py export            -> build/tpl.mp4 + build/tpl_map.json  export with a SHORT clip (clip head + clip tail only)
  python3 template.py frames 2 9.5 64   -> build/qa/tpl_*.png  1920x1080 frames of the FULL layout, for checking

The short export: the template is visible only up to the end of the last name tag in the intro clip (TPL_A) and from the outro
reveal (TPL_B). Its intro and outro depend only on the clip's first and last seconds, so it gets head + tail and renders a
~25 s video instead of the whole piece (about a third of the time). render_seg.py maps those frames back onto the timeline."""
import asyncio, sys, json, os, base64, subprocess, time
import numpy as np
from plan import PJ, PROJECT_DIR, DUR, NCLIP, CLIP_LEN
EDITOR = os.environ.get('GC_EDITOR', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'index.html'))
B = lambda *a: os.path.join(PROJECT_DIR, 'build', *a)
CHROME = os.environ.get('GC_CHROME', '/usr/bin/google-chrome')
SEG = 120

SETUP = r'''async (T) => {
  const ed = window.__ed, sleep = ms => new Promise(r => setTimeout(r, ms));
  const vid = ed.P.scenes.find(s => s.kind === 'video'); if (!vid) return 'no video scene';
  const intro = newTemplate(T.intro.kind);
  Object.assign(intro.p, { subject: T.intro.subject, customIcon: T.intro.subject, title: T.intro.title, picked: true, opening: 'original' });
  if (T.intro.scheme) intro.p.scheme = T.intro.scheme;
  if (T.intro.look) intro.p.look = T.intro.look;   // Feature intro: flat (default), gradient or neutral
  if (T.intro.customText) intro.p.customText = T.intro.customText;
  const outro = newTemplate('outro'); outro.p.style = T.outro;
  const tags = (T.tags || []).map(g => { const o = newTemplate('lower');
    Object.assign(o.p, { version: g.version || 'basic', name: g.name, title: g.title, company: g.company || 'groundcover', coTouched: true, side: g.side || 'left', hold: g.hold });
    o.on = vid.id; o.at = g.at; return o; });
  const music = [];
  if (T.music && T.music.song) { const song = ensureSong(T.music.song); music.push({ id: 'music1', kind: 'music', media: song.id, start: 0, in: 0, out: 0, vol: T.music.vol ?? 1, auto: true });
    for (let i = 0; i < 600 && (ed.MEDIA.get(song.id) || {}).loading; i++) await sleep(100); }
  ed.P = { scenes: [intro, vid, outro], overlays: tags, music, made: true, tagStyle: (T.tags && T.tags[0] && T.tags[0].version) || 'basic', musicOff: !music.length };
  try { commit({ insp: true }); } catch (e) {}
  const L = ed.LAY;
  return JSON.stringify({ total: L.total, items: L.items.map(r => ({ kind: r.s.kind, start: r.start, adv: r.adv, len: r.len, off: r.off })),
    tags: ed.P.overlays.map(o => ({ start: o.start, hold: o._hold, dur: ed.tlOf(o).dur, side: o._side })),
    issues: ed.findIssues().map(i => i.text) });
}'''

async def open_editor(p, clip, export_w=None):
    b = await p.chromium.launch(executable_path=CHROME, headless=True,
        args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required', '--js-flags=--max-old-space-size=6000'])
    ctx = await b.new_context(viewport={'width': 1600, 'height': 1000}, accept_downloads=True)
    if export_w: await ctx.add_init_script(f'self.__exportW = {export_w};')
    aud = PJ['template'].get('audio')      # the template's audio options (its Advanced panel), e.g. {"clean": false}
    if aud: await ctx.add_init_script(f"try {{ localStorage.setItem('gcAudioTest', {json.dumps(json.dumps(aud))}); }} catch (e) {{}}")
    pg = await ctx.new_page()
    pg.on('pageerror', lambda e: print('[pageerror]', str(e)[:300]))
    await pg.goto('file://' + os.path.abspath(EDITOR))
    await pg.wait_for_function('window.__ed && window.__ed.P', timeout=120000)
    await pg.set_input_files('#fileIn', clip)
    await pg.wait_for_function('''(() => { const s = __ed.P.scenes.find(s => s.kind === 'video'); if (!s) return false; const m = __ed.MEDIA.get(s.media); return m && !m.loading; })()''', timeout=900000)
    lay = json.loads(await pg.evaluate(SETUP, PJ['template']))
    return b, pg, lay

def proxy_clip():
    """tiny video with the real voice track: enough for the template's layout and audio mix"""
    out = B('proxy.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=c=black:s=320x180:r=60', '-i', B('voice.wav'), '-frames:v', str(NCLIP),
                    '-c:v', 'libx264', '-preset', 'ultrafast', '-c:a', 'aac', '-b:a', '256k', out], check=True)
    exact_length(out, NCLIP)
    return out

def exact_length(path, frames):
    """the template takes a clip's length from the container; make it equal to the video's frames/60 or the outro drifts"""
    o = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', path], capture_output=True, text=True).stdout)
    d = float(o['format']['duration'])
    if abs(d - frames / 60) > 0.002:
        tmp = path + '.fix.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', path, '-map', '0', '-c:v', 'copy', '-af', f'atrim=end={frames / 60:.6f}', '-c:a', 'aac', '-b:a', '256k', tmp], check=True)
        os.replace(tmp, path)
        d = float(json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', path], capture_output=True, text=True).stdout)['format']['duration'])
    if abs(d - frames / 60) > 0.002: sys.exit(f'{path}: duration {d:.4f} s but {frames} frames = {frames / 60:.4f} s; the template would misplace the outro')

def tpl_bounds(lay):
    clip = next(r for r in lay['items'] if r['kind'] == 'video')
    clip0 = clip['start']; clip_end = clip['start'] + clip['len']
    intro_end = max([lay['items'][0]['start'] + lay['items'][0]['len']] + [t['start'] + t['dur'] for t in lay['tags'] if t['start'] < clip0 + 20])
    outro_start = next(r for r in lay['items'] if r['kind'] == 'outro')['start']
    tpl_a = int(np.ceil(intro_end * 60 / SEG)) * SEG          # chunk boundary after the intro's last template pixel
    tpl_b = int(np.floor(outro_start * 60 / SEG)) * SEG       # chunk boundary before the outro reveal starts
    return dict(clip0=round(clip0 * 60), clip_end=clip_end, tpl_a=tpl_a, tpl_b=tpl_b, n_tl=int(round(lay['total'] * 60)))

async def main():
    cmd = sys.argv[1]; os.makedirs(B('qa'), exist_ok=True)
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        if cmd in ('layout', 'mix', 'frames', 'cleanvoice'):
            b, pg, lay = await open_editor(p, proxy_clip())
            json.dump(lay, open(B('tpl_layout.json'), 'w'), indent=1); print('layout', json.dumps(lay)[:400])
            json.dump(tpl_bounds(lay), open(B('tpl_bounds.json'), 'w')); print('bounds', tpl_bounds(lay))
            if os.path.exists(B('tpl_map.json')):     # left over from an earlier export (or a copied project): it would
                os.remove(B('tpl_map.json'))          # win over the new bounds in render_seg.py and misplace the tail
            if cmd == 'cleanvoice':
                b64 = await pg.evaluate('''async () => { const ed = window.__ed, keep = ed.P.music; ed.P.music = [];
                    let buf; try { buf = await ed.mixAudio(ed.LAY.total); } finally { ed.P.music = keep; }
                    const n = buf.length, out = new Float32Array(n * 2), L = buf.getChannelData(0), R = buf.getChannelData(1);
                    for (let i = 0; i < n; i++) { out[2*i] = L[i]; out[2*i+1] = R[i]; }
                    const u8 = new Uint8Array(out.buffer); let s = ''; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
                    return btoa(s) + '|' + buf.sampleRate; }''')
                data, sr = b64.split('|'); raw = B('clean.f32'); open(raw, 'wb').write(base64.b64decode(data))
                c0 = tpl_bounds(lay)['clip0'] / 60
                subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', sr, '-ac', '2', '-i', raw, '-ss', f'{c0:.6f}',
                                '-t', f'{CLIP_LEN:.6f}', B('clean_voice.wav')], check=True); os.remove(raw)
                print('clean_voice.wav written (the template\'s cleaned voice, no music, on the clip clock)')
            if cmd == 'mix':
                b64 = await pg.evaluate('''async () => { const ed = window.__ed; const buf = await ed.mixAudio(ed.LAY.total);
                    const n = buf.length, out = new Float32Array(n * 2), L = buf.getChannelData(0), R = buf.getChannelData(1);
                    for (let i = 0; i < n; i++) { out[2*i] = L[i]; out[2*i+1] = R[i]; }
                    const u8 = new Uint8Array(out.buffer); let s = ''; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
                    return btoa(s) + '|' + buf.sampleRate; }''')
                data, sr = b64.split('|'); raw = B('mix.f32')
                open(raw, 'wb').write(base64.b64decode(data))
                aud = PJ['template'].get('audio') or {}
                if aud.get('limit', True):
                    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', sr, '-ac', '2', '-i', raw, B('mix.wav')], check=True)
                else:   # no limiter: keep the peaks by turning the whole mix down (a plain gain) until it is under -1 dBTP
                    o = subprocess.run(['ffmpeg', '-hide_banner', '-f', 'f32le', '-ar', sr, '-ac', '2', '-i', raw, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
                    tp = float([l for l in o.splitlines() if l.strip().startswith('Peak:')][-1].split()[1]); g = min(0.0, -1.0 - tp)
                    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', sr, '-ac', '2', '-i', raw, '-af', f'volume={g:.2f}dB', B('mix.wav')], check=True)
                    print(f'no limiter: true peak {tp:+.1f} dBTP, whole mix turned down {g:.1f} dB')
                os.remove(raw)
                print('mix.wav written')
            if cmd == 'frames':
                for t in [float(x) for x in sys.argv[2:]]:
                    url = await pg.evaluate('([t]) => window.__ed.frameAt(t, 1920, 1080)', [t])
                    open(B('qa', f'tpl_{t:06.2f}.png'), 'wb').write(base64.b64decode(url.split(',')[1]))
            await b.close()
        elif cmd == 'export':
            bd = json.load(open(B('tpl_bounds.json')))
            head = bd['tpl_a'] - bd['clip0']                     # clip frames needed before TPL_A
            tail0 = bd['tpl_b'] - bd['clip0']                    # first clip frame needed after TPL_B
            # short clip = clip[0:head] + clip[tail0:], cut from the rendered main-clip head/tail file (see render_seg.py headtail)
            short = B('clip_short.mp4'); exact_length(short, head + (int(round(CLIP_LEN * 60)) - tail0))
            b, pg, lay = await open_editor(p, short, export_w=int(os.environ.get('GC_EXPORT_W', 3840)))
            full = json.load(open(B('tpl_layout.json')))
            o_full = next(r for r in full['items'] if r['kind'] == 'outro')['start'] * 60 - bd['tpl_b']
            o_short = next(r for r in lay['items'] if r['kind'] == 'outro')['start'] * 60 - bd['tpl_a']
            if abs(o_full - o_short) > 0.5: sys.exit(f'outro misaligned by {o_short - o_full:.2f} frames between the full and short layouts')
            t0 = time.time(); await pg.evaluate('() => { window.__lastExport = null; window.__ed.startExport(); }')
            while not await pg.evaluate('() => !!window.__lastExport'):
                await asyncio.sleep(15); print(f'  export {time.time()-t0:.0f}s', flush=True)
            async with pg.expect_download(timeout=600000) as dl:
                await pg.evaluate('''() => { const a = document.createElement('a'); a.href = URL.createObjectURL(window.__lastExport); a.download = 'tpl.mp4'; document.body.appendChild(a); a.click(); }''')
            await (await dl.value).save_as(B('tpl.mp4'))
            json.dump({**bd, 'head': head, 'tail0': tail0, 'shift': tail0 - head, 'short_layout': lay}, open(B('tpl_map.json'), 'w'), indent=1)
            print(f'tpl.mp4 exported in {time.time()-t0:.0f}s; final frame F >= tpl_b comes from tpl frame F - {tail0 - head}')
            await b.close()

if __name__ == '__main__':
    asyncio.run(main())
