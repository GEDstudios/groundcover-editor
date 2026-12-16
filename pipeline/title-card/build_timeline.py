#!/usr/bin/env python3
"""Build timeline.html: the title card playing live above a timeline of every layer's moves, a value and speed graph, and an event list.

    python3 build_timeline.py [--editor ../../index.html] [--out timeline.html]

One self-contained page from timeline-template.html, title-card-art.svg, title-card.js and the editor's Degular Display Medium.
The graphs and "Moving now" are sampled from title-card.js on every frame; the bars and the event list are written out in the
template's layers(), so a timing change in title-card.js also needs its numbers updated there.
"""
import argparse, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(); ap.add_argument('--editor', default=os.path.join(HERE, '..', '..', 'index.html')); ap.add_argument('--out', default=os.path.join(HERE, 'timeline.html'))
a = ap.parse_args()
font = re.search(r'@font-face\s*\{font-family:"Degular Display";font-weight:500;[^}]*\}', open(a.editor, encoding='utf-8').read()).group(0)
art = open(os.path.join(HERE, 'title-card-art.svg'), encoding='utf-8').read(); art = art[art.index('<svg'):]
page = open(os.path.join(HERE, 'timeline-template.html'), encoding='utf-8').read()
page = page.replace('/*FONT*/', font).replace('<!--ART-->', art).replace('/*CARDJS*/', open(os.path.join(HERE, 'title-card.js'), encoding='utf-8').read())
open(a.out, 'w', encoding='utf-8').write(page); print(a.out, len(page), 'bytes')
