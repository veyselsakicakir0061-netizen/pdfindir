// Arka plandaki gök haritası. İndirme sürerken yıldızlar hızlanır.
const Gok = (() => {
  const c = document.getElementById('gok'), x = c.getContext('2d');
  let en, boy, y = [], hiz = 1, hedef = 1, renk = '170,196,255', sakin = matchMedia('(prefers-reduced-motion:reduce)').matches;
  function kur() {
    const o = Math.min(devicePixelRatio || 1, 1.5);
    en = innerWidth; boy = innerHeight; c.width = en * o; c.height = boy * o; x.setTransform(o, 0, 0, o, 0, 0);
    const n = Math.min(95, Math.round(en * boy / 13000));
    y = Array.from({ length: n }, () => ({ x: Math.random() * en, y: Math.random() * boy, r: Math.random() * 1.3 + .4, a: Math.random() * 6.28, h: Math.random() * .12 + .03 }));
    if (sakin) ciz();
  }
  function ciz() {
    x.clearRect(0, 0, en, boy);
    hiz += (hedef - hiz) * .03;
    for (const p of y) {
      p.x += Math.cos(p.a) * p.h * hiz; p.y += (Math.sin(p.a) * p.h + (hiz - 1) * .05) * hiz;
      if (p.x < 0) p.x = en; if (p.x > en) p.x = 0; if (p.y < 0) p.y = boy; if (p.y > boy) p.y = 0;
      x.fillStyle = `rgba(${renk},.6)`; x.beginPath(); x.arc(p.x, p.y, p.r, 0, 7); x.fill();
    }
    x.lineWidth = .7;
    for (let i = 0; i < y.length; i++) for (let j = i + 1; j < y.length; j++) {
      const u = Math.hypot(y[i].x - y[j].x, y[i].y - y[j].y);
      if (u < 105) { x.strokeStyle = `rgba(${renk},${(1 - u / 105) * .2})`; x.beginPath(); x.moveTo(y[i].x, y[i].y); x.lineTo(y[j].x, y[j].y); x.stroke(); }
    }
  }
  let son = 0;
  function dongu(t) { if (t - son > 32) { son = t; ciz(); } requestAnimationFrame(dongu); }
  addEventListener('resize', kur); kur();
  if (!sakin) requestAnimationFrame(dongu);
  return { calis: v => hedef = v ? 5 : 1, tema: () => { renk = getComputedStyle(document.documentElement).getPropertyValue('--yildiz').trim(); if (sakin) ciz(); } };
})();
