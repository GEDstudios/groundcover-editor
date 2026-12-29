"""python3 mkfind.py OUT.js 'text1' 'text2' ... -> a probe eval that returns, per text, the rects (CSS px) of the
innermost visible elements whose own text equals it (or starts with it, for texts ending in '*')."""
import json, sys
texts = sys.argv[2:]
js = """() => { const want = %s; const out = {};
  const all = [...document.querySelectorAll('body *')];
  for (const w of want) { const pre = w.endsWith('*'); const t = pre ? w.slice(0, -1) : w; const hits = [];
    for (const el of all) { const s = (el.innerText || el.textContent || '').trim(); if (!(pre ? s.startsWith(t) : s === t)) continue;
      if ([...el.children].some(c => { const s2 = (c.innerText || c.textContent || '').trim(); return pre ? s2.startsWith(t) : s2 === t; })) continue;
      const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) continue;
      hits.push([Math.round(r.left*10)/10, Math.round(r.top*10)/10, Math.round(r.width*10)/10, Math.round(r.height*10)/10, el.tagName]); }
    out[w] = hits.slice(0, 6); }
  const m = window.__measure ? window.__measure() : null;
  return JSON.stringify(out); }""" % json.dumps(texts)
open(sys.argv[1], 'w').write(js)
