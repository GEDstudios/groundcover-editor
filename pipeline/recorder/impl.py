"""Job logic for recorder.py (reloaded for every job).

Jobs (JSON in ./jobs):
  probe: open a page, run prepare steps, return element rects / eval results / text, save a 4K PNG
  take:  frame-stepped capture. The page's clock (Playwright clock: Date, timers, rAF) is paused and advanced exactly
         1/60 s per output frame; the real mouse is moved to the cursor path position of that frame; then a true 4K
         screenshot is taken. Hover states, tooltips and clicks are therefore exactly in sync with the drawn cursor.
         Output: out/<name>/take.mp4 (lossless RGB H.264, 60 fps), cursor.json (Cap format), meta.json.
         "dry": N rehearses instead: a small JPG every N frames (out/<name>/d000000.jpg ...) and cursor.json, no video.
Common keys: url, fake_time (ISO, the browser's 'now'), settle, prepare [steps], init_js [..], no_patch.
Prepare/step kinds: {"click": target} {"hover": target} {"wait": s} {"select_off": true} {"scroll": dy}
A target is [x, y] or {"text": .., "exact": bool, "nth": n} or {"sel": css, "nth": n}.
"""
import asyncio, base64, importlib, json, os, re, shutil, subprocess, time, traceback
from datetime import datetime, timezone

TMP = os.path.expanduser('~/.gc-recorder/tmp')
VW, VH = 1920, 1080

FIND_JS = r'''(targets) => {
  const out = [];
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0'; };
  const all = [...document.querySelectorAll('body *')];
  for (const t of targets) {
    let best = null;
    if (t.sel) { const els = [...document.querySelectorAll(t.sel)].filter(vis); best = els[t.nth || 0] || null; }
    else {
      const txt = el => (el.innerText || el.textContent || '').trim();
      let c = all.filter(el => vis(el) && (t.exact ? txt(el) === t.text : txt(el).includes(t.text)));
      if (t.within) { const [x0, y0, x1, y1] = t.within; c = c.filter(el => { const r = el.getBoundingClientRect();
        const cx = r.x + r.width / 2, cy = r.y + r.height / 2; return cx >= x0 && cx <= x1 && cy >= y0 && cy <= y1; }); }
      c.sort((a, b) => { const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect(); return ra.width * ra.height - rb.width * rb.height; });
      best = c[t.nth || 0] || null;
    }
    if (best) { const r = best.getBoundingClientRect(); out.push([r.x, r.y, r.width, r.height]); } else out.push(null);
  }
  return out;
}'''


def log(state, *a):
    state['log'](*a)


async def fresh_context(state, job):
    """a new persistent context per job, so the clock and routes start clean"""
    try:
        await state['ctx'].close()
    except Exception:
        pass
    global VW, VH
    vp = job.get('viewport') or [1920, 1080]
    VW, VH = int(vp[0]), int(vp[1])
    try:
        state['ctx'] = await state['launch'](state['pw'], True, {'width': VW, 'height': VH}, job.get('dsf') or 2)
    except TypeError:   # an older recorder.py without viewport options
        state['ctx'] = await state['launch'](state['pw'], True)
    return state['ctx']


ROUTE_LOG = []
APP_CSS = re.compile(r'^https://static\.groundcover\.com/.*\.css')


def load_patches():
    import patches
    importlib.reload(patches)
    return patches


async def install_routes(page, job, capture=None):
    P = None if job.get('no_patch') else load_patches()

    async def handle(route):
        req = route.request
        # read-only guard: the recorder never changes anything in the tenant (enable/save/delete calls are refused)
        low = req.url.lower().split('?')[0]
        if req.method in ('PUT', 'PATCH', 'DELETE') or (req.method == 'POST' and any(
                k in low for k in ('enable', 'disable', 'activate', 'toggle', '/create', '/update', '/delete',
                                   '/apply', '/save', '/upsert', 'mutat'))):
            ROUTE_LOG.append(['blocked-write', req.method, req.url[:160]])
            await route.fulfill(status=403, body='{"error":"read-only recorder"}', content_type='application/json')
            return
        if req.method == 'POST' and '/api/agent/' in low:
            # Agent Mode: a message, a run or a job would be real work in the tenant
            ROUTE_LOG.append(['blocked-agent', req.method, req.url[:160]])
            await route.fulfill(status=403, body='{"error":"read-only recorder"}', content_type='application/json')
            return
        try:
            kw = {}
            if P is not None and hasattr(P, 'request'):
                # optional request rewrite, e.g. a time shift: query another window than the page asks for
                r2 = P.request(req.url, req.post_data or '', job)
                if r2 is not None:
                    kw = {'url': r2[0]}
                    if r2[1] is not None:
                        kw['post_data'] = r2[1]
            try:
                resp = await route.fetch(**kw)
            except Exception as e:
                ROUTE_LOG.append(['fetch-retry', req.url[:120], str(e)[:200]])
                resp = await route.fetch(**kw)
            body = await resp.text()
            out = body
            if P is not None:
                try:
                    data = json.loads(body) if body else None
                except ValueError:
                    data = None
                new = P.patch(req.url, req.post_data or '', data, job)
                if new is None and hasattr(P, 'patch_text'):
                    t2 = P.patch_text(req.url, req.post_data or '', body, job)
                    if t2 is not None and t2 != body:
                        out = t2
                if new is not None:
                    out = json.dumps(new)
            if capture is not None:
                capture.append({'url': req.url, 'body': req.post_data, 'resp': body[:200000], 'patched': out != body, 'status': resp.status, 'sent': {k: str(v)[:600] for k, v in kw.items()}})
            await route.fulfill(response=resp, body=out)
        except Exception as e:
            import traceback
            ROUTE_LOG.append(['route-error', req.url[:120], (req.post_data or '')[:300], traceback.format_exc()[-600:]])
            try:
                await route.continue_()
            except Exception:
                pass

    await page.route('**/api/**', handle)

    async def own_fonts(route):
        # the app's stylesheet prefers a font installed on this computer (local("IBM Plex Mono")), which then stands in for
        # every weight, so bold text turns plain: leave only the app's own font files
        try:
            resp = await route.fetch()
            await route.fulfill(response=resp, body=re.sub(r'local\([^)]*\)\s*,\s*', '', await resp.text()))
        except Exception as e:
            ROUTE_LOG.append(['css-error', route.request.url[:120], str(e)[:200]])
            await route.continue_()

    await page.route(APP_CSS, own_fonts)


async def resolve(page, target):
    if isinstance(target, (list, tuple)):
        return float(target[0]), float(target[1])
    r = (await page.evaluate(FIND_JS, [target]))[0]
    if r is None:
        raise RuntimeError('target not found: %s' % json.dumps(target))
    dx, dy = target.get('dx', 0.5), target.get('dy', 0.5)
    return r[0] + r[2] * dx, r[1] + r[3] * dy


async def run_steps(page, steps):
    for s in steps or []:
        if 'wait' in s:
            await page.wait_for_timeout(int(s['wait'] * 1000))
        elif 'click' in s:
            try:
                x, y = await resolve(page, s['click'])
            except RuntimeError:
                if s.get('optional'):
                    continue
                raise
            await page.mouse.click(x, y)
            await page.wait_for_timeout(int(s.get('after', 2.0) * 1000))
        elif 'hover' in s:
            x, y = await resolve(page, s['hover'])
            await page.mouse.move(x, y)
            await page.wait_for_timeout(int(s.get('after', 1.0) * 1000))
        elif 'type' in s:
            await page.keyboard.type(s['type'], delay=40)
            if s.get('enter'):
                await page.keyboard.press('Enter')
            await page.wait_for_timeout(int(s.get('after', 1.0) * 1000))
        elif 'scroll' in s:
            await page.mouse.wheel(0, s['scroll'])
            await page.wait_for_timeout(1000)
        elif 'eval' in s:
            await page.evaluate(s['eval'])
            await page.wait_for_timeout(int(s.get('after', 0.5) * 1000))
        elif s.get('select_off'):
            await page.evaluate('''() => { for (const s of document.querySelectorAll('select')) {
                if ([...s.options].some(o => o.value === 'off')) { s.value = 'off';
                  s.dispatchEvent(new Event('change', {bubbles: true})); } } }''')


async def open_page(state, job, capture=None):
    ctx = await fresh_context(state, job)
    page = ctx.pages[0] if ctx.pages else await ctx.new_page()
    if job.get('fake_time'):
        await page.clock.install(time=datetime.fromisoformat(job['fake_time']))
    await install_routes(page, job, capture)
    here = state['here']
    for js in ([] if job.get('no_canvasfix') else [open(os.path.join(here, 'canvasfix.js')).read()]) + list(job.get('init_js', [])):
        await page.add_init_script(js)
    await page.goto(job['url'], wait_until='domcontentloaded', timeout=90000)
    if '/login' in page.url or 'auth.groundcover' in page.url:
        raise RuntimeError('Not signed in (%s). Restart recorder.py with --signin.' % page.url)
    try:
        await page.wait_for_load_state('networkidle', timeout=int(job.get('idle_timeout', 25) * 1000))
    except Exception:
        pass
    await page.wait_for_timeout(int(job.get('settle', 3) * 1000))
    await run_steps(page, [{'select_off': True}] + list(job.get('prepare', [])))
    if job.get('redraw', True):
        await page.set_viewport_size({'width': VW - 40, 'height': VH})
        await page.wait_for_timeout(600)
        await page.set_viewport_size({'width': VW, 'height': VH})
        await page.wait_for_timeout(int(job.get('redraw_wait', 2.0) * 1000))
    await run_steps(page, job.get('post', []))
    return page


async def run_probe(state, name, job):
    here = state['here']
    cap = []
    page = await open_page(state, job, cap)
    out = {'url': page.url}
    if job.get('find'):
        out['rects'] = await page.evaluate(FIND_JS, job['find'])
    if job.get('eval'):
        out['eval'] = await page.evaluate(job['eval'])
    if job.get('text', True):
        out['text'] = await page.evaluate('() => (document.querySelector("main") || document.body).innerText.slice(0, 20000)')
    out['now'] = await page.evaluate('() => new Date().toString()')
    out['route_log'] = list(ROUTE_LOG)
    if job.get('calls', True):
        out['calls'] = cap
    os.makedirs(os.path.join(here, 'out'), exist_ok=True)
    await page.screenshot(path=os.path.join(here, 'out', name + '.png'))
    json.dump(out, open(os.path.join(here, 'out', name + '.json'), 'w'))


def interp(steps, t):
    # steps: [[t, x, y], ...] sorted
    if t <= steps[0][0]:
        return steps[0][1], steps[0][2]
    lo, hi = 0, len(steps) - 1
    while lo < hi - 1:
        m = (lo + hi) // 2
        if steps[m][0] <= t: lo = m
        else: hi = m
    a, b = steps[lo], steps[hi]
    if t >= b[0]:
        return b[1], b[2]
    f = (t - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 1
    return a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f


def ffmpeg_bin():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which('ffmpeg') or 'ffmpeg'


async def repause(page, dbg, i, ahead=20):
    """pause the (running) fake clock just ahead of the page's current time"""
    from datetime import datetime as _dt, timezone as _tz
    for k in range(5):      # on a busy computer the page's clock can pass the target first: try again, further ahead
        now_ms = await page.evaluate('() => Math.round(Date.now())')
        dbg.append(['repause', i, page.url[:120], now_ms])
        try:
            return await page.clock.pause_at(_dt.fromtimestamp((int(now_ms) + ahead * 2 ** k) / 1000.0, tz=_tz.utc))
        except Exception as e:
            if 'fast-forward to the past' not in str(e) or k == 4: raise


async def run_take(state, name, job):
    """frame-stepped capture; see module doc"""
    here = state['here']
    path = json.load(open(os.path.join(here, job['path'])))
    steps, presses, fps = path['steps'], path.get('presses', []), path.get('fps', 60)
    end = path['end'] if 'end' in path else steps[-1][0]
    loads = path.get('loads', [])            # [t, seconds]: after this time, let the page load in real time
    n = int(round(end * fps)) + 1
    fdir = os.path.join(TMP, name)
    shutil.rmtree(fdir, ignore_errors=True); os.makedirs(fdir)
    out_dir = os.path.join(here, 'out', name); os.makedirs(out_dir, exist_ok=True)
    dry = int(job.get('dry') or 0)           # rehearsal: a small picture every `dry` frames, no video
    if dry:
        for f in os.listdir(out_dir):        # the last rehearsal's pictures
            if re.fullmatch(r'd\d{6}\.jpg', f): os.remove(os.path.join(out_dir, f))
    page = await open_page(state, job)
    pending = set()
    page.on('request', lambda r: pending.add(r) if '/api/' in r.url else None)
    page.on('requestfinished', lambda r: pending.discard(r))
    page.on('requestfailed', lambda r: pending.discard(r))
    dbg = []
    cur = {'i': -1}
    page.on('framenavigated', lambda f: dbg.append(['nav', cur['i'], f.url]) if f == page.main_frame else None)
    page.on('console', lambda m: dbg.append(['console', cur['i'], m.type, m.text[:300]]) if m.type in ('error', 'warning') else None)
    def _resp(r):
        if r.status >= 300 and ('groundcover' in r.url or 'auth' in r.url or 'descope' in r.url):
            dbg.append(['resp', cur['i'], r.status, r.url[:200]])
    page.on('response', _resp)
    x0, y0 = interp(steps, 0)
    await page.mouse.move(x0, y0)
    await page.wait_for_timeout(int(job.get('pre_hover', 1.5) * 1000))
    # Python Playwright reads a bare number as seconds: always pass a datetime
    await repause(page, dbg, -1, ahead=50)
    ev = []
    for td, tu in presses:
        ev.append((int(round(td * fps)), 'down')); ev.append((int(round(tu * fps)), 'up'))
    ev.sort()
    load_frames = {int(round(t * fps)): s for t, s in loads}
    evals = {}
    for t, js in path.get('evals', []):      # page scripts at exact frames (e.g. open a tooltip on the original's beat)
        evals.setdefault(int(round(t * fps)), []).append(js)
    keys = {}
    for t, k in path.get('keys', []):        # keyboard at exact frames: a single character is typed, a name is pressed
        keys.setdefault(int(round(t * fps)), []).append(k)
    wheels = {}
    for t, dy in path.get('wheels', []):     # mouse wheel at exact frames (a scroll spread over frames by paths.scroll)
        wheels[int(round(t * fps))] = wheels.get(int(round(t * fps)), 0) + dy
    # presses that navigate or fetch: performed with the clock running in real time, like the prepare clicks
    live_press = {}
    if job.get('clicks_load'):
        for td, tu in presses:
            live_press[int(round(td * fps))] = (tu - td, job['clicks_load'])
        ev = [e for e in ev if not any(abs(e[0] - f) <= int(round(h * fps)) + 1 for f, (h, _) in live_press.items())]
    moves, clicks = [], []
    t0 = time.time(); last = None; cx, cy = x0, y0
    shot_every = job.get('shot_every', 1)
    still_run = 0
    for i in range(n):
        cur['i'] = i
        t = i / fps
        x, y = interp(steps, t)
        moved = abs(x - cx) > 0.01 or abs(y - cy) > 0.01
        if moved:
            await page.mouse.move(x, y); cx, cy = x, y
            moves.append({'time_ms': t * 1000, 'x': x / VW, 'y': y / VH, 'cursor_id': '0'})
        evented = False
        if i in live_press:
            hold, budget = live_press[i]
            evented = True
            await page.clock.resume()
            await page.mouse.down(); await asyncio.sleep(hold); await page.mouse.up()
            clicks.append({'time_ms': t * 1000, 'down': True, 'x': cx / VW, 'y': cy / VH})
            clicks.append({'time_ms': (t + hold) * 1000, 'down': False, 'x': cx / VW, 'y': cy / VH})
            await page.wait_for_timeout(300)
            dl = time.time() + budget; quiet = None
            while time.time() < dl:
                await page.wait_for_timeout(100)
                if not pending:
                    quiet = quiet or time.time()
                    if time.time() - quiet > 0.8: break
                else:
                    quiet = None
            await repause(page, dbg, i)
        for fi, kind in [e for e in ev if e[0] == i]:
            evented = True
            if kind == 'down': await page.mouse.down()
            else: await page.mouse.up()
            clicks.append({'time_ms': t * 1000, 'down': kind == 'down', 'x': cx / VW, 'y': cy / VH})
        if i in wheels:
            evented = True
            await page.mouse.wheel(0, wheels[i])
            dbg.append(['wheel', i, wheels[i]])
        for k in keys.get(i, []):
            evented = True
            if len(k) == 1: await page.keyboard.type(k)
            else: await page.keyboard.press(k)
            dbg.append(['key', i, k])
        for js in evals.get(i, []):
            try:
                dbg.append(['eval', i, await page.evaluate(js)])
            except Exception as e:
                dbg.append(['eval', i, 'ERR ' + str(e)[:200]])
        if i > 0:
            # whole milliseconds, so the page's Date.now() stays an integer (17, 17, 16, ...)
            await page.clock.run_for(int(round(i * 1000.0 / fps)) - int(round((i - 1) * 1000.0 / fps)))
        if i in load_frames:
            # a click that loads data or a page: let it load in real time (clock running), then pause again
            await page.clock.resume()
            await page.wait_for_timeout(200)
            dl = time.time() + load_frames[i]
            quiet = None
            while time.time() < dl:
                await page.wait_for_timeout(100)
                if not pending:
                    quiet = quiet or time.time()
                    if time.time() - quiet > 0.8: break
                else:
                    quiet = None
            await repause(page, dbg, i)
        else:
            await asyncio.sleep(job.get('real_wait', 0.025))
            if pending:   # data in flight: wait for it in real time without advancing app time
                dl = time.time() + 3
                while pending and time.time() < dl:
                    await asyncio.sleep(0.03)
                await asyncio.sleep(0.05)
        still_run = 0 if (moved or evented or i in load_frames) else still_run + 1
        if job.get('trace_now') and (i < 3 or job['trace_now'][0] <= i <= job['trace_now'][1]):
            try:
                dbg.append(['now', i, await page.evaluate('() => [Date.now(), new Date().toISOString(), performance.now(), location.host]')])
            except Exception as e:
                dbg.append(['now', i, 'ERR ' + str(e)[:120]])
        fn = os.path.join(fdir, '%06d.png' % i)
        if dry:
            if i % dry == 0:
                await page.screenshot(path=os.path.join(out_dir, 'd%06d.jpg' % i), type='jpeg', quality=70, scale='css', animations='allow', caret='initial')
        elif last is None or still_run % shot_every == 0 or i == n - 1:
            await page.screenshot(path=fn, animations='allow', caret='initial')
            last = fn
        else:
            os.link(last, fn)
        if i % 120 == 0:
            json.dump(dbg + ROUTE_LOG, open(os.path.join(out_dir, 'debug.json'), 'w'), indent=0)
        if i % 300 == 0:
            log(state, '  %s frame %d/%d  %.1f s' % (name, i, n, time.time() - t0))
    await page.clock.resume()
    if dry:
        json.dump({'moves': moves, 'clicks': clicks}, open(os.path.join(out_dir, 'cursor.json'), 'w'))
        json.dump(dbg + ROUTE_LOG, open(os.path.join(out_dir, 'debug.json'), 'w'), indent=0)
        shutil.rmtree(fdir, ignore_errors=True)
        return
    mp4 = os.path.join(out_dir, 'take.mp4')
    cmd = [ffmpeg_bin(), '-v', 'warning', '-y', '-framerate', str(fps), '-i', os.path.join(fdir, '%06d.png'),
           '-c:v', 'libx264rgb', '-qp', '0', '-preset', 'veryfast', '-pix_fmt', 'rgb24', mp4]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError('ffmpeg failed: ' + r.stderr[-2000:])
    json.dump({'moves': moves, 'clicks': clicks}, open(os.path.join(out_dir, 'cursor.json'), 'w'))
    json.dump(dbg + ROUTE_LOG, open(os.path.join(out_dir, 'debug.json'), 'w'), indent=0)
    json.dump({'url': job['url'], 'frames': n, 'fps': fps, 'seconds_to_capture': round(time.time() - t0, 1),
               'fake_time': job.get('fake_time'), 'recorded_at': time.strftime('%Y-%m-%d %H:%M:%S')},
              open(os.path.join(out_dir, 'meta.json'), 'w'), indent=1)
    if not job.get('keep_frames'):
        shutil.rmtree(fdir, ignore_errors=True)


async def run(state, name, job):
    kind = job.get('type')
    if kind == 'probe':
        return await run_probe(state, name, job)
    if kind == 'take':
        return await run_take(state, name, job)
    raise RuntimeError('unknown job type %r' % kind)
