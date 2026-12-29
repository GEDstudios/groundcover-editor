(() => {
  const dpr = () => window.devicePixelRatio || 1;
  const P = HTMLCanvasElement.prototype;
  for (const [prop, client] of [['width', 'clientWidth'], ['height', 'clientHeight']]) {
    const d = Object.getOwnPropertyDescriptor(P, prop);
    Object.defineProperty(P, prop, {
      configurable: true, enumerable: d.enumerable, get() { return d.get.call(this); },
      set(v) {
        const c = Math.round(this[client]);
        if (dpr() > 1 && c > 0 && Math.abs(Math.round(v) - c) <= 2) v = Math.round(c * dpr());
        d.set.call(this, v);
      }
    });
  }
})();
