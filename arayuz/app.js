'use strict';
const $ = (s, k = document) => k.querySelector(s), $$ = (s, k = document) => [...k.querySelectorAll(s)];
const kac = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const ik = (a, s = 'i') => `<svg class="${s}" aria-hidden="true"><use href="#i-${a}"/></svg>`;
let A = {}, D = { liste: [], gun: {}, site: {} }, B = {}, ekran = 'indir', gizli = false, Dosyalar = [];
const T = (s, ...d) => { let m = A.dil === 'en' ? (EN[s] ?? s) : s; d.forEach(x => m = m.replace('%', x)); return m; };

addEventListener('error', e => api('js_hata', `${e.message} ${e.filename}:${e.lineno}`));
addEventListener('unhandledrejection', e => { if (!e.reason?.bilinen) api('js_hata', String(e.reason?.stack || e.reason)); });
async function api(ad, ...a) {
  const r = await window.pywebview.api[ad](...a);
  if (r.ok) return r.v;
  if (ad !== 'js_hata' && ad !== 'durum') tost(T(r.hata), { kotu: true });
  throw Object.assign(new Error(r.hata), { bilinen: true });
}
function tost(metin, { kotu, dugme, is, sure = 5000 } = {}) {
  const t = document.createElement('div'); t.className = 'tost' + (kotu ? ' kotu' : '');
  t.innerHTML = `<span class="esnek">${kac(metin)}</span>` + (dugme ? `<button class="d ana mini">${kac(dugme)}</button>` : '') + `<button class="sim" aria-label="${T('Kapat')}">${ik('x')}</button>`;
  if (dugme) t.children[1].onclick = () => { t.remove(); is(); };
  t.lastChild.onclick = () => t.remove();
  $('#tostlar').append(t); setTimeout(() => t.remove(), dugme ? 14000 : sure);
}
function kutu(govde, tamam, { kotu } = {}) {
  return new Promise(coz => {
    const k = $('#kutu');
    k.innerHTML = `<form method="dialog">${govde}<div class="sira"><button class="d" value="">${T(tamam ? 'Vazgeç' : 'Kapat')}</button>${tamam ? `<button class="d ana" value="1">${kac(tamam)}</button>` : ''}</div></form>`;
    $('form', k).onkeydown = e => { if (e.key === 'Enter' && tamam && e.target.tagName === 'INPUT') { e.preventDefault(); k.close('1'); } };
    k.onclose = () => coz(k.returnValue === '1' ? Object.fromEntries(new FormData($('form', k))) : null);
    k.returnValue = ''; k.showModal();
  });
}
const boyut = b => { if (!b) return '0 KB'; const i = b < 1048576 ? 0 : b < 1073741824 ? 1 : 2; return (b / 1024 ** (i + 1)).toLocaleString(A.dil, { maximumFractionDigits: i ? 1 : 0 }) + ' ' + ['KB', 'MB', 'GB'][i]; };
const adi = ad => ad.split('\\').pop(); // bilgisayardan eklenenlerde ad, tam yoldur
const tarih = s => new Date(s * 1000).toLocaleDateString(A.dil === 'en' ? 'en-GB' : 'tr-TR', { day: 'numeric', month: 'short', year: 'numeric' });
const katla = s => s.replace(/[İIı]/g, 'i').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
const kopyala = async (m, h = '') => { await api('kopyala', m, h); tost(T('Kopyalandı')); };
const mesgul = async (d, f) => { d.disabled = true; try { return await f(); } finally { d.disabled = false; } };

/* ---------- iskelet ---------- */
const EKRAN = { indir: ['İndir', 'indir'], dosyalar: ['Dosyalar', 'dosya'], ara: ['İçinde ara', 'ara'], arastir: ['Araştır', 'kitap'], ozellikler: ['Özellikler', 'liste'], ayarlar: ['Ayarlar', 'ayar'], gizli: ['Gizli', 'kalkan'] };
function menu() {
  $('#menu').innerHTML = Object.entries(EKRAN).filter(([k]) => k !== 'gizli' || gizli).map(([k, [ad, i]]) => `<button data-e="${k}" ${k === ekran ? 'aria-current="page"' : ''}>${ik(i)}<span>${T(ad)}</span>${k === 'indir' ? '<span class="say" hidden></span>' : ''}</button>`).join('');
  $$('#menu button').forEach(b => b.onclick = () => git(b.dataset.e));
}
function git(e) { ekran = e; menu(); $('#ana').scrollTop = 0; ({ indir: ekIndir, dosyalar: ekDosyalar, ara: ekAra, arastir: ekArastir, ozellikler: ekOzellik, ayarlar: ekAyar, gizli: ekGizli })[e](); durumCiz(true); }
const ana = h => $('#ana').innerHTML = h;
const bas = (b, alt, sag = '') => `<div class="bas"><div><h1>${T(b)}</h1><div class="soluk">${alt}</div></div><div class="sira">${sag}</div></div>`;
const ZEMIN = `<svg viewBox="0 0 48 48"><rect x="10" y="10" width="28" height="28"/><rect x="10" y="10" width="28" height="28" transform="rotate(45 24 24)"/><circle cx="24" cy="24" r="8"/></svg>`;
function tema() { document.documentElement.dataset.tema = A.tema; document.documentElement.lang = A.dil; Gok.tema(); }

/* ---------- indir ---------- */
let mod = 'link', bulunan = [], sayfaBulunan = null;
function ekIndir() {
  const cent = Array.from({ length: 48 }, (_, i) => `<path class="cent" d="M89 ${i % 6 ? 12 : 9}v${i % 6 ? 4 : 8}" transform="rotate(${i * 7.5} 89 89)"/>`).join('');
  ana(bas('İndir', T('Dosyalar % klasörüne iner.', `<b>${kac(B.klasor.split('\\').slice(-3).join(' › '))}</b>`), `<button class="d" id="mini">${T('Mini pencere')}</button><button class="d" id="klasor">${T('Klasörü aç')}</button>`) + `
  <section class="kart" id="hedef"><div>
    <div class="sekmeler" style="margin-bottom:13px">${[['link', 'Link'], ['sayfa', 'Sayfada PDF bul'], ['site', 'Sitede PDF ara']].map(([k, a]) => `<button data-m="${k}" aria-pressed="${k === mod}">${T(a)}</button>`).join('')}</div>
    <textarea id="link" aria-label="Link" spellcheck="false"></textarea>
    <input type="text" id="kelime" class="esnek" style="width:100%;margin-top:9px" placeholder="${T('Süzülecek kelime (isteğe bağlı)')}">
    <div class="sira" style="margin-top:12px"><button class="d ana" id="git"></button><button class="d" id="yapistir">${T('Yapıştır')}</button><span class="soluk kucuk" id="ipucu"></span></div>
  </div><div id="kadran"><svg viewBox="0 0 178 178">${cent}<circle class="halka" cx="89" cy="89" r="66"/><rect class="kare" x="48" y="48" width="82" height="82"/><rect class="kare" x="48" y="48" width="82" height="82" style="rotate:45deg;transform-box:fill-box"/><circle class="dolu" cx="89" cy="89" r="66" stroke-dasharray="414.7" stroke-dashoffset="414.7"/></svg><div><strong></strong><span></span></div></div></section>
  <section id="bulunanlar"></section><section class="kart" id="liste"></section>`);
  $$('[data-m]').forEach(b => b.onclick = () => { mod = b.dataset.m; modCiz(); });
  $('#mini').onclick = () => api('widget'); $('#klasor').onclick = () => api('ac', 'klasor');
  $('#yapistir').onclick = async () => { $('#link').value = await navigator.clipboard.readText().catch(() => ''); $('#link').focus(); };
  $('#link').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('#git').click(); } };
  $('#git').onclick = e => mesgul(e.currentTarget, calistir);
  modCiz(); bulCiz();
}
function modCiz() {
  $$('[data-m]').forEach(b => b.setAttribute('aria-pressed', b.dataset.m === mod));
  $('#kelime').hidden = mod !== 'site';
  $('#link').placeholder = T({ link: 'PDF linkini yapıştırın ya da buraya sürükleyin', sayfa: 'İçinde PDF aranacak sayfanın adresi', site: 'Bütün sayfaları gezilecek sitenin adresi' }[mod]);
  $('#git').textContent = T({ link: 'İndir', sayfa: 'PDF\'leri bul', site: 'Aramayı başlat' }[mod]);
  $('#ipucu').textContent = T({ link: 'Google Drive, Google Docs, Dropbox, GitHub ve arXiv linkleri tanınır.', sayfa: '', site: 'En çok 400 sayfa gezilir.' }[mod]);
}
async function calistir() {
  const u = $('#link').value.trim(); if (!u) return $('#link').focus();
  if (mod === 'link') { if (await indir(u)) $('#link').value = ''; }
  else if (mod === 'sayfa') { bulunan = []; sayfaBulunan = null; bulCiz(T('Sayfa okunuyor…')); try { bulunan = await api('sayfada_bul', u); sayfaBulunan = true; } finally { bulCiz(); } }
  else { bulunan = []; sayfaBulunan = null; await api('site_ara', u, $('#kelime').value); D.site = { calisiyor: true, sayfa: 0, bulunan: 0 }; bulCiz(); }
}
async function indir(metin, zorla = false) {
  const s = await api('ekle', metin, zorla), ayni = s.filter(x => x.ayni);
  if (ayni.length && await kutu(`<h2>${T('Bu dosya zaten var')}</h2><p class="sec">${ayni.slice(0, 6).map(x => kac(x.ayni)).join('<br>')}</p><p class="soluk">${T('Yeniden indirilirse ayrı bir kopya olarak kaydedilir.')}</p>`, T('Yine de indir')))
    await api('ekle', ayni.map(x => x.url).join('\n'), true);
  return true;
}
function bulCiz(bekle) {
  const y = $('#bulunanlar'); if (!y) return;
  const s = D.site, siteVar = !sayfaBulunan && (s.calisiyor || s.bitti);
  if (!bekle && !sayfaBulunan && !siteVar) return y.innerHTML = '';
  const secili = new Set($$('#bulunanlar input:not(:checked)').map(i => i.value));
  y.innerHTML = `<div class="kart"><div class="sira"><h2 class="esnek" style="margin:0">${bekle || T('% PDF bulundu', bulunan.length)}</h2>${siteVar && s.calisiyor ? `<button class="d mini" id="dur">${T('Aramayı durdur')}</button>` : ''}${bulunan.length ? `<button class="d ana mini" id="hepsi">${T('Seçilenleri indir')}</button>` : ''}</div>
  ${siteVar ? `<p class="soluk kucuk">${T(s.calisiyor ? '% sayfa gezildi, arama sürüyor.' : 'Arama bitti, % sayfa gezildi.', s.sayfa)} ${s.hata ? `<span class="hata">${T(s.hata)}</span>` : ''}</p>` : ''}
  <div style="max-height:330px;overflow:auto">${bulunan.map(b => `<label class="ind" style="grid-template-columns:22px 1fr"><input type="checkbox" value="${kac(b.url)}" ${secili.has(b.url) ? '' : 'checked'}><span style="min-width:0"><span class="ad" style="display:block">${kac(b.ad)}</span><span class="soluk kucuk ad" style="display:block;font-weight:400">${kac(b.url)}</span></span></label>`).join('')}</div></div>`;
  if ($('#dur')) $('#dur').onclick = () => api('site_dur');
  if ($('#hepsi')) $('#hepsi').onclick = async () => { const l = $$('#bulunanlar input:checked').map(i => i.value); if (l.length) { await indir(l.join('\n')); tost(T('% dosya sıraya eklendi', l.length)); } };
}
const DURUM = { sirada: 'Sırada', duraklatildi: 'Duraklatıldı', wifi: 'Wi-Fi bekleniyor', bitti: 'İndirildi' };
function satir(r) {
  const y = r.boyut ? r.inen / r.boyut : 0, u = (r.ad.match(/\.(\w{2,4})$/)?.[1] || 'pdf').toLowerCase(), s = r.durum;
  const kalan = r.hiz && r.boyut ? Math.round((r.boyut - r.inen) / r.hiz) : 0;
  let alt = r.arama ? T('Link açılmıyor, İnternet Arşivi aranıyor…') : s === 'indiriliyor' ? `${boyut(r.inen)}${r.boyut ? ' / ' + boyut(r.boyut) : ''}${r.hiz ? ` · ${boyut(r.hiz)}/${T('sn')}` : ''}${kalan ? ` · ${kalan > 90 ? T('% dk kaldı', Math.round(kalan / 60)) : T('% sn kaldı', kalan)}` : ''}`
    : s === 'hata' ? `<span class="hata">${kac(T(r.hata))}</span>` : s === 'bekliyor' ? `${kac(T(r.hata))} (${T('%. deneme', r.deneme)})`
      : s === 'bitti' ? `<span class="iyi">${T('İndirildi')}</span> · ${boyut(r.boyut)}${r.ayni ? ` · <span class="hata">${kac(T('% ile aynı içerik', r.ayni))}</span>` : ''}` : T(DURUM[s]) + (r.inen ? ` · ${boyut(r.inen)}` : '');
  if (r.arsiv) alt += ` · ${T('İnternet Arşivi kopyası, %', r.arsiv)}`; else if (r.kaynak) alt += ` · ${r.kaynak}`;
  const d = (i, ik_, ad) => `<button class="sim" data-is="${i}" title="${T(ad)}" aria-label="${T(ad)}">${ik(ik_)}</button>`;
  let dug = '';
  if (s === 'hata') dug = `${r.kod === 'silinmis' ? `<button class="d ana mini" data-is="arsiv">${T('Arşivde ara')}</button>` : r.kod === 'sayfa' ? `<button class="d ana mini" data-is="sayfa">${T('Sayfada PDF bul')}</button>` : ''}<button class="d mini" data-is="devam">${T('Yeniden dene')}</button>`;
  else if (s === 'bitti') dug = `<button class="d mini" data-is="ac">${T('Aç')}</button>`;
  else dug = s === 'duraklatildi' ? d('devam', 'oynat', 'Devam et') : d('duraklat', 'dur', 'Duraklat');
  return `<div class="ind" data-id="${r.id}"><div class="tur ${u}">${r.kod === 'sayfa' ? 'WEB' : kac(u.toUpperCase())}</div><div style="min-width:0"><div class="ad" title="${kac(r.ham)}">${kac(r.ad)}</div>${['bitti', 'hata'].includes(s) ? '' : `<div class="cubuk ${s === 'indiriliyor' && !r.boyut ? 'belirsiz' : ''}"><i style="transform:${r.boyut || s !== 'indiriliyor' ? `scaleX(${y})` : ''}"></i></div>`}<div class="soluk kucuk">${alt}</div></div><div class="sira">${dug}${d('kaldir', 'x', s === 'bitti' || s === 'hata' ? 'Listeden kaldır' : 'İptal et')}</div></div>`;
}
let sonListe = '';
function listeCiz(zorla) {
  const y = $('#liste'); if (!y) return;
  const h = D.liste.map(satir).join('') || `<div class="bos">${ZEMIN}<p>${T('Henüz indirme yok. Yukarıya bir link yapıştırın.')}</p></div>`;
  if (h === sonListe && !zorla) return; sonListe = h;
  const odak = document.activeElement?.closest?.('.ind') && [document.activeElement.closest('.ind').dataset.id, document.activeElement.dataset.is];
  y.innerHTML = h;
  if (odak) $(`[data-id="${odak[0]}"] [data-is="${odak[1]}"]`)?.focus();
}
document.addEventListener('click', async e => {
  const b = e.target.closest('#liste [data-is]'); if (!b) return;
  const r = D.liste.find(x => x.id === b.closest('.ind').dataset.id); if (!r) return;
  const is = b.dataset.is;
  if (is === 'ac') return dosyaAc(r.dosya);
  if (is === 'sayfa') { mod = 'sayfa'; modCiz(); $('#link').value = r.ham; return $('#git').click(); }
  if (is === 'arsiv') return mesgul(b, async () => { tost(T('İnternet Arşivi aranıyor…')); const a = await api('arsiv', r.url); await indir(a.url, true); await api('kaldir', r.id); tost(T('% tarihli kopya bulundu, indiriliyor.', a.tarih)); });
  if (is === 'kaldir' && !['bitti', 'hata'].includes(r.durum) && r.inen && !await kutu(`<h2>${T('İndirme iptal edilsin mi?')}</h2><p class="sec">${kac(r.ad)}</p>`, T('İptal et'))) return;
  await api(is, r.id); await yenile();
});
let siteSon = '';
function durumCiz(zorla) {
  const c = D.liste.filter(r => r.durum === 'indiriliyor'), bek = D.liste.filter(r => ['sirada', 'bekliyor', 'wifi'].includes(r.durum));
  document.body.classList.toggle('calisiyor', c.length > 0); Gok.calis(c.length);
  const say = $('#menu .say'); if (say) { say.hidden = !(c.length + bek.length); say.textContent = c.length + bek.length; }
  listeCiz(zorla);
  if ($('#kadran')) {
    const t = c.reduce((a, r) => a + r.boyut, 0), i = c.reduce((a, r) => a + (r.boyut ? r.inen : 0), 0), h = c.reduce((a, r) => a + r.hiz, 0);
    $('#kadran .dolu').style.strokeDashoffset = 414.7 * (1 - (t ? i / t : 0));
    $('#kadran strong').textContent = c.length ? (t ? '%' + Math.floor(i / t * 100) : boyut(c.reduce((a, r) => a + r.inen, 0))) : D.liste.filter(r => r.durum === 'bitti').length;
    $('#kadran span').textContent = c.length ? boyut(h) + '/' + T('sn') : T('indirildi');
  }
  const g = D.gun, dns = A.saglayici?.[D.dns]?.ad;
  $('#yanalt').innerHTML = (D.dns_acik ? `<span>${T('DNS açık')}: ${dns}</span>` : '') + `<span>PDFindir ${B.surum}</span>`;
  const m = g.asama === 'var' ? [T('Yeni sürüm hazır: %', g.surum), T('Güncelle'), guncelle] : g.asama === 'indiriliyor' ? [T('Güncelleme indiriliyor: %', '%' + g.yuzde)] : g.asama === 'hazir' ? [T('Güncelleme yüklendi.'), T('Yeniden başlat'), () => api('yeniden_baslat')] : null;
  const k = JSON.stringify(m) + g.hata + A.dil;
  if ($('#serit').dataset.k !== k) { $('#serit').dataset.k = k; $('#serit').innerHTML = m ? `<div>${kac(m[0])}${g.hata ? ' ' + kac(T(g.hata)) : ''}${m[1] ? `<button>${m[1]}</button>` : ''}</div>` : ''; if (m?.[1]) $('#serit button').onclick = m[2]; }
}
async function guncelle() {
  if (await kutu(`<h2>${T('Sürüm %', kac(D.gun.surum))}</h2><pre>${kac(D.gun.not || T('Sürüm notu yazılmamış.'))}</pre>`, T('Güncelle'))) await api('guncelleme_yukle');
}
let onceBiten = null;
async function yenile() {
  D = await api('durum'); durumCiz(); ocrCiz();
  if (D.gelen) { git('indir'); mod = 'link'; modCiz(); $('#link').value = D.gelen; tost(T('Tarayıcıdan link geldi.'), { dugme: T('İndir'), is: () => $('#git').click() }); }
  if (D.pano) { const u = D.pano; tost(T('Kopyalanan link: %', u.length > 80 ? u.slice(0, 80) + '…' : u), { dugme: T('İndir'), is: () => indir(u) }); }
  const s = D.site; if (s.calisiyor || s.bitti) {
    const k = [s.calisiyor, s.sayfa, s.bulunan].join(); if (k !== siteSon && !sayfaBulunan) { siteSon = k; if (s.bulunan < bulunan.length) bulunan = []; if (s.bulunan > bulunan.length) bulunan.push(...await api('site_sonuc', bulunan.length)); bulCiz(); }
  }
  const b = D.liste.filter(r => r.durum === 'bitti').length; if (onceBiten !== null && b > onceBiten && ekran === 'dosyalar') dosyaYukle(); onceBiten = b;
}

/* ---------- dosyalar ---------- */
let dSekme = 'pdf', dAra = '', dFav = false, secim = null, dMod = 'ad', icAra = '', ic = null;
const gozcu = new IntersectionObserver(l => l.forEach(async o => {
  if (!o.isIntersecting) return; gozcu.unobserve(o.target);
  try { const r = await window.pywebview.api.kapak(o.target.dataset.ad); if (r.ok && r.v) o.target.innerHTML = `<img alt="" src="${r.v}">`; } catch { }
}), { rootMargin: '200px' });
function ekDosyalar() {
  secim = null;
  ana(bas('Dosyalar', '<span id="dsay"></span>', `<button class="d" id="sec">${T('Seç')}</button><button class="d ana" id="dekle">${T('Dosya ekle')}</button>`) + `
  <div class="sira" style="margin-bottom:12px"><div class="sekmeler"><button data-s="pdf">PDF</button><button data-s="diger">${T('Diğer dosyalar')}</button></div>
  <button class="d" id="dfav" aria-pressed="${dFav}">${T('Favoriler')}</button></div>
  <form class="sira" id="df" style="margin-bottom:22px"><div class="sekmeler"><button type="button" data-dm="ad">${T('Ada göre ara')}</button><button type="button" data-dm="ic">${T('PDF\'nin içinde ara')}</button></div>
  <input type="search" class="esnek" id="dara" style="min-width:220px"><button class="d ana" id="dbul">${T('Ara')}</button></form>
  <div id="izgara"></div><div id="toplu" hidden></div>`);
  $$('[data-s]').forEach(b => b.onclick = () => { dSekme = b.dataset.s; secim &&= new Set(); dosyaCiz(); });
  $$('[data-dm]').forEach(b => b.onclick = () => { dMod = b.dataset.dm; secim = null; modGiris(); dosyaCiz(); $('#dara').focus(); });
  $('#dara').oninput = e => { if (dMod === 'ad') { dAra = e.target.value; dosyaCiz(); } else { icAra = e.target.value; if (!icAra.trim()) { ic = null; dosyaCiz(); } } };
  $('#df').onsubmit = e => { e.preventDefault(); if (dMod === 'ic') icBaslat(); };
  modGiris();
  $('#dfav').onclick = () => { dFav = !dFav; dosyaCiz(); };
  $('#sec').onclick = () => { secim = secim ? null : new Set(); dosyaCiz(); };
  $('#dekle').onclick = async () => { const s = await api('dosya_ekle'); if (s.yeni) { tost(T('% dosya eklendi. Dosyalar yerinde kaldı, kopyalanmadı.', s.yeni)); dosyaYukle(); } else if (s.secilen) tost(T('Bu dosyalar zaten listede.')); };
  dosyaYukle();
}
async function dosyaYukle() { Dosyalar = await api('dosyalar'); if (ekran === 'dosyalar') dosyaCiz(); }
function modGiris() {
  const i = $('#dara'), icinde = dMod === 'ic'; i.value = icinde ? icAra : dAra;
  i.placeholder = T(icinde ? 'Kelime yazın, birden çoksa virgülle ayırın: Trabzon, Rize' : 'Dosya adı'); i.setAttribute('aria-label', i.placeholder);
  $$('[data-dm]').forEach(b => b.setAttribute('aria-pressed', b.dataset.dm === dMod));
  $('#dbul').hidden = !icinde; ['#dfav', '#sec'].forEach(s => $(s).hidden = icinde); $('[data-s]').parentElement.hidden = icinde;
}
function bosCiz(l) {
  const olmadi = D.ocr?.olmadi || [], yap = l.filter(x => !olmadi.includes(x)), olmaz = l.filter(x => olmadi.includes(x)), ad = x => `<p class="kucuk" style="overflow-wrap:anywhere">${x.map(y => kac(adi(y))).join('<br>')}</p>`;
  return `<section class="kart"><h2>${T('Aranamayan PDF\'ler')}</h2>${yap.length ? `<p class="soluk kucuk">${T('Bunlarda aranabilir metin yok. OCR yaparsanız listede yerlerine aranabilir olanları geçer. Yeni dosyalar Belgeler › PDF Uygulaması › OCR PDF\'ler klasörüne konur, asıl dosyalar yerinde kalır.')}</p>${ad(yap)}<button class="d ana mini" data-ocr="${kac(JSON.stringify(yap))}">${T('Hepsine OCR uygula')}</button>` : ''}${olmaz.length ? `<p class="soluk kucuk">${T('OCR denendi, okunabilir yazı bulunamadı:')}</p>${ad(olmaz)}` : ''}</section>`;
}
document.addEventListener('click', e => { const b = e.target.closest('[data-ocr]'); if (b) mesgul(b, () => ocr(JSON.parse(b.dataset.ocr))); });
async function ocr(l) { await api('ocr_baslat', l); await yenile(); }
function ocrCiz() {
  const o = D.ocr, k = $('#ocrkart'); if (!o) return;
  k.hidden = !o.calisiyor;
  if (o.calisiyor) {
    if (!k.firstChild) { k.innerHTML = `<div class="esnek" style="min-width:0"><b></b><div class="ad kucuk"></div><div class="cubuk"><i></i></div></div><button class="d mini"></button>`; $('button', k).onclick = () => api('ocr_durdur'); }
    $('b', k).textContent = T('Metin tanınıyor') + (o.toplam ? ` · ${o.sayfa} / ${o.toplam}` : '') + (o.kalan ? ` · ${T('sırada % dosya', o.kalan)}` : '');
    $('.ad', k).textContent = adi(o.ad); $('i', k).style.transform = `scaleX(${o.toplam ? o.sayfa / o.toplam : 0})`; $('button', k).textContent = T('Durdur');
  }
  for (const s of o.sonuc) {
    if (s.hata) tost(`${adi(s.ad)}: ${T(s.hata)}`, { kotu: true, sure: 12000 });
    else { tost(T('OCR bitti, listede artık aranabilir olanı var: %', adi(s.yeni)), { dugme: T('Aç'), is: () => dosyaAc(s.yeni) }); if (ic) { ic.bos = ic.bos.filter(x => x !== s.ad); icBak(ic, s.yeni); } if (ekran === 'dosyalar') dosyaYukle(); }
  }
}
async function icBak(a, ad) { // tek PDF'i açık aramaya katar
  const r = await api('sayfalarda_ara', a.metin, ad); if (ic !== a || a.sonuc.some(s => s.ad === ad)) return;
  if (!r) a.bos.push(ad); else if (r.some(k => k.sayfalar.length)) a.sonuc.push({ ad, kelimeler: r, tam: r.filter(k => k.sayfalar.length).length, adet: r.reduce((t, k) => t + k.sayfalar.reduce((x, s) => x + s[1], 0), 0) });
  if (ekran === 'dosyalar') dosyaCiz();
}
async function icBaslat() {
  if (icAra.replace(/[\s,]/g, '').length < 2) return tost(T('En az iki harf yazın.'), { kotu: true });
  const a = ic = { sonuc: [], bos: [], bakilan: 0, acik: new Set(), metin: icAra }, l = (await api('dosyalar')).filter(d => d.uzanti === 'pdf'); a.toplam = l.length; dosyaCiz();
  for (const d of l) {
    a.bakilan++; await icBak(a, d.ad); if (ic !== a) return;
  }
  a.bitti = true; if (ekran === 'dosyalar') dosyaCiz();
}
function icCiz() {
  const y = $('#izgara'), a = ic; y.className = 'icsonuc'; $('#toplu').hidden = true;
  if (!a) return y.innerHTML = `<div class="bos">${ZEMIN}<p>${T('Yazdığınız kelimenin hangi PDF\'lerde ve kaçıncı sayfalarda geçtiğini bulur.')}</p></div>`;
  a.sonuc.sort((p, q) => q.tam - p.tam || q.adet - p.adet);
  const kart = s => `<section class="kart icpdf"><button class="kapak" data-ad="${kac(s.ad)}" data-n="${s.kelimeler.find(k => k.sayfalar.length).sayfalar[0][0]}" aria-label="${kac(adi(s.ad))}"><span class="yer">PDF</span></button><div style="min-width:0"><h2 title="${kac(s.ad)}">${kac(adi(s.ad))}</h2>${s.kelimeler.map((k, i) => {
    const anahtar = s.ad + '|' + i, hepsi = a.acik.has(anahtar), l = hepsi ? k.sayfalar : k.sayfalar.slice(0, 30);
    return `<div class="ickelime"><b>${kac(k.kelime)}</b> <span class="soluk kucuk">${k.sayfalar.length ? T('% sayfada geçiyor', k.sayfalar.length) : T('geçmiyor')}</span>${k.alinti ? `<p class="soluk kucuk">${kac(k.alinti[0])}<mark>${kac(k.alinti[1])}</mark>${kac(k.alinti[2])}</p>` : ''}<div class="sayfalar">${l.map(([n, c]) => `<span class="cift"><button data-ad="${kac(s.ad)}" data-n="${n}" title="${T('% kez', c)}">${n}</button><button data-atif="${n}" data-ad="${kac(s.ad)}" title="${T('Bu sayfaya atıf ekle')}" aria-label="${T('Bu sayfaya atıf ekle')}: ${n}">${ik('atif')}</button></span>`).join('')}${k.sayfalar.length > l.length ? `<button data-ac="${kac(anahtar)}">${T('% sayfa daha', k.sayfalar.length - l.length)}</button>` : ''}</div></div>`; }).join('')}</div></section>`;
  const cok = a.sonuc[0]?.kelimeler.length > 1, tam = a.sonuc.filter(s => s.tam === s.kelimeler.length), kalan = a.sonuc.filter(s => s.tam < s.kelimeler.length);
  y.innerHTML = `<p class="soluk">${a.bitti ? T('% PDF bulundu', a.sonuc.length) : T('% dosyaya bakıldı', `${a.bakilan} / ${a.toplam ?? '…'}`)}</p>`
    + (cok && tam.length ? `<h2>${T('Kelimelerin hepsi geçiyor')}</h2>` : '') + tam.map(kart).join('') + (cok && kalan.length ? `<h2>${T('Bir kısmı geçiyor')}</h2>` : '') + kalan.map(kart).join('')
    + (a.bitti && a.bos.length ? bosCiz(a.bos) : '');
  $$('.kapak', y).forEach(e => gozcu.observe(e));
  $$('[data-n]', y).forEach(b => b.onclick = () => oku(b.dataset.ad, +b.dataset.n - 1));
  $$('[data-atif]', y).forEach(b => b.onclick = () => atifKutu(b.dataset.ad, +b.dataset.atif));
  $$('[data-ac]', y).forEach(b => b.onclick = () => { a.acik.add(b.dataset.ac); icCiz(); });
}
function dosyaCiz() {
  $$('[data-s]').forEach(b => b.setAttribute('aria-pressed', b.dataset.s === dSekme));
  $('#dfav').setAttribute('aria-pressed', dFav); $('#dfav').classList.toggle('ana', dFav); $('#sec').textContent = T(secim ? 'Seçimi bitir' : 'Seç');
  const tur = Dosyalar.filter(d => (d.uzanti === 'pdf') === (dSekme === 'pdf')), k = katla(dAra).split(/\s+/);
  const l = tur.filter(d => (!dFav || d.favori) && k.every(x => katla(adi(d.ad)).includes(x)));
  $('#dsay').textContent = `${T('% dosya', tur.length)} · ${boyut(tur.reduce((a, d) => a + d.boyut, 0))}`;
  if (dMod === 'ic') return icCiz();
  $('#izgara').className = '';
  $('#izgara').innerHTML = l.map(d => `<div class="kitap ${secim?.has(d.ad) ? 'secili' : ''}" data-ad="${kac(d.ad)}"><button class="kapak" data-is="ac" data-ad="${kac(d.ad)}" aria-label="${kac(adi(d.ad))}"><span class="yer">${kac(d.uzanti.toUpperCase())}</span></button>${secim ? `<input type="checkbox" class="isaret" tabindex="-1" ${secim.has(d.ad) ? 'checked' : ''}>` : `<button class="sim cok" data-is="menu" aria-label="${T('Seçenekler')}">${ik('nokta')}</button><button class="sim fav ${d.favori ? 'var' : ''}" data-is="fav" aria-label="${T('Favori')}" aria-pressed="${d.favori}">${ik('yildiz')}</button>`}<div class="ad" title="${kac(d.ad)}">${kac(adi(d.ad).replace(/\.\w+$/, ''))}</div><div class="soluk kucuk">${d.eksik ? `<span class="hata">${T('Yerinde bulunamadı')}</span>` : `${boyut(d.boyut)} · ${d.ocrli ? 'OCR' : d.ekli ? T('Bilgisayardan') : tarih(d.tarih)}`}</div></div>`).join('')
    || `<div class="bos" style="grid-column:1/-1">${ZEMIN}<p>${T(tur.length ? 'Aramaya uyan dosya yok.' : 'Bu listede henüz dosya yok.')}</p></div>`;
  $$('.kapak', $('#izgara')).forEach(e => e.dataset.ad.toLowerCase().endsWith('.pdf') && gozcu.observe(e));
  const t = $('#toplu'); t.hidden = !secim?.size;
  if (secim?.size) { t.innerHTML = `<b class="esnek">${T('% dosya seçildi', secim.size)}</b><button class="d" id="thepsi">${T('Hepsini seç')}</button><button class="d" id="tp">${T('Paylaş')}</button><button class="d kotu" id="ts">${T('Sil')}</button>`; $('#thepsi').onclick = () => { l.forEach(d => secim.add(d.ad)); dosyaCiz(); }; $('#tp').onclick = () => paylas([...secim]); $('#ts').onclick = () => sil([...secim]); }
}
document.addEventListener('click', async e => {
  const k = e.target.closest('.kitap'); if (!k) return;
  const ad = k.dataset.ad, is = e.target.closest('[data-is]')?.dataset.is;
  if (secim) { secim.has(ad) ? secim.delete(ad) : secim.add(ad); return dosyaCiz(); }
  if (is === 'ac') dosyaAc(ad); if (is === 'fav') { await api('favori', ad); dosyaYukle(); } if (is === 'menu') { e.stopPropagation(); dosyaMenu(ad, e.target.getBoundingClientRect()); }
});
document.addEventListener('contextmenu', e => { const k = e.target.closest('.kitap'); if (k && !secim) { e.preventDefault(); dosyaMenu(k.dataset.ad, { left: e.clientX, bottom: e.clientY }); } });
function dosyaMenu(ad, r) {
  const e = Dosyalar.find(x => x.ad === ad) || {}; $('.acilir')?.remove(); const pdf = /\.pdf$/i.test(ad), m = document.createElement('div'); m.className = 'acilir';
  const l = e.eksik ? [['Listeden kaldır', () => sil([ad])]] : [['Aç', () => dosyaAc(ad)], pdf && ['Varsayılan programda aç', () => api('dosya_ac', ad)], ['Paylaş', () => paylas([ad])], ['Yazdır', () => yazdir(ad)], !e.ekli && ['Adını değiştir', () => adlandir(ad)], pdf && !e.ocrli && ['Aranabilir yap (OCR)', () => ocr([ad])], ['Dosya bilgisi', () => bilgi(ad)], [e.ekli ? 'Listeden kaldır' : 'Sil', () => sil([ad])]].filter(Boolean);
  l.forEach(([a, f]) => { const b = document.createElement('button'); b.textContent = T(a); b.onclick = () => { m.remove(); f(); }; m.append(b); });
  document.body.append(m); m.style.left = Math.min(r.left, innerWidth - m.offsetWidth - 8) + 'px'; m.style.top = Math.min(r.bottom + 4, innerHeight - m.offsetHeight - 8) + 'px';
  m.firstChild.focus(); setTimeout(() => document.addEventListener('click', () => m.remove(), { once: true })); m.onkeydown = e => { if (e.key === 'Escape') m.remove(); };
}
function dosyaAc(ad) { /\.pdf$/i.test(ad) ? oku(ad, 0) : api('dosya_ac', ad); }
async function paylas(l) { await api('paylas', l); tost(T('% dosya panoya kopyalandı. WhatsApp, e-posta veya bir klasörde Ctrl+V ile yapıştırın.', l.length), { sure: 8000 }); }
async function adlandir(ad) { const u = ad.match(/\.\w+$/)[0], y = await kutu(`<h2>${T('Adını değiştir')}</h2><input type="text" name="ad" style="width:100%" value="${kac(ad.slice(0, -u.length))}">`, T('Kaydet')); if (y?.ad.trim()) { await api('adlandir', ad, y.ad.trim() + u); dosyaYukle(); } }
async function sil(l) { const e = l.filter(a => a.includes('\\')).length, hep = e === l.length; if (await kutu(`<h2>${T(hep ? '% dosya listeden kaldırılsın mı?' : '% dosya silinsin mi?', l.length)}</h2><p class="sec">${l.slice(0, 5).map(a => kac(adi(a))).join('<br>')}${l.length > 5 ? '<br>…' : ''}</p><p class="soluk">${hep ? T('Dosyalar bilgisayarınızda yerinde kalır.') : T('Geri Dönüşüm Kutusu\'na taşınır.') + (e ? ' ' + T('Bilgisayardan eklenen % dosya yalnızca listeden çıkar, yerinde kalır.', e) : '')}</p>`, T(hep ? 'Listeden kaldır' : 'Sil'))) { try { await api('sil', l); } finally { secim = null; dosyaYukle(); } } }
async function bilgi(ad) { const b = await api('bilgi', ad); kutu(`<h2>${T('Dosya bilgisi')}</h2><dl>${[['Ad', b.ad], ['Boyut', boyut(b.boyut)], ['Tarih', tarih(b.tarih)], ['Sayfa sayısı', b.sayfa], ['Başlık', b.baslik], ['Yazar', b.yazar], ['Konum', b.yol]].filter(x => x[1]).map(([a, d]) => `<dt>${T(a)}</dt><dd>${kac(d)}</dd>`).join('')}</dl>`); }
async function yazdir(ad) {
  if (!/\.pdf$/i.test(ad)) return api('yazdir_diger', ad);
  const b = await api('bilgi', ad), y = await kutu(`<h2>${T('Yazdır')}</h2><label class="alan">${T('Sayfalar (toplam %)', b.sayfa)}<input type="text" name="s" value="1-${Math.min(b.sayfa, 100)}"></label><p class="soluk kucuk" style="margin-top:9px">${T('Bir seferde en çok 100 sayfa.')}</p>`, T('Yazdır')); if (!y) return;
  const s = new Set(); y.s.split(',').forEach(p => { const m = p.trim().match(/^(\d+)(?:\s*-\s*(\d+))?$/); if (m) for (let i = +m[1]; i <= Math.min(+(m[2] || m[1]), b.sayfa); i++) if (i > 0) s.add(i); });
  if (!s.size || s.size > 100) return tost(T('Sayfa aralığını denetleyin.'), { kotu: true });
  tost(T('Baskı hazırlanıyor…')); const k = $('#baski'); k.innerHTML = '';
  for (const i of s) { const r = await api('sayfa', ad, i - 1, 1650), im = new Image(); im.src = r.resim; await im.decode(); k.append(im); }
  onafterprint = () => k.innerHTML = ''; print();
}

/* ---------- okuyucu ve sesli okuma ---------- */
const O = { ad: '', no: 0, toplam: 0, en: 900, okuyor: false, tur: 0, parca: [], i: 0 }, S = $('#ses');
async function oku(ad, no, vurgu) {
  O.ad = ad; const y = $('#okuyucu'); y.hidden = false;
  y.innerHTML = `<header><button class="sim" id="okapat" aria-label="${T('Kapat')}">${ik('geri')}</button><div class="ad" title="${kac(ad)}">${kac(adi(ad))}</div><button class="sim" id="oeksi" aria-label="${T('Küçült')}">−</button><button class="sim" id="oarti" aria-label="${T('Büyüt')}">+</button></header>
  <div id="sayfayer" tabindex="0"></div><footer><div id="altyazi" hidden></div><button class="sim" id="ogeri" aria-label="${T('Önceki sayfa')}">${ik('geri')}</button><input type="number" id="ono" min="1" aria-label="${T('Sayfa')}"><span class="soluk" id="otop"></span><button class="sim" id="oileri" aria-label="${T('Sonraki sayfa')}">${ik('ileri')}</button>
  <button class="d mini" id="oatif">${T('Atıf ekle')}</button><span style="width:18px"></span><button class="sim" id="oynat"></button><select id="ohiz" aria-label="${T('Hız')}">${[.75, 1, 1.25, 1.5, 1.75, 2].map(h => `<option value="${h}" ${h === A.hiz ? 'selected' : ''}>${h.toLocaleString(A.dil)}×</option>`).join('')}</select><select id="odil" aria-label="${T('Sesli okuma dili')}"><option value="tr">Türkçe</option><option value="en">English</option></select></footer>`;
  $('#odil').value = A.ses_dili;
  $('#oatif').onclick = () => atifKutu(O.ad, O.no + 1); $('#okapat').onclick = kapat; $('#oeksi').onclick = () => { O.en = Math.max(400, O.en - 150); goster(O.no); }; $('#oarti').onclick = () => { O.en = Math.min(2400, O.en + 150); goster(O.no); };
  $('#ogeri').onclick = () => atla(O.no - 1); $('#oileri').onclick = () => atla(O.no + 1); $('#ono').onchange = e => atla(e.target.value - 1);
  $('#oynat').onclick = oynatDegis; $('#ohiz').onchange = e => { A.hiz = +e.target.value; S.playbackRate = A.hiz; api('ayarla', 'hiz', A.hiz); };
  $('#odil').onchange = e => { A.ses_dili = e.target.value; api('ayarla', 'ses_dili', A.ses_dili); if (O.okuyor) seslendir(O.no, O.i); };
  O.en = Math.min(900, innerWidth - 60); dugmeCiz(); await goster(no); $('#sayfayer').focus();
}
function kapat() { sustur(); $('#okuyucu').hidden = true; $('#okuyucu').innerHTML = ''; }
let istek = 0;
async function goster(no) {
  const n = ++istek, r = await api('sayfa', O.ad, no, O.en * Math.min(devicePixelRatio || 1, 2)); if (n !== istek || $('#okuyucu').hidden) return;
  const yeni = no !== O.no; O.no = no; O.toplam = r.toplam; $('#sayfayer').innerHTML = `<img alt="${T('Sayfa')} ${no + 1}" src="${r.resim}" style="width:${O.en}px">`; if (yeni) $('#sayfayer').scrollTop = 0; $('#ono').value = no + 1; $('#otop').textContent = '/ ' + r.toplam;
}
async function atla(no) { if (!(no >= 0 && no < O.toplam)) { $('#ono').value = O.no + 1; return; } await goster(no); if (O.okuyor) seslendir(no, 0); }
function dugmeCiz() { const b = $('#oynat'); if (b) { b.innerHTML = ik(O.okuyor && !S.paused ? 'dur' : 'oynat'); b.setAttribute('aria-label', T(O.okuyor && !S.paused ? 'Duraklat' : 'Sesli oku')); } }
const bol = m => { const c = m.replace(/-\n(?=\p{Ll})/gu, '').replace(/\s+/g, ' ').trim().match(/[^.!?…]+[.!?…]*\s*/g) || [], l = []; for (let x of c) { while (x.length > 700) { l.push(x.slice(0, 700)); x = x.slice(700); } if (l.length && l.at(-1).length + x.length < 380) l[l.length - 1] += x; else l.push(x); } return l.filter(x => /[\p{L}\p{N}]/u.test(x)); };
async function seslendir(no, i) {
  const t = ++O.tur, dil = A.ses_dili, ad = O.ad; O.okuyor = true; dugmeCiz();
  try {
    let bosSayfa = 0;
    for (; no < O.toplam; no++, i = 0) {
      const p = O.parca = bol(await api('sayfa_metni', ad, no)); if (t !== O.tur) return;
      if (!p.length) { if (++bosSayfa >= 5) break; continue; } bosSayfa = 0;
      if (no !== O.no) await goster(no);
      let sonra = null;
      for (; i < p.length; i++) {
        O.i = i; const w = await (sonra || api('konus', p[i], dil)); if (t !== O.tur) return;
        sonra = p[i + 1] ? api('konus', p[i + 1], dil) : null; sonra?.catch(() => { });
        const a = $('#altyazi'); if (a) { a.hidden = false; a.textContent = p[i]; }
        S.src = w; S.defaultPlaybackRate = S.playbackRate = A.hiz; await S.play(); medya(); dugmeCiz();
        await new Promise(c => { S.onended = c; O.kes = c; }); if (t !== O.tur) return;
      }
    }
    sustur(); if (bosSayfa) tost(T('Bu sayfalarda okunacak metin yok; taranmış belge olabilir.'), { dugme: T('OCR uygula'), is: () => ocr([ad]) }); else tost(T('Okuma bitti.'));
  } catch (e) { if (t === O.tur) { sustur(); if (e.message === 'Bu dil için Windows sesi kurulu değil.') tost(T('Windows ses ayarlarından ekleyebilirsiniz.'), { dugme: T('Ses ayarlarını aç'), is: () => api('ac', 'ses') }); else if (!e.bilinen) api('js_hata', String(e.stack)); } }
}
function sustur() { O.tur++; O.okuyor = false; O.kes?.(); S.pause(); S.removeAttribute('src'); if ($('#altyazi')) $('#altyazi').hidden = true; if (navigator.mediaSession) navigator.mediaSession.playbackState = 'none'; dugmeCiz(); }
function oynatDegis() { if (!O.okuyor) return seslendir(O.no, 0); if (!S.src) return; S.paused ? S.play() : S.pause(); }
S.onpause = S.onplay = dugmeCiz;
function medya() { // kulaklık ve klavye medya düğmeleri
  const m = navigator.mediaSession; if (!m) return; m.metadata = new MediaMetadata({ title: adi(O.ad).replace(/\.pdf$/i, ''), artist: `PDFindir · ${T('Sayfa')} ${O.no + 1}` }); m.playbackState = 'playing';
  m.setActionHandler('play', () => S.play()); m.setActionHandler('pause', () => S.pause()); m.setActionHandler('nexttrack', () => atla(O.no + 1)); m.setActionHandler('previoustrack', () => atla(O.no - 1));
}

/* ---------- içinde ara ---------- */
let arananlar = null, sonKelime = '';
function ekAra() {
  ana(bas('İçinde ara', T('İndirilen PDF\'lerin metninde arar.')) + `<form class="sira" id="af" style="margin-bottom:18px"><input type="search" class="esnek" id="ak" value="${kac(sonKelime)}" placeholder="${T('Aranacak kelime ya da söz')}"><button class="d ana">${T('Ara')}</button></form><section id="as"></section>`);
  $('#ak').focus(); $('#af').onsubmit = async e => {
    e.preventDefault(); const k = sonKelime = $('#ak').value.trim(); if (!k) return; const b = $('#af button'); b.disabled = true;
    const l = (await api('dosyalar')).filter(d => d.uzanti === 'pdf'); arananlar = { s: [], bos: [], n: l.length };
    try { for (let i = 0; i < l.length; i++) { if (k !== sonKelime) return; const r = await api('icinde_ara', k, [l[i].ad]); arananlar.s.push(...r.sonuc); arananlar.bos.push(...r.atlanan); arananlar.i = i + 1; araCiz(); if (arananlar.s.length >= 500) { arananlar.kes = true; break; } } arananlar.bitti = true; araCiz(); } finally { b.disabled = false; }
  }; araCiz();
}
function araCiz() {
  const y = $('#as'), a = arananlar; if (!y || !a) return; const g = Map.groupBy(a.s, x => x.ad);
  y.innerHTML = `<p class="soluk">${a.bitti ? T('% sonuç', a.s.length + (a.kes ? '+' : '')) : T('% dosyaya bakıldı', `${a.i || 0} / ${a.n}`)}</p>` + [...g].map(([ad, l]) => `<div class="kart"><h2>${kac(adi(ad))}</h2>${l.map(x => `<button class="sonuc" data-ad="${kac(ad)}" data-n="${x.sayfa - 1}"><span class="soluk kucuk">${T('Sayfa')} ${x.sayfa}</span><br>${kac(x.on)}<mark>${kac(x.es)}</mark>${kac(x.son)}</button>`).join('')}</div>`).join('')
    + (a.bitti && a.bos.length ? bosCiz(a.bos) : '');
  $$('.sonuc', y).forEach(b => b.onclick = () => oku(b.dataset.ad, +b.dataset.n));
}

/* ---------- araştır ---------- */
let aSekme = 'tdv', islenen = null, konu = '';
const ALAN = { yazar: 'Yazar', baslik: 'Başlık', eser: 'Eser / dergi', yer: 'Basım yeri', yayinevi: 'Yayınevi', yil: 'Yıl', cilt: 'Cilt', sayi: 'Sayı', sayfa: 'Sayfa', aralik: 'Kaynakçadaki sayfa aralığı', url: 'Link', erisim: 'Erişim tarihi' };
function ekArastir() {
  ana(bas('Araştır', '', `<div class="sekmeler">${[['tdv', 'TDV İslâm Ansiklopedisi'], ['makale', 'Makaleler'], ['atif', 'Chicago atıf']].map(([k, a]) => `<button data-a="${k}" aria-pressed="${k === aSekme}">${T(a)}</button>`).join('')}</div>`) + '<div id="ag"></div>');
  $$('[data-a]').forEach(b => b.onclick = () => { aSekme = b.dataset.a; ekArastir(); }); ({ tdv: aTdv, makale: aMakale, atif: aAtif })[aSekme]();
}
function aTdv() {
  $('#ag').innerHTML = `<section class="kart"><h2>${T('1. Maddeyi açın')}</h2><form class="sira" id="tf"><input type="text" class="esnek" id="tk" value="${kac(konu)}" placeholder="${T('Konu, örneğin: tasavvuf')}"><button class="d ana">${T('Tarayıcıda aç')}</button></form></section>
  <section class="kart"><h2>${T('2. Sayfanın metnini yapıştırın')}</h2><p class="soluk">${T('Madde sayfasında Ctrl+A, Ctrl+C yapıp buraya yapıştırın. Yazar, konuyla ilgili kısımlar, kaynakça ve atıf çıkarılır.')}</p><textarea id="tm" rows="5"></textarea><div class="sira" style="margin-top:10px"><button class="d ana" id="ti">${T('Metni incele')}</button></div></section><div id="ts"></div>`;
  $('#tf').onsubmit = e => { e.preventDefault(); konu = $('#tk').value; api('tdv_ac', konu); };
  $('#ti').onclick = async () => { konu = $('#tk').value; islenen = await api('metni_isle', $('#tm').value, konu); tdvSonuc(); }; if (islenen) tdvSonuc();
}
function tdvSonuc() {
  const s = islenen, k = s.kunye;
  $('#ts').innerHTML = `<section class="kart"><h2>${kac(k.baslik || T('Başlık bulunamadı'))}</h2><p>${T('Yazar')}: <b class="sec">${kac(k.yazar || T('metinde bulunamadı'))}</b></p><button class="d ana" id="ta">${T('Atıf oluştur')}</button></section>
  <section class="kart"><h2>${T('İlgili kısımlar')}</h2>${s.bolumler.map(b => `<div class="bolum">${kac(b.metin)}</div>`).join('') || `<p class="soluk">${T('Konu kelimesi metinde geçmiyor.')}</p>`}</section>
  <section class="kart"><div class="sira"><h2 class="esnek" style="margin:0">${T('Kaynakça')}</h2>${s.kaynakca.length ? `<button class="d mini" id="tkop">${T('Kopyala')}</button>` : ''}</div>${s.kaynakca.map(x => `<div class="bolum">${kac(x)}</div>`).join('') || `<p class="soluk">${T('Yapıştırılan metinde kaynakça bölümü yok.')}</p>`}</section>`;
  $('#ta').onclick = () => atifDuzenle(k); if ($('#tkop')) $('#tkop').onclick = () => kopyala(s.kaynakca.join('\n'));
}
let makaleler = [];
function aMakale() {
  $('#ag').innerHTML = `<form class="sira" id="mf" style="margin-bottom:16px"><input type="search" class="esnek" id="mk" value="${kac(konu)}" placeholder="${T('Makale konusu ya da başlığı')}"><button class="d ana">${T('Ara')}</button></form><div id="ms"></div><p class="soluk kucuk">${T('Sonuçlar Crossref\'ten gelir.')}</p>`;
  const c = () => { $('#ms').innerHTML = makaleler.map((m, i) => `<section class="kart"><h2>${kac(m.baslik)}</h2><p class="soluk">${kac([m.yazar, m.eser, m.yil].filter(Boolean).join(' · '))}</p>${m.ozet ? `<p class="sec">${kac(m.ozet)}</p>` : ''}<div class="sira"><button class="d mini" data-i="${i}" data-y="ac">${T('Sayfasını aç')}</button><button class="d mini" data-i="${i}" data-y="atif">${T('Atıf oluştur')}</button></div></section>`).join(''); $$('[data-y]').forEach(b => b.onclick = () => { const m = makaleler[b.dataset.i]; b.dataset.y === 'ac' ? api('ac', m.url) : atifDuzenle(m); }); };
  $('#mf').onsubmit = e => { e.preventDefault(); konu = $('#mk').value; mesgul($('#mf button'), async () => { makaleler = await api('makale_ara', konu); c(); if (!makaleler.length) tost(T('Sonuç yok.')); }); }; c();
}
async function atifDuzenle(k = {}) {
  const y = await kutu(`<h2>${T('Atıf bilgileri')}</h2><div class="form"><label class="alan">${T('Tür')}<select name="tur">${[['ansiklopedi', 'Ansiklopedi maddesi'], ['kitap', 'Kitap'], ['makale', 'Makale']].map(([d, a]) => `<option value="${d}" ${k.tur === d ? 'selected' : ''}>${T(a)}</option>`).join('')}</select></label>${Object.entries(ALAN).map(([a, e]) => `<label class="alan">${T(e)}<input type="text" name="${a}" value="${kac(k[a])}"></label>`).join('')}</div><p class="soluk kucuk" style="margin:10px 0 0">${T('Birden çok yazarı noktalı virgülle ayırın.')}</p>`, T('Kaydet'));
  if (!y) return; await api('atif_kaydet', { ...y, id: k.id, pdf: k.pdf }); aSekme = 'atif'; ekArastir();
}
const TURALAN = { kitap: ['yazar', 'baslik', 'yer', 'yayinevi', 'yil', 'sayfa'], makale: ['yazar', 'baslik', 'eser', 'cilt', 'sayi', 'yil', 'sayfa', 'aralik', 'url'], ansiklopedi: ['yazar', 'baslik', 'eser', 'yer', 'yayinevi', 'yil', 'cilt', 'sayfa', 'aralik', 'url'] };
async function atifKutu(ad, no) { // bir PDF'in seçilen sayfasına dipnot ve kaynakça
  const ilk = await api('pdf_kunye', ad, no), k = $('#kutu');
  k.innerHTML = `<form><h2>${T('% numaralı sayfaya atıf', no)}</h2><p class="soluk kucuk" style="overflow-wrap:anywhere">${kac(adi(ad))}</p>
  <div class="form"><label class="alan">${T('Tür')}<select name="tur">${[['kitap', 'Kitap'], ['makale', 'Makale'], ['ansiklopedi', 'Ansiklopedi maddesi']].map(([d, a]) => `<option value="${d}" ${ilk.tur === d ? 'selected' : ''}>${T(a)}</option>`).join('')}</select></label>${Object.entries(ALAN).filter(([a]) => a !== 'erisim').map(([a, e]) => `<label class="alan" data-alan="${a}">${T(e)}<input type="text" name="${a}" value="${kac(ilk[a])}"></label>`).join('')}</div>
  <p class="soluk kucuk" style="margin:10px 0 0">${T('Künye bu PDF için hatırlanır. Kitapta basılı sayfa numarası farklıysa düzeltin, sonraki sayfalar da ona göre gelir. Birden çok yazarı noktalı virgülle ayırın.')}</p>
  <div class="atifon"><div class="sira"><b class="esnek">${T('Dipnot')}</b><button type="button" class="d mini" data-kop="dipnot">${T('Kopyala')}</button></div><p id="ondip"></p><div class="sira"><b class="esnek">${T('Kaynakça')}</b><button type="button" class="d mini" data-kop="kaynakca">${T('Kopyala')}</button></div><p id="onkay"></p></div>
  <div class="sira"><button type="button" class="d" id="akap">${T('Kapat')}</button><button class="d ana">${T('Atıflara kaydet')}</button></div></form>`;
  const f = $('form', k); let y = {}, istekNo = 0;
  const veri = () => { const v = Object.fromEntries(new FormData(f)), izin = TURALAN[v.tur]; for (const a in ALAN) if (!izin.includes(a)) v[a] = ''; return { ...v, pdf: ad }; };
  const ciz = async () => { const n = ++istekNo, v = veri(); $$('[data-alan]', f).forEach(e => e.hidden = !TURALAN[v.tur].includes(e.dataset.alan)); const r = await api('atif_onizle', v); if (n !== istekNo) return; y = r; $('#ondip').innerHTML = r.dipnot_html; $('#onkay').innerHTML = r.kaynakca_html; };
  const sakla = () => api('pdf_kunye_kaydet', ad, veri(), no);
  f.oninput = ciz; $('#akap').onclick = () => k.close();
  $$('[data-kop]', f).forEach(b => b.onclick = async () => { await ciz(); await sakla(); await kopyala(y[b.dataset.kop], y[b.dataset.kop + '_html']); const m = b.textContent; b.textContent = T('Kopyalandı'); setTimeout(() => b.textContent = m, 1500); });
  f.onsubmit = async e => { e.preventDefault(); await api('atif_kaydet', veri()); await sakla(); k.close(); tost(T('Atıf kaydedildi.'), { dugme: T('Atıfları göster'), is: () => { if (!$('#okuyucu').hidden) kapat(); aSekme = 'atif'; git('arastir'); } }); };
  k.onclose = null; await ciz(); k.showModal();
}
async function aAtif() {
  const l = await api('atiflar'); if (aSekme !== 'atif' || !$('#ag')) return;
  $('#ag').innerHTML = `<div class="sira" style="margin-bottom:16px"><button class="d ana" id="ay">${T('Atıf ekle')}</button>${l.length ? `<button class="d" id="ad">${T('Bütün dipnotları kopyala')}</button><button class="d" id="ab">${T('Bütün kaynakçayı kopyala')}</button>` : ''}</div>` + (l.length ? `<section class="kart">${l.map((k, i) => `<div class="atif"><div class="soluk kucuk">${T('Dipnot')}</div><p>${k.dipnot_html}</p><div class="soluk kucuk">${T('Kaynakça')}</div><p>${k.kaynakca_html}</p><div class="sira"><button class="d mini" data-k="dipnot" data-i="${i}">${T('Dipnotu kopyala')}</button><button class="d mini" data-k="kaynakca" data-i="${i}">${T('Kaynakçayı kopyala')}</button><button class="d mini" data-k="duz" data-i="${i}">${T('Düzenle')}</button><button class="d mini kotu" data-k="sil" data-i="${i}">${T('Sil')}</button></div></div>`).join('')}</section>` : `<div class="bos">${ZEMIN}<p>${T('Kayıtlı atıf yok.')}</p></div>`);
  $('#ay').onclick = () => atifDuzenle({ tur: 'kitap' });
  if (l.length) { const p = x => x.map(s => `<p>${s}</p>`).join(''), dn = [...l].sort((a, b) => a.no - b.no), kn = [...new Map(l.map(k => [k.kaynakca, k.kaynakca_html]))]; $('#ad').onclick = () => kopyala(dn.map((k, i) => `${i + 1}. ${k.dipnot}`).join('\n'), p(dn.map((k, i) => `${i + 1}. ${k.dipnot_html}`))); $('#ab').onclick = () => kopyala(kn.map(x => x[0]).join('\n'), p(kn.map(x => x[1]))); }
  $$('[data-k]').forEach(b => b.onclick = async () => { const k = l[b.dataset.i], i = b.dataset.k; if (i === 'duz') atifDuzenle(k); else if (i === 'sil') { await api('atif_sil', k.id); aAtif(); } else kopyala(k[i], k[i + '_html']); });
}

/* ---------- özellikler, ayarlar ---------- */
function ekOzellik() {
  const g = [['İndirme', ['PDF linki yapıştırma, sürükleme ya da tarayıcıdan gönderme', 'Bağlantı kopunca bekleme ve kaldığı yerden devam', 'Drive, Docs, Dropbox, GitHub ve arXiv linkleri', 'Bir sayfada ya da bütün sitede PDF arama', 'Link açılmazsa İnternet Arşivi kopyasını kendiliğinden bulma', 'Aynı dosya uyarısı, yalnızca Wi-Fi ile indirme']],
  ['Dosyalar', ['PDF ve diğer belgeler için ayrı listeler', 'Ada göre ya da PDF\'nin içinde arama, favoriler, kapaklar', 'Ad değiştirme, paylaşma, yazdırma, silme', 'Toplu seçim', 'Taranmış PDF\'leri aranabilir yapma (OCR)']],
  ['Okuma ve araştırma', ['Türkçe ve İngilizce sesli okuma', 'Kulaklık ve klavye medya düğmeleri', 'PDF metinlerinde sayfa numaralı arama', 'TDV maddesi inceleme ve makale arama', 'PDF sayfasına Chicago dipnotu ve kaynakça']],
  ['Uygulama', ['Koyu ve açık tema, Türkçe ve İngilizce', 'Uygulama içinden güncelleme', 'Mini pencere ve saatin yanındaki simge', 'Bu ay, geçen ay ve toplam istatistik']]];
  ana(bas('Özellikler', '') + `<section class="kart uclu" id="ist"></section><div class="ozellik">${g.map(([b, l]) => `<section class="kart" style="margin:0"><h2>${T(b)}</h2><ul>${l.map(x => `<li>${T(x)}</li>`).join('')}</ul></section>`).join('')}</div>`);
  api('istatistik').then(i => { if ($('#ist')) $('#ist').innerHTML = [['Bu ay', i.bu], ['Geçen ay', i.gecen], ['Toplam', i.toplam]].map(([a, x]) => `<div><span class="soluk">${T(a)}</span><strong>${T('% dosya', x.adet)}</strong><span class="soluk">${boyut(x.bayt)}</span></div>`).join(''); });
}
function ekAyar() {
  const an = (k, a, n = '') => `<label class="satir"><span>${T(a)}${n ? `<br><span class="soluk kucuk">${T(n)}</span>` : ''}</span><input type="checkbox" class="anahtar" role="switch" data-ay="${k}" ${A[k] ? 'checked' : ''}></label>`;
  const se = (k, a, l) => `<label class="satir"><span>${T(a)}</span><select data-ay="${k}">${l.map(([d, x]) => `<option value="${d}" ${A[k] === d ? 'selected' : ''}>${x}</option>`).join('')}</select></label>`;
  ana(bas('Ayarlar', '') + `<section class="kart"><h2>${T('Görünüm ve dil')}</h2>${se('tema', 'Tema', [['koyu', T('Koyu')], ['acik', T('Açık')]])}${se('dil', 'Arayüz dili', [['tr', 'Türkçe'], ['en', 'English']])}${se('ses_dili', 'Sesli okuma dili', [['tr', 'Türkçe'], ['en', 'English']])}<div class="satir"><span class="soluk kucuk" id="sesl"></span><button class="d mini" id="sesa">${T('Ses ayarlarını aç')}</button></div></section>
  <section class="kart"><h2>${T('İndirme')}</h2>${se('ayni_anda', 'Aynı anda indirme', [1, 2, 3, 4, 5].map(n => [n, n]))}${an('yalniz_wifi', 'Yalnızca Wi-Fi ile indir', 'Kablolu bağlantıda da bekler.')}${an('pano', 'Kopyalanan belge linklerini öner')}${an('tepsi', 'Kapatınca saatin yanında çalışsın', 'İndirme ve sesli okuma pencere kapalıyken sürer.')}
  <div class="satir"><span>${T('Tarayıcıdan gönder')}<br><span class="soluk kucuk">${T('Düğmeye basın; kopyalanan metni tarayıcıda yeni bir yer iminin adresi olarak kaydedin. O yer imine tıklayınca açık sayfa buraya gelir.')}</span></span><button class="d" id="tar">${T('Kur ve kopyala')}</button></div></section>
  <section class="kart"><h2>${T('Güncelleme')}</h2><div class="satir"><span>${T('Yüklü sürüm')}: <b>${B.surum}</b></span><button class="d ana" id="gd">${T('Güncelleme denetle')}</button></div>${an('guncelleme_denetle', 'Yeni sürümü kendiliğinden denetle')}</section>
  <section class="kart"><h2>${T('Hata kaydı')}</h2><div class="sira"><button class="d" id="hk">${T('Hata kaydını kopyala')}</button></div></section>`);
  $$('[data-ay]').forEach(e => e.onchange = async () => { const k = e.dataset.ay; let v = e.type === 'checkbox' ? e.checked : e.value; if (k === 'ayni_anda') v = +v; await api('ayarla', k, v); A[k] = v; if (k === 'tema') tema(); if (k === 'dil') { tema(); git('ayarlar'); } });
  $('#gd').onclick = e => mesgul(e.currentTarget, async () => { const g = await api('guncelleme_denetle'); if (g.asama === 'guncel') tost(T('En yeni sürümü kullanıyorsunuz.')); await yenile(); });
  $('#hk').onclick = async () => { const h = await api('hata_kaydi'); h ? kopyala(h) : tost(T('Kayıtlı hata yok.')); };
  $('#tar').onclick = async () => { await api('tarayici_bagla'); tost(T('Kopyalandı. Şimdi tarayıcıda yer imi olarak kaydedin.'), { sure: 9000 }); }; $('#sesa').onclick = () => api('ac', 'ses');
  api('sesler').then(l => { if ($('#sesl')) $('#sesl').textContent = T('Kurulu sesler') + ': ' + (l.map(s => `${s.ad} (${s.dil})`).join(', ') || '–'); });
}

/* ---------- gizli ---------- */
function gizliDegis() { gizli = !gizli; gizli ? git('gizli') : git(ekran === 'gizli' ? 'indir' : ekran); }
function ekGizli() {
  ana(bas('Gizli', T('Bu sekme, başlığa yeniden basılı tutunca kapanır.')) + `<section class="kart"><label class="satir"><span><b>DNS</b><br><span class="soluk kucuk">${T('PDFindir\'in bağlantıları seçilen DNS üzerinden şifreli çözülür.')}</span></span><input type="checkbox" class="anahtar" role="switch" id="da" ${D.dns_acik ? 'checked' : ''}></label>
  <div class="uclu" style="margin:8px 0 14px">${Object.entries(A.saglayici).map(([k, s]) => `<button class="dnsk" data-d="${k}" aria-pressed="${k === D.dns}"><b>${s.ad}</b><span class="soluk kucuk">${s.ip}</span><br><span class="kucuk" data-h="${k}">&nbsp;</span></button>`).join('')}</div>
  <div class="sira"><button class="d" id="dt">${T('Hız testi')}</button><span class="soluk">${T('Engellenen istek')}: <b id="de">${D.engellenen}</b></span></div>
  <div class="satir" style="margin-top:12px"><span>${T('Bütün bilgisayar için kullan')}<br><span class="soluk kucuk">${T('Windows\'un DNS ayarını değiştirir, yönetici onayı ister. Kapatınca eski ayar geri gelir.')}</span></span><button class="d" id="ds">${T(D.sistem_dns ? 'Eski ayara dön' : 'Uygula')}</button></div></section>
  <section class="kart"><div class="satir"><span><b>Proton VPN</b><br><span class="soluk kucuk">${T('Kuruluysa açar, değilse indirme sayfasına götürür.')}</span></span><button class="d" id="pv">${T('Aç')}</button></div><div class="satir"><span><b>${T('İz silme')}</b><br><span class="soluk kucuk">${T('Biten ve hatalı indirmeleri listeden siler. Dosyalara dokunmaz.')}</span></span><button class="d kotu" id="iz">${T('Listeyi temizle')}</button></div></section>`);
  const uy = async (a, s) => { await api('dns_ayarla', a, s); await yenile(); ekGizli(); };
  $('#da').onchange = e => uy(e.target.checked, D.dns); $$('[data-d]').forEach(b => b.onclick = () => uy(D.dns_acik, b.dataset.d));
  $('#dt').onclick = e => mesgul(e.currentTarget, async () => { const r = await api('dns_testi'), en = Math.min(...Object.values(r).filter(x => x)); for (const k in r) { const h = $(`[data-h="${k}"]`); if (h) { h.textContent = r[k] ? r[k].toLocaleString(A.dil) + ' ms' : T('yanıt yok'); h.className = 'kucuk ' + (r[k] === en ? 'iyi' : r[k] ? '' : 'hata'); } } });
  $('#ds').onclick = e => mesgul(e.currentTarget, async () => { await api('sistem_dns', !D.sistem_dns); await yenile(); ekGizli(); tost(T(D.sistem_dns ? 'Bilgisayarın DNS ayarı değişti.' : 'Eski DNS ayarı geri geldi.')); });
  $('#pv').onclick = () => api('proton'); $('#iz').onclick = async () => { const n = await api('izleri_sil'); await yenile(); tost(T('% kayıt silindi', n)); };
}
{ // başlığa basılı tut · dört parmakla sola kaydır · Ctrl+Shift+G
  let z; const m = $('#marka'); m.onpointerdown = () => z = setTimeout(() => { z = 0; gizliDegis(); }, 700); m.onpointerup = m.onpointerleave = () => { if (z) clearTimeout(z); z = 0; }; m.oncontextmenu = e => e.preventDefault();
  let bx = null; const ort = e => [...e.touches].reduce((a, t) => a + t.clientX, 0) / e.touches.length;
  addEventListener('touchstart', e => { bx = e.touches.length === 4 ? ort(e) : null; }); addEventListener('touchmove', e => { if (bx !== null && e.touches.length === 4 && bx - ort(e) > 90) { bx = null; gizliDegis(); } });
}
addEventListener('keydown', e => {
  if (e.ctrlKey && e.shiftKey && e.code === 'KeyG') { e.preventDefault(); return gizliDegis(); }
  if ($('#okuyucu').hidden || $('#kutu').open || /INPUT|SELECT/.test(e.target.tagName)) return;
  if (e.key === 'Escape') kapat(); if (e.key === 'ArrowRight' || e.key === 'PageDown') { e.preventDefault(); atla(O.no + 1); } if (e.key === 'ArrowLeft' || e.key === 'PageUp') { e.preventDefault(); atla(O.no - 1); } if (e.key === ' ' && e.target.tagName !== 'BUTTON') { e.preventDefault(); oynatDegis(); }
});
addEventListener('dragover', e => { e.preventDefault(); $('#hedef')?.classList.add('ustunde'); });
addEventListener('dragleave', () => $('#hedef')?.classList.remove('ustunde'));
addEventListener('drop', e => { e.preventDefault(); $('#hedef')?.classList.remove('ustunde'); const u = e.dataTransfer.getData('text/uri-list') || e.dataTransfer.getData('text/plain'); if (u) { if (ekran !== 'indir') git('indir'); mod = 'link'; modCiz(); indir(u); } else if (e.dataTransfer.files.length) tost(T('Dosya eklemek için Dosyalar sayfasındaki düğmeyi kullanın.')); });

let basladi = false;
async function basla() {
  if (basladi) return; basladi = true;
  B = await api('baslangic'); A = { ...B.ayar, saglayici: B.saglayici }; D.dns = A.dns; tema(); D = await api('durum'); git('indir');
  (async function don() { try { await yenile(); } catch (e) { if (!e.bilinen) api('js_hata', String(e.stack)); } setTimeout(don, 700); })();
}
window.pywebview?.api?.durum ? basla() : addEventListener('pywebviewready', basla);
