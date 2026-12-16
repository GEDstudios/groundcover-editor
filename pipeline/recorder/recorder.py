"""groundcover screen recorder v2 (runs natively on the Mac). Leave it running; Ctrl+C to stop.

Keeps a persistent Chromium profile in ~/.gc-recorder/profile (outside Dropbox). Signs in once with a visible window,
then runs headless and waits for job files in ./jobs. All job logic lives in impl.py and patches.py, which are reloaded
for every job, so they can change without restarting this script.
  python recorder.py            run
  python recorder.py --signin   force the sign-in window
"""
import asyncio, importlib, json, os, sys, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser('~/.gc-recorder')
PROFILE = os.path.join(HOME, 'profile')
LINK = ('https://app.groundcover.com/?duration=last-15m&backendId=groundcover'
        '&tenantUUID=93b46a65-bbef-4500-8c8a-43614041a7c3')
for d in ('jobs', 'out', 'status'):
    os.makedirs(os.path.join(HERE, d), exist_ok=True)
os.makedirs(PROFILE, exist_ok=True)
sys.path.insert(0, HERE)


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def signed_in(url):
    return url.startswith('https://app.groundcover.com') and '/login' not in url


async def launch(pw, headless=True, viewport=None, dsf=None):
    return await pw.chromium.launch_persistent_context(
        PROFILE, headless=headless, channel='chromium', viewport=viewport or {'width': 1920, 'height': 1080},
        device_scale_factor=dsf or 2, color_scheme='light', locale='en-US', timezone_id='Asia/Jerusalem',
        args=['--hide-scrollbars', '--force-color-profile=srgb'])


async def ensure_signin(pw, force):
    ctx = await launch(pw, True)
    page = ctx.pages[0] if ctx.pages else await ctx.new_page()
    await page.goto(LINK, wait_until='domcontentloaded', timeout=60000)
    await page.wait_for_timeout(6000)
    ok = signed_in(page.url)
    await ctx.close()
    if ok and not force:
        log('Already signed in.')
        return
    log('A Chromium window is opening. Sign in to groundcover there; it closes by itself once you are in.')
    ctx = await launch(pw, False)
    page = ctx.pages[0] if ctx.pages else await ctx.new_page()
    await page.goto(LINK, wait_until='domcontentloaded', timeout=60000)
    while True:
        await page.wait_for_timeout(1500)
        if signed_in(page.url):
            await page.wait_for_timeout(5000)
            if signed_in(page.url):
                break
    await ctx.close()
    log('Signed in.')


async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        await ensure_signin(pw, '--signin' in sys.argv)
        state = {'pw': pw, 'ctx': await launch(pw, True), 'launch': launch, 'here': HERE, 'log': log}
        log('Ready. Waiting for jobs in', os.path.join(HERE, 'jobs'))
        open(os.path.join(HERE, 'status', 'READY'), 'w').write(time.strftime('%Y-%m-%d %H:%M:%S'))
        while True:
            try:
                names = sorted(f for f in os.listdir(os.path.join(HERE, 'jobs')) if f.endswith('.json'))
            except FileNotFoundError:
                await asyncio.sleep(2)
                continue
            if not names:
                await asyncio.sleep(0.5)
                continue
            jp = os.path.join(HERE, 'jobs', names[0])
            name = names[0][:-5]
            try:
                job = json.load(open(jp))
            except ValueError:
                await asyncio.sleep(0.5)
                continue
            os.rename(jp, jp + '.running')
            st = os.path.join(HERE, 'status', name)
            log('Job', name, job.get('type'))
            try:
                import impl
                importlib.reload(impl)
                await impl.run(state, name, job)
                open(st + '.done', 'w').write(time.strftime('%H:%M:%S'))
                log('Done', name)
            except Exception:
                open(st + '.err', 'w').write(traceback.format_exc())
                log('Failed', name, traceback.format_exc().splitlines()[-1])
            try:
                os.rename(jp + '.running', jp + '.finished')
            except OSError:
                pass


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
