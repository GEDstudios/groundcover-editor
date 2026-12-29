// The old video's workspace switcher read "demo" (the tenant); today's app shows the org name. Display only.
(() => {
  const fix = () => {
    for (const el of document.querySelectorAll('span,div,p,button')) {
      if (el.childElementCount === 0 && el.textContent === 'groundcover') {
        const r = el.getBoundingClientRect();
        if (r.top < 60 && r.left < 200 && r.width > 0) el.textContent = 'demo';
      }
    }
  };
  new MutationObserver(fix).observe(document, {subtree: true, childList: true, characterData: true});
})();
