// =====================================================================================================
// groundcover title card: the landscape title card, animated like the landscape outro (V3.aep "Main"),
// with the title set in Degular Display Medium and brought in line by line.
// The pose is a pure function of time, so any frame renders exactly and frames can render out of order.
//
//   TitleCard.init(svgRoot)            the <svg id="card"> built from title-card-art.svg
//   TitleCard.setTitle(text)           "Line one\nLine two", or one string to break into balanced lines
//   TitleCard.seek(t)                  pose the card at t seconds (card clock)
//   TitleCard.lakeBottom(t)            design px: the next clip shows fully below this line (see EXIT)
//   TitleCard.T                        the timeline constants; TitleCard.total. The card is silent: no pops
//
// Design units: 1920 × 1080. Every distance and time below is measured from the landscape's own keyframes
// in the editor's SCENE_DATA, except the text, which follows the skill's text rules.
// =====================================================================================================
const TitleCard = (() => {
  /* ---------- curves ---------- */
  const bz = (x1, y1, x2, y2) => x => {
    if (x <= 0) return 0; if (x >= 1) return 1; let lo = 0, hi = 1;
    for (let i = 0; i < 40; i++) { const m = (lo + hi) / 2, b = 3 * (1 - m) * (1 - m) * m * x1 + 3 * (1 - m) * m * m * x2 + m * m * m; if (b < x) lo = m; else hi = m; }
    const u = (lo + hi) / 2; return 3 * (1 - u) * (1 - u) * u * y1 + 3 * (1 - u) * u * u * y2 + u * u * u;
  };
  const ENTER = bz(0, 0, 0, 1), UNFURL = bz(0.46, 0, 0.2, 1);
  const prog = (t, a, d) => Math.max(0, Math.min(1, (t - a) / d));
  // keyframe track: [[t, v], ...] with the curve of each segment: [[t0, v0, curve], [t1, v1, curve], ..., [tn, vn]]
  const track = K => t => {
    if (t <= K[0][0]) return K[0][1]; const n = K.length; if (t >= K[n - 1][0]) return K[n - 1][1];
    let i = 0; while (t > K[i + 1][0]) i++; const [t0, v0, c] = K[i], [t1, v1] = K[i + 1];
    return v0 + (v1 - v0) * c((t - t0) / (t1 - t0));
  };

  /* ---------- the timeline (card seconds) ---------- */
  const T = {
    // the landscape's own times, 0.78 s earlier: the card starts as the back hill's crest enters at the frame's bottom edge,
    // so it is already moving on the first frame
    RISE: -0.18,         // water and hills start rising (the landscape's Ocean and Mountains), just before the card starts
    LANDED: 1.42,        // their big move has landed; a 1.2 s settle follows to 2.62
    SETTLED: 2.62,
    SUN: 0.02,           // the sun glow starts rising (Ellipse 8571), lands 3.42 and keeps drifting up
    BLOOM: 1.22,         // the flower opens
    TEXT: 1.42,          // first title line, on the frame the landscape lands
    STAGGER: 6 / 60,     // 6 frames between lines
    TEXT_DUR: 50 / 60,   // each line rises 1.5 × its font size for 0.83 s on cubic-bezier(0, 0, 0, 1)
    EXIT: 242 / 60,      // 4.03 s, on a whole frame; the art is the pose on this frame.          // everything but the sky scrolls up; the next clip rises in under the lake's edge
    EXIT_DUR: 1.70,
  };
  const FS = 129.5, LEAD = 117, CAP = 0.62 * FS, CENTER_X = 961.5, CENTER_Y = 450.45, MAX_W = 1600, RISE_TEXT = 1.5 * FS;   // the reference's measured layout

  // water (and everything on it: its reflection, the lily pads, the flower): Ocean py, 1992.6 → 828.9 → 783.7, as offsets
  const waterIn = track([[T.RISE, 1208.9, bz(0.001, 0, 0, 0.899)], [T.LANDED, 45.2, bz(0.309, 0.601, 0.642, 1)], [T.SETTLED, 0]]);
  // hills, back to front: the Mountains precomp's three layers, with their own parallax
  const hillIn = {
    hillBack: track([[T.RISE, 471.9, bz(0.001, 0, 0, 0.871)], [T.LANDED, 20.4, bz(0.309, 0.662, 0.642, 1)], [T.SETTLED, 0]]),
    hillMid: track([[T.RISE, 572.0, bz(0.001, 0, 0, 0.872)], [T.LANDED, 21.9, bz(0.309, 0.748, 0.642, 1)], [T.SETTLED, 0]]),
    hillFront: track([[T.RISE, 832.0, bz(0.001, 0, 0, 0.873)], [T.LANDED, 25.7, bz(0.309, 0.927, 0.642, 1)], [T.SETTLED, 0]]),
  };
  // sun: 1761.5 → 897.5 by 3.42 s, then keeps rising slowly (897.5 → 710.5 by 12.18 s); the art is its pose at EXIT
  const sunRaw = track([[T.SUN, 1761.5, bz(0.001, 0, 0, 0.681)], [3.42, 897.5, bz(0.168, 0.639, 0.829, 0.4)], [12.18, 710.5]]);
  // lily pads: slide in for 3.2 s on the Enter curve, then drift sideways; the art is their pose at EXIT
  const PADS = {
    padB: { from: -598, at: 0.02, drift: 19.77 },   // Lilly 2: the big pad in front, from the left
    padA: { from: -598, at: 0.58, drift: 14.12 },   // Lilly 3: the pad by the flower, from the left
    padC: { from: 314, at: 0.54, drift: 9.89 },     // Lilly 1: the far pad, from the right
  };
  const FLOWER_DRIFT = 15.54;
  // the flower: petals open from one point at its foot (the flower precomp's nulls), the reflection 0.2 s later
  const O = [376.7, 1021.3];
  const PETALS = {
    petalBM: { base: [376.7, 1002.7], grow: 1.6, rot: 0, turn: 0 },
    petalBMtop: { base: [376.7, 1002.7], grow: 1.6, rot: 0, turn: 0 },
    petalBR: { base: [382.2, 1004.7], grow: 2.0, rot: -34, turn: 2.8 },
    petalBL: { base: [370.6, 1004.7], grow: 2.0, rot: 34, turn: 2.8 },
    petalFR: { base: [379.5, 1021.3], grow: 1.6, rot: -47, turn: 2.0 },
    petalFL: { base: [375.1, 1021.3], grow: 1.6, rot: 47, turn: 2.0 },
    petalFM: { base: [376.7, 1021.3], grow: 1.6, rot: 0, turn: 0 },
  };
  const S0 = 1 / 8.5;   // the petals' nulls grow from 1 to 8.5
  // the exit: the landscape intro's (Logo 430 → −4891, Ellipse 8571 → −4360, Ocean 783.7 → −1376.8, over 1.7 s)
  const textOut = t => -5321.2 * bz(1, 0, 0.919, 0.572)(prog(t, T.EXIT, T.EXIT_DUR));
  const sunOut = t => -5071.2 * bz(1, 0.03, 0.919, 0.551)(prog(t, T.EXIT, T.EXIT_DUR));
  const waterOut = t => -2160.5 * bz(1, 0, 0.727, 0.409)(prog(t, T.EXIT + 0.05, T.EXIT_DUR));
  const LAKE_BOTTOM = 888.196 + 823.608, LAKE_BAND = 640;

  // the middle and front hills' bottom edges and how their slopes continue (title-card-art.svg's skirts)
  const EDGE = {
    Mid: { y: 917.063, L: [674.1, 917.063], dl: [-101.255, 45.81], R: [1572.29, 917.063], dr: [80.38, 16.735] },
    Front: { y: 917.326, L: [-188, 917.326], dl: [-56.907, 49.669], R: [1207.62, 917.326], dr: [49.23, 11.427] },
  };
  let svg = null, el = {}, lines = [], measure = null;
  const NS = 'http://www.w3.org/2000/svg';

  function init(root) {
    svg = root; el = {};
    for (const id of ['sun', 'water', 'reflection', 'hillBack', 'hillMid', 'hillFront', 'padA', 'padB', 'padC', 'flowerRide', 'flowerReflection', 'title', 'skirtBack', 'skirtMid', 'skirtFront', 'aboveBackRect', 'aboveMidRect', 'aboveFrontRect', ...Object.keys(PETALS)]) el[id] = svg.getElementById(id);
    for (const k of ['Mid', 'Front']) {   // an outline along the skirt's edge on the lake, drawn just after the skirt
      const p = document.createElementNS(NS, 'path'); p.setAttribute('stroke', '#101828'); p.setAttribute('stroke-width', '0.391505');
      p.setAttribute('style', 'stroke:#101828;stroke:color(display-p3 0.0627 0.0941 0.1569);stroke-opacity:1;');
      const host = el['skirt' + k].parentNode; host.parentNode.insertBefore(p, host.nextSibling); el['edge' + k] = p;
    }
    const c = document.createElement('canvas').getContext('2d'); c.font = `500 ${FS}px "Degular Display"`;
    measure = s => { const m = c.measureText(s); return m.actualBoundingBoxLeft + m.actualBoundingBoxRight; };
  }

  // one to three centred lines, as balanced as possible, none wider than MAX_W
  function breakLines(text) {
    const words = text.trim().split(/\s+/); let best = null;
    for (let n = 1; n <= Math.min(3, words.length); n++) {
      const tryCut = (from, left) => {
        if (left === 1) { const l = words.slice(from).join(' '); return [[l]]; }
        const out = []; for (let i = from + 1; i <= words.length - left + 1; i++) for (const rest of tryCut(i, left - 1)) out.push([words.slice(from, i).join(' '), ...rest]); return out;
      };
      for (const c of tryCut(0, n)) { const w = Math.max(...c.map(measure)); if (w <= MAX_W && (!best || w < best.w)) best = { c, w }; }
      if (best) return best.c;
    }
    return [text];
  }
  function setTitle(text) {
    lines = (text.includes('\n') ? text.split('\n').map(s => s.trim()).filter(Boolean) : breakLines(text)).slice(0, 3);
    el.title.textContent = '';
    const top = CENTER_Y - (CAP + (lines.length - 1) * LEAD) / 2;
    lines.forEach((s, i) => {
      const t = document.createElementNS(NS, 'text');
      t.setAttribute('x', CENTER_X); t.setAttribute('y', (top + CAP + i * LEAD).toFixed(2)); t.setAttribute('text-anchor', 'middle');
      t.setAttribute('style', `font-family:"Degular Display";font-weight:500;font-size:${FS}px`); t.textContent = s; el.title.appendChild(t);
    });
    return lines;
  }

  const tr = (node, s) => node && node.setAttribute('transform', s);
  const around = (p, r, s) => `translate(${p[0]} ${p[1]}) rotate(${r}) scale(${s}) translate(${-p[0]} ${-p[1]})`;

  function seek(t) {
    const wy = waterIn(t) + waterOut(t);
    tr(el.water, `translate(0 ${wy})`); tr(el.reflection, `translate(0 ${wy})`);
    for (const k in hillIn) { const y = hillIn[k](t) + waterOut(t); tr(el[k], `translate(0 ${y})`); tr(el['skirt' + k.slice(4)], `translate(0 ${y})`); }
    // the hills' skirts continue their slopes downward, each shown only above its own line on the lake, so no gap opens while they rise
    // (the middle and front stop 1px above their own bottom outline, which Chrome draws as a 1px hairline, so at rest it is the art's, untouched)
    for (const [k, y] of [['Back', 888.196], ['Mid', 917.063 - 1], ['Front', 917.326 - 1]]) el['above' + k + 'Rect'].setAttribute('height', 20000 + y + wy);
    // where the middle and front skirts meet the lake, the hill's bottom outline is drawn again (at rest: exactly the art's)
    for (const k of ['Mid', 'Front']) {
      const E = EDGE[k], d = Math.max(0, wy - (hillIn['hill' + k](t) + waterOut(t))), y = E.y - 0.6 + wy;   // inside the 1px the skirt leaves
      el['edge' + k].setAttribute('d', `M${E.L[0] + E.dl[0] / E.dl[1] * d} ${y}H${E.R[0] + E.dr[0] / E.dr[1] * d}`);
      el['edge' + k].style.display = el['skirt' + k].style.display = d > 0.01 ? '' : 'none';   // only while the hill stands above its resting place
    }
    tr(el.sun, `translate(0 ${sunRaw(t) - sunRaw(T.EXIT) + sunOut(t)})`);
    for (const k in PADS) { const p = PADS[k], x = p.from * (1 - ENTER(prog(t, p.at, 3.2))) + p.drift * (t - T.EXIT); tr(el[k], `translate(${x} ${wy})`); }
    // the flower
    const b = t - T.BLOOM, on = b >= 0;
    el.flowerRide.style.display = on ? '' : 'none';
    tr(el.flowerRide, `translate(${FLOWER_DRIFT * (t - T.EXIT)} ${wy})`);
    for (const k in PETALS) {
      const P = PETALS[k], g = ENTER(prog(b, 0, P.grow)), s = S0 + (1 - S0) * g;
      const base = [O[0] + (P.base[0] - O[0]) * g, O[1] + (P.base[1] - O[1]) * g], r = P.turn ? P.rot * (1 - UNFURL(prog(b, 0, P.turn))) : 0;
      tr(el[k], `translate(${base[0] - P.base[0]} ${base[1] - P.base[1]}) ${around(P.base, r, s)}`);
    }
    const rg = ENTER(prog(b, 0.2, 2.0)); tr(el.flowerReflection, around(O, 0, S0 + (1 - S0) * rg));
    // the title: line by line, each a whole line rising 1.5 × its font size, at full opacity
    [...el.title.children].forEach((n, i) => {
      const a = T.TEXT + i * T.STAGGER, p = prog(t, a, T.TEXT_DUR);
      n.style.display = t >= a ? '' : 'none';
      tr(n, `translate(0 ${RISE_TEXT * (1 - ENTER(p)) + textOut(t)})`);
    });
  }
  const lakeBottom = t => LAKE_BOTTOM + waterIn(t) + waterOut(t);
  const total = () => { for (let t = T.EXIT; t < T.EXIT + 3; t += 1 / 240) if (lakeBottom(t) - LAKE_BAND <= 0) return Math.ceil(t * 60) / 60; return T.EXIT + 3; };
  return { init, setTitle, seek, lakeBottom, LAKE_BAND, T, get total() { return total(); }, get lines() { return lines; } };
})();
if (typeof module !== 'undefined') module.exports = TitleCard;
