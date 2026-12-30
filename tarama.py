"""Sayfada / sitede PDF bulma ve İnternet Arşivi."""
import threading
import time
import urllib.parse as up
import urllib.robotparser
from collections import deque

import requests
from bs4 import BeautifulSoup

from belgeler import katla
from linkler import adres_adi, belge_linki, cevir, uzanti, viki_dosyasi
from ortak import UA, Hata, istisna_yaz

EN_COK = 400
ARA = 0.5
# Otomatik toplamayı kullanım şartlarında açıkça yasaklayan siteler
YASAK = ("islamansiklopedisi.org.tr",)
SAYFA_DISI = {"jpg", "jpeg", "png", "gif", "svg", "webp", "ico", "css", "js", "mp3", "mp4", "avi", "rar", "7z", "exe", "xml", "json", "woff", "woff2"}


def _al(oturum, url, sinir=5_000_000):
    with oturum.get(url, stream=True, timeout=(10, 20)) as r:
        r.raise_for_status()
        tur = r.headers.get("Content-Type", "").lower()
        if "html" not in tur and "xml" not in tur and "text/plain" not in tur:
            return r.url, "", tur
        veri = b""
        for b in r.iter_content(65536):
            veri += b
            if len(veri) > sinir:
                break
        return r.url, veri, tur


def _oturum():
    s = requests.Session()
    s.headers["User-Agent"] = UA
    return s


def ayristir(url, veri):
    """(belgeler, diğer linkler) döndürür."""
    b = BeautifulSoup(veri, "html.parser")
    taban = b.find("base", href=True)
    kok = up.urljoin(url, taban["href"]) if taban else url
    aday = [(m["content"], "") for m in b.find_all("meta", attrs={"name": "citation_pdf_url"}) if m.get("content")]
    kesin = {up.urljoin(kok, a[0]) for a in aday}
    for et, oz in (("a", "href"), ("iframe", "src"), ("embed", "src"), ("object", "data")):
        aday += [(e[oz], " ".join((e.get_text(" ", strip=True) or e.get("title") or "").split())) for e in b.find_all(et) if e.get(oz)]
    belge, diger = {}, []
    for h, metin in aday:
        try:
            tam = up.urldefrag(up.urljoin(kok, h.strip()))[0]
            if not tam.startswith(("http://", "https://")):
                continue
            up.urlsplit(tam).port
        except ValueError:
            continue
        viki = viki_dosyasi(tam)
        if viki or (up.urlsplit(tam).hostname or "") == "upload.wikimedia.org" and uzanti(up.urlsplit(tam).path) == "pdf":
            # Aynı dosyaya birçok bağlantı verilir; dosya adına göre bir kez gösterilir
            ad = adres_adi(viki or tam).replace("_", " ")
            if uzanti(ad) == "pdf" and not any(adres_adi(u).replace("_", " ") == ad for u in belge):
                belge[viki or up.urlsplit(tam)._replace(query="").geturl()] = ad
            if viki:
                diger.append(tam)
            continue
        if tam in kesin or belge_linki(tam) and (uzanti(up.urlsplit(tam).path) in ("", "pdf") or cevir(tam)[1]):
            if tam not in belge or len(metin) > len(belge[tam]):
                belge[tam] = metin
        else:
            diger.append(tam)
    return [{"url": u, "ad": (m or adres_adi(u) or u)[:200], "dosya": adres_adi(u)} for u, m in belge.items()], diger


def _kendisi(url):
    return {"url": url, "ad": adres_adi(url).replace("_", " ") or url, "dosya": adres_adi(url)}


def _mesgul_belge(url, e):
    """Sunucu meşgul diye açılamayan PDF linki: yine de listelenir, indirici sonra yeniden dener."""
    k = e.response.status_code if e.response is not None else 0
    return belge_linki(url) and (k == 429 or k >= 500 or isinstance(e, requests.Timeout))


def sayfada_bul(url):
    try:
        son, veri, tur = _al(_oturum(), url)
    except requests.RequestException as e:
        if _mesgul_belge(url, e):
            return [_kendisi(url)]
        raise Hata("Sayfa açılamadı.") from e
    if not veri:
        if "pdf" in tur:
            return [_kendisi(url)]
        raise Hata("Bu adres bir web sayfası değil.")
    return ayristir(son, veri)[0]


class KopyaYok(Hata):
    """Arşive ulaşıldı ama kopya yok."""


class SiteArama:
    def __init__(self):
        self.d = {"calisiyor": False, "sayfa": 0, "kuyruk": 0, "bulunan": [], "hata": "", "bitti": False}
        self._no = 0

    def baslat(self, url, kelime):
        p = up.urlsplit(url)
        if p.scheme not in ("http", "https") or not p.hostname:
            raise Hata("Bu geçerli bir link değil.")
        if p.hostname.lower().removeprefix("www.").endswith(YASAK):
            raise Hata("Bu site otomatik taramayı kullanım şartlarında yasaklıyor.")
        self._no += 1
        self.d = {"calisiyor": True, "sayfa": 0, "kuyruk": 1, "bulunan": [], "hata": "", "bitti": False}
        threading.Thread(target=self._tara, args=(self._no, self.d, url, kelime), daemon=True).start()

    def durdur(self):
        self._no += 1
        self.d["calisiyor"] = False

    def _tara(self, no, d, url, kelime):
        try:
            s = _oturum()
            p = up.urlsplit(url)
            ev = p.hostname.lower().removeprefix("www.")
            kok = f"{p.scheme}://{p.netloc}"
            robot = urllib.robotparser.RobotFileParser()
            try:
                r = s.get(kok + "/robots.txt", timeout=10)
                robot.parse(r.text.splitlines() if r.status_code == 200 else [])
            except requests.RequestException:
                robot.parse([])
            ara = min(max(float(robot.crawl_delay("Sahaf") or 0), ARA), 10)
            kelimeler = katla(kelime or "").split()
            kuyruk, gorulen, pdfler, engel = deque([url]), {url}, set(), False
            for harita in (robot.site_maps() or [kok + "/sitemap.xml"])[:3]:
                self._harita(s, harita, ev, kuyruk, gorulen)
            if not robot.can_fetch("Sahaf", url) and kok + "/" not in gorulen:
                gorulen.add(kok + "/")  # verilen sayfa kapalıysa sitenin açık bölümü ana sayfadan gezilir
                kuyruk.append(kok + "/")

            def ekle(b):
                if b["url"] not in pdfler:
                    pdfler.add(b["url"])
                    metin = katla(b["ad"] + " " + up.unquote(b["url"]))
                    if all(k in metin for k in kelimeler):
                        d["bulunan"].append(b)
            while kuyruk and d["sayfa"] < EN_COK and no == self._no:
                u = kuyruk.popleft()
                d["kuyruk"] = len(kuyruk)
                # Kullanıcının kendi verdiği sayfa bir kez açılır; robots.txt kalan bütün sayfalarda geçerlidir
                if u != url and not robot.can_fetch("Sahaf", u):
                    engel = True
                    continue
                d["sayfa"] += 1
                try:
                    son, veri, tur = _al(s, u)
                except requests.RequestException as e:
                    if u == url and _mesgul_belge(u, e):
                        ekle(_kendisi(u))
                    elif d["sayfa"] == 1:
                        d["hata"] = "Site açılamadı."
                    continue
                if u == url and not veri and "pdf" in tur:
                    ekle(_kendisi(u))
                if not veri or not self._ayni(son, ev):
                    continue
                belgeler, diger = ayristir(son, veri)
                for b in belgeler:
                    ekle(b)
                for x in diger:
                    if x not in gorulen and len(gorulen) < 20000 and self._ayni(x, ev) and uzanti(up.urlsplit(x).path) not in SAYFA_DISI:
                        gorulen.add(x)
                        kuyruk.append(x)
                time.sleep(ara)
            if engel and d["sayfa"] <= 1 and not d["hata"]:
                d["hata"] = "Site otomatik gezmeye izin vermiyor; yalnızca verdiğiniz sayfaya bakıldı."
        except Exception:
            istisna_yaz("Site arama")
            d["hata"] = "Beklenmeyen bir hata oldu."
        d.update(calisiyor=False, bitti=True)

    @staticmethod
    def _ayni(u, ev):
        try:
            h = (up.urlsplit(u).hostname or "").lower().removeprefix("www.")
        except ValueError:
            return False
        return h == ev

    def _harita(self, s, harita, ev, kuyruk, gorulen):
        import re
        try:
            _, veri, _ = _al(s, harita)
        except requests.RequestException:
            return
        for u in re.findall(rb"<loc>\s*([^<\s]+)\s*</loc>", veri or b"")[:2000]:
            u = u.decode("utf-8", "ignore").replace("&amp;", "&")
            if u not in gorulen and self._ayni(u, ev) and uzanti(up.urlsplit(u).path) not in SAYFA_DISI:
                gorulen.add(u)
                kuyruk.append(u)


def en_iyi_kopya(satirlar):
    """En yeni sağlam kayıt; PDF varsa PDF. Arşivdeki boş ve yarım kayıtları eler."""
    boy = lambda x: int(x[3]) if x[3].isdigit() else 0
    pdf = [x for x in satirlar if "pdf" in x[2]] or satirlar
    sinir = max([1200] + [boy(x) // 10 for x in pdf])
    return next((x for x in reversed(pdf) if boy(x) >= sinir), None)


def arsivde_bul(url):
    s = _oturum()
    try:
        r = s.get("https://web.archive.org/cdx/search/cdx", timeout=40,
                  params={"url": url, "output": "json", "filter": ["statuscode:200", "!mimetype:text/html"], "limit": "-60",
                          "fl": "timestamp,original,mimetype,length"})
        r.raise_for_status()
        satir = r.json()[1:] if r.text.strip() else []
    except (requests.RequestException, ValueError) as e:
        raise Hata("İnternet Arşivi şu an yanıt vermiyor.") from e
    secilen = en_iyi_kopya(satir)
    if not secilen:
        raise KopyaYok("İnternet Arşivi'nde bu linkin kopyası yok.")
    zaman, asil = secilen[:2]
    return {"url": f"https://web.archive.org/web/{zaman}id_/{asil}", "tarih": f"{zaman[6:8]}.{zaman[4:6]}.{zaman[:4]}"}
