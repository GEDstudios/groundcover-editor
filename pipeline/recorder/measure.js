() => {
  const R = e => { if (!e) return null; const r = e.getBoundingClientRect(); return [Math.round(r.x*10)/10, Math.round(r.y*10)/10, Math.round(r.width*10)/10, Math.round(r.height*10)/10]; };
  const leafByText = (t, root=document) => [...root.querySelectorAll('span,div,a,button,p,h3,label')].filter(e => e.childElementCount === 0 && e.textContent.trim() === t && e.getBoundingClientRect().width > 0);
  const out = {};
  out.tabs = {}; for (const t of ['All','Available','Optimized']) { const e = leafByText(t).find(e => e.getBoundingClientRect().y < 140 && e.getBoundingClientRect().x > 200); out.tabs[t] = R(e); }
  out.rows = [...document.querySelectorAll('.group\\/row')].map(r => {
    const name = r.querySelector('[data-slot="workload-name"]');
    const ns = name && name.parentElement && name.parentElement.children[1];
    const imp = r.querySelector('[data-field="est_monthly_impact_usd"] span span') || r.querySelector('[data-field="est_monthly_impact_usd"]');
    const sw = r.querySelector('[role="switch"], input[type="checkbox"]');
    const swv = sw && (sw.closest('label') || sw);
    return {row: R(r), name: name && name.textContent, ns: ns && ns.textContent, nameR: R(name), imp: imp && imp.textContent, impR: R(imp), sw: R(swv)};
  });
  out.headers = [...document.querySelectorAll('.group\\/header')].map(h => [h.textContent.trim(), R(h)]);
  out.cards = [...document.querySelectorAll('[role=listitem][aria-label]')].map(c => [c.getAttribute('aria-label'), R(c)]);
  out.plots = [...document.querySelectorAll('rect[data-testid="plot-area"]')].map(p => { const svg = p.ownerSVGElement; const b = svg.getBoundingClientRect();
    let h = svg; let title = ''; for (let i = 0; i < 12 && h; i++) { const t = h.querySelector && h.querySelector('h3'); if (t) { title = t.textContent.trim(); break; } h = h.parentElement; }
    return [title, [b.x + (+p.getAttribute('x')), b.y + (+p.getAttribute('y')), +p.getAttribute('width'), +p.getAttribute('height')], svg.getAttribute('aria-label')]; });
  out.legend = [...document.querySelectorAll('[data-legend-item]')].map(d => { let h = d; let title = ''; for (let i = 0; i < 12 && h; i++) { const t = h.querySelector && h.querySelector('h3'); if (t) { title = t.textContent.trim(); break; } h = h.parentElement; }
    return [title, d.dataset.series, R(d.querySelector('[data-legend-item-text]')), R(d.querySelector('[data-slot=checkbox-box]'))]; });
  out.titles = [...document.querySelectorAll('span.cursor-help')].map(s => [s.textContent.trim(), R(s)]);
  const sw = [...document.querySelectorAll('[role=switch], input[type=checkbox]')].map(s => [R(s.closest('label') || s), s.getAttribute('aria-label')]);
  out.switches = sw.filter(s => s[0] && s[0][1] < 140);
  out.picker = R(leafByText('Last 12 hours')[0] || leafByText('Last 2 days')[0] || leafByText('Last 1 day')[0]);
  out.pickerBtn = R((leafByText('Last 12 hours')[0] || leafByText('Last 2 days')[0] || leafByText('Last 1 day')[0] || document.body).closest('button'));
  out.list = ['Last 1 minute','Last 5 minutes','Last 15 minutes','Last 30 minutes','Last hour','Last 3 hours','Last 6 hours','Last 12 hours','Last 1 day','Last 2 days','Last 7 days'].map(t => [t, R(leafByText(t).find(e => e.getBoundingClientRect().y > 50))]);
  out.ns = ['party-shop','party-shop-auto','cake-api'].map(t => [t, leafByText(t).map(R)]);
  out.impactCard = R(leafByText('Impact').find(e => e.getBoundingClientRect().y < 260));
  out.autoInfra = leafByText('Auto Infra').map(R);
  out.vw = [innerWidth, innerHeight];
  out.cells = [...document.querySelectorAll('.group\\/row')].map(r => {
    const name = r.querySelector('[data-slot="workload-name"]');
    const f = k => { const c = r.querySelector('[data-field="' + k + '"]'); return c ? [c.innerText.trim().replace(/\n/g,' | '), R(c), [...c.querySelectorAll('[tabindex], span')].filter(e=>e.getBoundingClientRect().width>0).slice(0,4).map(e=>[e.tagName, e.textContent.trim().slice(0,40), R(e)])] : null; };
    return {name: name && name.textContent, cpu: f('cpu_request'), mem: f('memory_request'), cost: f('est_monthly_cost_usd'), imp: f('est_monthly_impact_usd')};
  });
  out.labels = ['CPU request','Memory request','Cost','Impact','Current impact','Available impact','Total impact','Under-provisioned','Under provisioned','Resources','CPU usage','Memory usage','Node CPU utilization','Request','Desired request'].map(t => [t, leafByText(t).map(e => [R(e), R(e.closest('[role=listitem]') || e.parentElement.parentElement)])]);
  out.chips = [...document.querySelectorAll('span,div,button')].filter(e => e.childElementCount === 0 && /full-loop-demo|demo cluster/.test(e.textContent) && e.getBoundingClientRect().width > 0).map(e => [e.textContent.trim(), R(e)]);
  out.tooltip = [...document.querySelectorAll('[role=tooltip], [data-radix-popper-content-wrapper], [data-side]')].filter(e => e.getBoundingClientRect().width > 0).map(e => [e.innerText.trim().slice(0,200), R(e)]);
  out.bignums = [...document.querySelectorAll('span,div,p')].filter(e => e.childElementCount <= 2 && /^-?\$[\d,.]+|^\d+(\.\d+)?\s?(mCPU|MiB|cores?|GiB)/.test(e.textContent.trim()) && e.getBoundingClientRect().y < 330 && parseFloat(getComputedStyle(e).fontSize) >= 20).map(e => [e.textContent.trim(), R(e), getComputedStyle(e).fontSize]);
  return out;
}