#!/usr/bin/env python3
"""Render the groundcover landscape title card (5.00 s, cut in and cut out) as a PNG sequence, plus card.json.

    python3 render_title_card.py --title "Cursor Cloud Agents\\nconnector with groundcover" --out tc_frames
    options: --editor PATH (default: the editor at the repo root, ../../index.html); --scale 2 (3840x2160, default) or 1 (1920x1080);
             --fps 60; --still T (one frame at T seconds, for checks);
             --font FILE (a full Degular Display Medium file: the editor's copy only has A-Z a-z 0-9 space . ,)

The card is opaque and silent. It replaces the old card's span with hard cuts on both sides: 300 frames at 60 fps,
frame 0 straight after the clip before it, and the clip after it starting on what would be frame 300. Join with a plain concat, e.g.
    ffmpeg -framerate 60 -i tc_frames/%05d.png -c:v libx264 -crf 17 -pix_fmt yuv420p card.mp4
The Degular Display Medium font is taken from the groundcover editor (index.html), never substituted.
"""
import argparse, asyncio, base64, json, os, re, sys
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))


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
    return f'''<!doctype html><html><head><meta charset="utf-8"><style>{font_css(editor, font)}
html,body{{margin:0;background:#fff;overflow:hidden}} #card{{display:block;width:100vw;height:100vh}}</style></head>
<body>{art[art.index('<svg'):]}<script>{js}</script><script>
async function setup(title) {{
  await document.fonts.load('500 130px "Degular Display"');
  TitleCard.init(document.getElementById('card')); return TitleCard.setTitle(title);
}}
</script></body></html>'''


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--editor', default=os.path.join(HERE, '..', '..', 'index.html')); ap.add_argument('--title', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--scale', type=float, default=2); ap.add_argument('--fps', type=int, default=60); ap.add_argument('--still', type=float)
    ap.add_argument('--font', help="a full Degular Display Medium .otf/.woff2, for characters the editor subset lacks")
    a = ap.parse_args(); title = a.title.replace('\\n', '\n'); os.makedirs(a.out, exist_ok=True)
    miss = missing_glyphs(font_css(a.editor, a.font), title)
    if miss: sys.exit('The font has no glyph for: ' + ' '.join(repr(c) for c in miss) + '. They would fall back to another font. '
                      'Ask the user to reword the title or supply the full Degular Display Medium file with --font.')
    tmp = os.path.abspath(os.path.join(a.out, '_page.html')); open(tmp, 'w', encoding='utf-8').write(page_html(a.editor, a.font))
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--no-sandbox'])
        pg = await b.new_page(viewport={'width': 1920, 'height': 1080}, device_scale_factor=a.scale)
        await pg.goto('file://' + tmp)
        lines = await pg.evaluate('t => setup(t)', title)
        total = await pg.evaluate('TitleCard.total')
        info = {'lines': lines, 'total': total, 'fps': a.fps, 'frames': round(total * a.fps), 'timeline': await pg.evaluate('TitleCard.T')}
        json.dump(info, open(os.path.join(a.out, 'card.json'), 'w'), indent=1)
        ts = [a.still] if a.still is not None else [i / a.fps for i in range(info['frames'])]
        for i, t in enumerate(ts):
            await pg.evaluate('t => TitleCard.seek(t)', t)
            name = f'still_{t:05.2f}.png' if a.still is not None else f'{i:05d}.png'
            await pg.screenshot(path=os.path.join(a.out, name))
        await b.close()
    os.remove(tmp); print(json.dumps({k: info[k] for k in ('lines', 'total', 'frames')}))

asyncio.run(main())
