// Shared helpers for reel pages. Everything is a pure function of t, so frames render deterministically.
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const prog = (t, t0, d) => clamp((t - t0) / d);
const easeOut = x => 1 - Math.pow(1 - x, 3);
const easeOutBack = x => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); };
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
function pop(el, t, t0, d = 0.28, from = 0.6) {      // scale-in with a little overshoot
  const p = prog(t, t0, d);
  el.style.opacity = p > 0 ? 1 : 0;
  el.style.transform = `scale(${from + (1 - from) * easeOutBack(p)})`;
}
function slide(el, t, t0, d = 0.35, dx = 0, dy = 60) {
  const p = easeOut(prog(t, t0, d));
  el.style.opacity = p;
  el.style.transform = `translate(${dx * (1 - p)}px, ${dy * (1 - p)}px)`;
}
function fmtTime(sec) { sec = Math.max(0, Math.floor(sec)); return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`; }
