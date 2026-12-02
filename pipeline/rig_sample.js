// Compile the cursor rig from build/cursor_steps.json and sample one state per output frame -> build/cursor_states.json
// Travel = Balanced; press = Fun (pressTilt 27, push 4, hold 0.1) unless project.json cursor says otherwise.
//   node rig_sample.js      (GC_PROJECT = project folder)
const { CursorRig, CURSOR_PRESETS } = require('./rig.js');
const fs = require('fs'), path = require('path');
const DIR = process.env.GC_PROJECT || process.cwd();
const PJ = JSON.parse(fs.readFileSync(path.join(DIR, 'project.json')));
const D = JSON.parse(fs.readFileSync(path.join(DIR, 'build', 'cursor_steps.json')));
const c = PJ.cursor || {};
const P = { ...CURSOR_PRESETS[c.travel || 'balanced'], moveEase: '0, 0, 1, 1' };
if ((c.press || 'fun') === 'fun') Object.assign(P, { pressTilt: 27, push: 4, clickHold: 0.1 });
if (c.fill) P.fill = c.fill; if (c.stroke) P.stroke = c.stroke;
const rig = CursorRig.create(D.steps, P);
const want = D.intended.map(x => +x[0].toFixed(3)), got = rig.presses.map(p => +p[0].toFixed(3));
console.log('presses', JSON.stringify(got)); console.log('intended', JSON.stringify(want));
if (want.length !== got.length || want.some((w, i) => Math.abs(w - got[i]) > 1 / 120)) { console.error('PRESS TIMES DO NOT MATCH'); process.exit(1); }
const out = []; let maxdev = 0;
for (let n = 0; n < D.path.length; n++) { const s = rig.state(n / 60), p = D.path[n]; maxdev = Math.max(maxdev, Math.hypot(s.x - p[2], s.y - p[3]));
  out.push([+s.x.toFixed(3), +s.y.toFixed(3), +s.tipX.toFixed(3), +s.tipY.toFixed(3), +s.rot.toFixed(5), +s.press.toFixed(4)]); }
fs.writeFileSync(path.join(DIR, 'build', 'cursor_states.json'), JSON.stringify(out));
console.log('frames', out.length, 'max deviation from path (stage units)', maxdev.toFixed(3));
