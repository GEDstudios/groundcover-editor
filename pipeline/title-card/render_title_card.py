#!/usr/bin/env python3
"""Render the groundcover title card as a PNG sequence with alpha, plus card.json (its lines and timing). The card is silent.

    python3 render_title_card.py --title "Cursor Cloud Agents\nconnector with groundcover" --out tc_frames
    options: --editor PATH (default: the editor at the repo root, ../../index.html); --scale 2 (3840x2160, default) or 1 (1920x1080); --fps 60; --after (the card follows footage: its sky
             rises in over the clip before it, as in the landscape outro); --still T (one frame at T seconds, for checks);
             --font FILE (a full Degular Display Medium file: the editor's copy only has A-Z a-z 0-9 space . ,)

Alpha carries both reveals: where the card is transparent, the footage underneath shows. Composite with
    ffmpeg -i next_clip.mp4 -framerate 60 -i tc_frames/%05d.png -filter_complex "[0][1]overlay" ...
The Degular Display Medium font is taken from the groundcover editor (index.html), never substituted.
"""
import argparse, asyncio, base64, json, os, re, sys
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
REVEAL, REVEAL_BAND, OUTRO_WAIT = 1.6, 0.9, 1.0   # the landscape outro's sky reveal (editor constants)


def font_css(editor, font=None):
    if font:   # a full Degular Display Medium file supplied by the user
        data = base64.b64encode(open(font, 'rb').read()).decode()
        return '@font-face{font-family:"Degular Display";font-weight:500;font-style:normal;font-display:block;src:url(data:font/otf;base64,%s)}' % data
    s = open(editor, encoding='utf-8').read()
    m = re.search(r'@font-face\s*\{font-family:"Degular Display";font-weight:500;[^}]*\}', s)
    if not m: sys.exit('Degular Display 500 not found in the editor: fetch the current index.html')
    return m.group(0)


def missing_glyphs(css, text):
    """Characters of the title that the font does not have (the editor's Degular is a subset)."""
    try:
        import io
        from fontTools.ttLib import TTFont
    except ImportError:
        sys.exit('fontTools is needed to check the title against the font: pip install fonttools')
    data = base64.b64decode(re.search(r'base64,([A-Za-z0-9+/=]+)', css).group(1))
    cmap = TTFont(io.BytesIO(data)).getBestCmap()
    return sorted({c for c in text if c != '\n' and ord(c) not in cmap})


def page_html(editor, font=None):
    art = open(os.path.join(HERE, 'title-card-art.svg'), encoding='utf-8').read()
    js = open(os.path.join(HERE, 'title-card.js'), encoding='utf-8').read()
    # two masks: the exit (card fades out above the lake's bottom edge) and, with --after, the sky's rise over the clip before
    masks = '''<defs>
<linearGradient id="exitGrad" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient>
<mask id="exitMask" maskUnits="userSpaceOnUse" x="-10" y="-10" width="1940" height="1100"><rect id="exitRect" x="-10" y="-10" width="1940" height="1100" fill="url(#exitGrad)"/></mask>
<linearGradient id="inGrad" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#000"/><stop offset="1" stop-color="#fff"/></linearGradient>
<mask id="inMask" maskUnits="userSpaceOnUse" x="-10" y="-10" width="1940" height="1100"><rect x="-10" y="-10" width="1940" height="1100" fill="url(#inGrad)"/></mask>
</defs>'''
    art = art.replace('<g id="all" ', masks + '<g id="revealIn" mask="url(#inMask)"><g id="revealOut" mask="url(#exitMask)"><g id="all" ', 1)
    art = art[:art.rindex('<defs>')] + '</g></g>' + art[art.rindex('<defs>'):]
    return f'''<!doctype html><html><head><meta charset="utf-8"><style>{font_css(editor, font)}
html,body{{margin:0;background:transparent;overflow:hidden}} #card{{display:block;width:100vw;height:100vh}}</style></head>
<body>{art}<script>{js}</script><script>
let AFTER = false;
async function setup(title, after) {{
  AFTER = after; await document.fonts.load('500 130px "Degular Display"');
  TitleCard.init(document.getElementById('card')); return TitleCard.setTitle(title);
}}
function frame(t) {{   // t: seconds on the output clock
  const lt = AFTER ? t - {OUTRO_WAIT} : t;
  TitleCard.seek(Math.max(0, lt));
  const set = (id, y1, y2) => {{ const g = document.getElementById(id); g.setAttribute('y1', y1); g.setAttribute('y2', y2); }};
  const Y = TitleCard.lakeBottom(Math.max(0, lt)), B = TitleCard.LAKE_BAND; set('exitGrad', Y - B, Y);
  if (AFTER && t < {REVEAL}) {{ const u = Math.min(1, t / {REVEAL}), e = u * u * (3 - 2 * u), band = 1080 * {REVEAL_BAND}, Yi = 1080 - e * (1080 + band) + band; set('inGrad', Yi - band, Yi); }}
  else set('inGrad', -2, -1);
}}
</script></body></html>'''


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--editor', default=os.path.join(HERE, '..', '..', 'index.html')); ap.add_argument('--title', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--scale', type=float, default=2); ap.add_argument('--fps', type=int, default=60)
    ap.add_argument('--after', action='store_true'); ap.add_argument('--still', type=float)
    ap.add_argument('--font', help='a full Degular Display Medium .otf/.woff2, for characters the editor\'s subset lacks')
    a = ap.parse_args(); title = a.title.replace('\\n', '\n'); os.makedirs(a.out, exist_ok=True)
    miss = missing_glyphs(font_css(a.editor, a.font), title)
    if miss: sys.exit('The font has no glyph for: ' + ' '.join(repr(c) for c in miss) + '. They would fall back to another font. '
                      'Ask the user to reword the title or supply the full Degular Display Medium file with --font.')
    html = page_html(a.editor, a.font); tmp = os.path.join(a.out, '_page.html'); open(tmp, 'w', encoding='utf-8').write(html)
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--no-sandbox'])
        pg = await b.new_page(viewport={'width': 1920, 'height': 1080}, device_scale_factor=a.scale)
        await pg.goto('file://' + os.path.abspath(tmp))
        lines = await pg.evaluate('([t, a]) => setup(t, a)', [title, a.after])
        total = await pg.evaluate('TitleCard.total') + (OUTRO_WAIT if a.after else 0)
        info = {'lines': lines, 'total': total, 'fps': a.fps, 'after': a.after, 'starts_at': OUTRO_WAIT if a.after else 0,
                'timeline': await pg.evaluate('TitleCard.T')}
        json.dump(info, open(os.path.join(a.out, 'card.json'), 'w'), indent=1)
        ts = [a.still] if a.still is not None else [i / a.fps for i in range(round(total * a.fps) + 1)]
        for i, t in enumerate(ts):
            await pg.evaluate('t => frame(t)', t)
            name = f'still_{t:05.2f}.png' if a.still is not None else f'{i:05d}.png'
            await pg.screenshot(path=os.path.join(a.out, name), omit_background=True)
        await b.close()
    os.remove(tmp); print(json.dumps({k: info[k] for k in ('lines', 'total')}), len(ts), 'frames')

asyncio.run(main())
