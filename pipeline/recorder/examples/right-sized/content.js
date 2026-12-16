// Content overrides for the "Right-Sized by Default" re-record: the page shows the original video's wording and
// figures (two decimals, "vs original", "Desired impact", the original's panels), styling left as the app draws it.
(() => {
  if (window.__gcContent) return;
  window.__gcContent = true;

  const VALUE = {          // app's rounded figure -> the original's figure
    '-$850.6': '-$850.59', '-$85.4': '-$85.37', '-$936': '-$935.96', '$0': '$0',
    '$52.1': '$52.14', '-$188.1': '-$188.05', '$41.1': '$41.11', '-$152.5': '-$152.54',
  };
  const HEADER = {
    'CPU request': 'CPU request (original → desired)',
    'Memory request': 'Memory request (original → desired)',
    'Cost ($/mo)': 'Cost',
  };
  const HIDE_PANELS = ['CPU pressure', 'Node neighborhood CPU', 'Memory pressure', 'Node neighborhood memory'];


  const leaves = (root, pred) => {
    const out = [];
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) if (pred(n)) out.push(n);
    return out;
  };
  const setText = (node, t) => { if (node.nodeValue !== t) node.nodeValue = t; };
  const hide = el => { if (el && el.style.display !== 'none') el.style.setProperty('display', 'none', 'important'); };

  function subline(container, pct) {
    // hide the app's own sub-line and show "-N% vs original" in a twin element right after it
    if (!container) return;
    hide(container);
    let mine = container.nextElementSibling;
    if (!mine || mine.dataset.gc !== 'sub') {
      mine = document.createElement('div'); mine.dataset.gc = 'sub'; mine.className = container.className;
      container.after(mine);
    }
    const html = pct > 0 ? `<span class="text-success-solid-default">-${pct}%</span> vs original` : '0% vs original';
    if (mine.innerHTML !== html) mine.innerHTML = html;
  }

  function cards() {
    for (const card of document.querySelectorAll('[role=listitem][aria-label], [data-gc-card]')) {
      const label = card.getAttribute('aria-label');
      const big = [...card.querySelectorAll('span')].find(s => /^5\d(\.\d+)?px$/.test(s.style.fontSize) || parseFloat(s.style.fontSize) > 40);
      if (!big) continue;
      const unit = big.nextElementSibling && big.nextElementSibling.tagName === 'SPAN' ? big.nextElementSibling : null;
      const sub = big.parentElement && big.parentElement.nextElementSibling;
      const tn = [...big.childNodes].find(n => n.nodeType === 3);
      if (label === 'Under-provisioned') {
        const m = unit && unit.textContent.match(/of\s+(\d+)/);
        if (m && tn) setText(tn, m[1]);
        if (m) { unit.dataset.gcTotal = m[1]; }
        hide(unit); if (sub) sub.style.setProperty('visibility', 'hidden', 'important');
        continue;
      }
      if (tn && VALUE[tn.nodeValue.trim()] !== undefined) setText(tn, VALUE[tn.nodeValue.trim()]);
      if (unit && /\/\s*mo/.test(unit.textContent)) hide(unit);
      if (!sub) continue;
      if (sub.dataset.gc) continue;
      const own = sub.textContent;
      if (['CPU request', 'Memory request', 'Cost'].includes(label)) { sub.style.setProperty('visibility', 'hidden', 'important'); continue; }
      const m = own.match(/(\d+(?:\.\d+)?)%/);
      if (m) subline(sub, Math.round(parseFloat(m[1])));
    }
    for (const n of leaves(document.body, n => n.nodeValue.trim() === 'Total if all applied')) setText(n, 'Desired impact');
  }

  function table() {
    for (const h of document.querySelectorAll('[role=columnheader]')) {
      for (const n of leaves(h, n => HEADER[n.nodeValue.trim()] !== undefined)) setText(n, HEADER[n.nodeValue.trim()]);
    }
    for (const n of leaves(document.body, n => n.nodeValue.startsWith('Original cost:'))) setText(n, n.nodeValue.replace('Original cost:', 'Original:'));
    // "Showing 65 of 65" -> "Showing 65 out of 65"
    for (const n of leaves(document.body, n => n.nodeValue.trim() === 'of')) {
      const p = n.parentElement && n.parentElement.parentElement;
      if (p && /^Showing/.test(p.textContent.trim())) setText(n, n.nodeValue.replace('of', 'out of'));
    }
  }

  function panels() {
    for (const h of document.querySelectorAll('h3')) {
      const t = h.textContent.trim();
      if (!HIDE_PANELS.some(p => t.startsWith(p))) continue;
      let el = h;
      while (el.parentElement && !(el.parentElement.className || '').toString().includes('grid-cols-2')) el = el.parentElement;
      if (el.parentElement) hide(el);
    }
  }

  function org() {
    for (const n of leaves(document.body, n => n.nodeValue.trim() === 'groundcover')) {
      const r = n.parentElement.getBoundingClientRect();
      if (r.top < 70 && r.left < 260) setText(n, n.nodeValue.replace('groundcover', 'demo'));
    }
  }



  function facets() {
    for (const h of document.querySelectorAll('h3')) {
      const t = h.textContent.trim();
      if (t !== 'Learning' && t !== 'Bounded by') continue;
      const f = h.closest('[class*="group/facet"]:not(h3)') || h.parentElement;
      hide(f);
    }
  }




  function tooltips() {
    // the original's impact tooltip wording: "Net savings / CPU savings / Memory savings"
    for (const tip of document.querySelectorAll('[role=tooltip]')) {
      for (const n of leaves(tip, n => /^(Impact|CPU|Memory): [-+]?\$/.test(n.nodeValue.trim()))) {
        const m = n.nodeValue.trim().match(/^(Impact|CPU|Memory): ([-+]?)\$([\d.,]+)/);
        const label = { Impact: 'Net savings', CPU: 'CPU savings', Memory: 'Memory savings' }[m[1]];
        setText(n, `${label}: $${m[3]}`);
      }
    }
  }

  function pickerTimes() {
    // From/To show the original's whole seconds (the range the original page had computed)
    const ins = [...document.querySelectorAll('input')].filter(i => /^2026-11-0\d \d\d:\d\d:\d\d$/.test(i.value));
    if (ins.length < 2) return;
    const [from, to] = ins;
    let want = null;
    if (from.value.startsWith('2026-11-05 05:33:')) want = ['2026-11-05 05:33:43', '2026-11-05 17:33:43'];
    else if (from.value.startsWith('2026-11-03 17:33:') || from.value.startsWith('2026-11-03 17:34:')) want = ['2026-11-03 17:33:51', '2026-11-05 17:33:51'];
    if (!want) return;
    const set = (el, v) => { if (el.value !== v) { const d = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value'); d.set.call(el, v); } };
    set(from, want[0]); set(to, want[1]);
  }



  function tipTriggers() {
    // hover tooltips open only on the original's beats (window.__gcTip), not on the app's own hover delay
    for (const e of document.querySelectorAll('[data-field="est_monthly_impact_usd"] [tabindex], span.cursor-help')) {
      if (e.style.pointerEvents !== 'none') e.style.setProperty('pointer-events', 'none', 'important');
    }
  }

  function availColumns() {
    // the original's Available tab always lists "Avg replicas"; the app drops it when switching tabs
    const u = new URL(location.href);
    if (u.searchParams.get('selectedTab') !== 'available') return;
    const cols = u.searchParams.get('columns');
    if (!cols || cols.split(',').includes('avg_replicas')) return;
    u.searchParams.set('columns', cols + ',avg_replicas');
    history.replaceState(history.state, '', u.toString());
    window.dispatchEvent(new PopStateEvent('popstate', { state: history.state }));
  }






  // open / close a hover tooltip on a given beat (keyboard-focus path of the same tooltip, no hover delay)
  window.__gcTip = (text, on) => {
    const leaf = [...document.querySelectorAll('span,div,h3')].find(e => e.childElementCount === 0 && e.textContent.trim() === text && e.getBoundingClientRect().width > 0);
    if (!leaf) return 'no ' + text;
    const trig = leaf.closest('[tabindex]') || leaf;
    if (on) {
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', bubbles: true }));
      document.dispatchEvent(new KeyboardEvent('keyup', { key: 'Tab', bubbles: true }));
      trig.focus({ preventScroll: true });
      return 'on ' + text;
    }
    trig.blur();
    return 'off ' + text;
  };

  let queued = false;
  function apply() {
    queued = false;
    try {
      org(); tooltips(); tipTriggers();
      if (location.pathname.startsWith('/autonomous')) { availColumns(); cards(); table(); facets(); }
      if (location.pathname.startsWith('/workloads')) { cards(); panels(); pickerTimes(); }
    } catch (e) { console.warn('[gc-content]', e); }
  }
  // run in a microtask, so overrides land before the next paint even when no animation frames are produced
  let runs = 0;
  const kick = () => { if (!queued && runs < 400) { queued = true; runs++; queueMicrotask(apply); } };
  setInterval(() => { runs = 0; }, 50);
  const start = () => {
    new MutationObserver(kick).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['value', 'aria-expanded', 'data-state'] });
    kick();
  };
  if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
})();
