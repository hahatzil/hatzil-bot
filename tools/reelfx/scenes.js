// Photo-per-sentence reels. The bot injects window.REEL = {scenes: [{img, text}], tag, ticker: [..]} before load
// (see bot/scene_reel.py). Without it (local preview) the page shows placeholder photos.
const REEL = window.REEL || { tag: 'בדיקה', ticker: ['שורה ראשונה', 'שורה שנייה'],
  scenes: [{ img: '', text: 'משפט ראשון לבדיקה' }, { img: '', text: 'משפט שני, קצת יותר ארוך מהראשון' }, { img: '', text: 'פאנץ׳' }] };
// each sentence stays long enough to read: ~1.9s + 45ms per character, capped
const DUR = REEL.scenes.map(s => Math.min(3.8, 1.9 + 0.045 * s.text.length));
const CUTS = DUR.reduce((a, d) => [...a, a[a.length - 1] + d], [0]);   // scene i runs CUTS[i]..CUTS[i+1]
function sceneAt(t) { let k = 0; CUTS.slice(0, -1).forEach((c, i) => { if (t >= c) k = i; }); return k; }
function buildPhotos(parent, cls = 'ph') {
  REEL.scenes.forEach((s, i) => {
    const el = document.createElement('div');
    el.className = cls;
    el.style.backgroundImage = s.img ? `url("${s.img}")` : `linear-gradient(${40 + i * 70}deg,#8a8f96,#4a4f57)`;
    parent.appendChild(el);
  });
  return [...parent.children];
}
