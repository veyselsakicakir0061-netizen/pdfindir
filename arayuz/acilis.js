/* Açılış ekranı: kapalı kitap açılır, sayfaları çevrilir, uygulama gelir. Tıklama ya da tuş geçer. */
const Acilis = (() => {
  const e = document.getElementById('acilis'), EN_AZ = 2500, EN_COK = 8000;
  let hazir = false, sure = false, z = [];
  function kapat() {
    if (e.hidden || e.classList.contains('bitti')) return;
    z.forEach(clearTimeout); e.classList.add('bitti');
    z = [setTimeout(() => { e.hidden = true; }, 480)];
  }
  function oynat() {
    z.forEach(clearTimeout); sure = false;
    e.hidden = true; e.classList.remove('bitti'); void e.offsetWidth; e.hidden = false; // canlandırma baştan başlar
    z = [setTimeout(() => { sure = true; if (hazir) kapat(); }, EN_AZ), setTimeout(kapat, EN_COK)]; // uygulama gecikse de ekranda kalmaz
  }
  e.addEventListener('click', () => hazir && kapat());
  addEventListener('keydown', o => { if (hazir && !e.hidden) { o.preventDefault(); o.stopPropagation(); kapat(); } }, true);
  oynat();
  return { oynat, hazir() { hazir = true; if (sure) kapat(); } };
})();
