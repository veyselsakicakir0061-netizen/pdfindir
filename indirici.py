"""İndirme motoru: kuyruk, kaldığı yerden devam, yeniden deneme."""
import ctypes
import hashlib
import os
import re
import threading
import time
import uuid

import requests

import ag
import tarama
from linkler import BELGE, MIME, adres_adi, baslik_adi, cevir, temiz_ad, uzanti
from ortak import INDIRILENLER, UA, VERI, Hata, istisna_yaz, json_oku, json_yaz

PARCA = VERI / "parca"
SON_DENEME = 60
ALAN = ("id", "url", "ham", "ad", "kaynak", "durum", "boyut", "inen", "hiz", "hata", "kod", "deneme", "dosya", "ayni", "eklenme", "arama", "arsiv")


class Kalici(Exception):
    def __init__(self, metin, kod=""):
        super().__init__(metin)
        self.kod = kod


class Gecici(Exception):
    def __init__(self, metin, bekle=0):
        super().__init__(metin)
        self.bekle = bekle


def bos_ad(ad):
    """Klasörde kullanılmayan bir ad: rapor.pdf -> rapor (2).pdf"""
    kok, nokta, u = ad.rpartition(".")
    if not nokta:
        kok, u = ad, ""
    yeni, n = ad, 2
    while (INDIRILENLER / yeni).exists():
        yeni = f"{kok} ({n})" + (("." + u) if u else "")
        n += 1
    return yeni


def ozet(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.digest()


def ayni_dosya(yol):
    boy, kendi = yol.stat().st_size, None
    for d in INDIRILENLER.iterdir():
        if d.is_file() and d != yol and d.stat().st_size == boy:
            kendi = kendi or ozet(yol)
            if ozet(d) == kendi:
                return d.name
    return ""


class Indirici:
    def __init__(self, ayar):
        self.a = ayar
        self.k = threading.RLock()
        PARCA.mkdir(parents=True, exist_ok=True)
        self.liste = json_oku("indirmeler.json", [])
        self.ist = json_oku("istatistik.json", {"aylar": {}, "adet": 0, "bayt": 0})
        self._aktif = set()
        self._kirli = False
        self.biten = []  # bildirim bekleyenler
        for r in self.liste:
            r["hiz"], r["arama"] = 0, False
            if r["durum"] in ("indiriliyor", "bekliyor", "wifi"):
                r["durum"] = "sirada"
        kullanilan = {r["id"] for r in self.liste}
        for p in PARCA.glob("*.part"):
            if p.stem not in kullanilan:
                p.unlink(missing_ok=True)
        threading.Thread(target=self._dongu, daemon=True).start()

    # --- arayüzün çağırdıkları
    def ekle(self, url, zorla=False):
        try:
            yeni, kaynak = cevir(url)
        except ValueError as e:
            raise Hata("Bu geçerli bir link değil.") from e
        with self.k:
            if not zorla:
                for r in self.liste:
                    if yeni in (r["url"], r.get("asil")) and (r["durum"] != "bitti" or (INDIRILENLER / r["dosya"]).exists()):
                        return {"ayni": r["ad"]}
                ad = adres_adi(yeni)
                if uzanti(ad) in BELGE and (INDIRILENLER / ad).exists():
                    return {"ayni": ad}
            r = {"id": uuid.uuid4().hex, "url": yeni, "ham": url, "ad": adres_adi(yeni) or yeni, "kaynak": kaynak,
                 "durum": "sirada", "boyut": 0, "inen": 0, "hiz": 0, "hata": "", "kod": "", "deneme": 0, "sonra": 0,
                 "etag": "", "dosya": "", "ayni": "", "eklenme": time.time(), "uzanti": ""}
            self.liste.insert(0, r)
            self._kaydet()
            return {"id": r["id"]}

    def _bul(self, kimlik):
        r = next((x for x in self.liste if x["id"] == kimlik), None)
        if not r:
            raise Hata("İndirme bulunamadı.")
        return r

    def duraklat(self, kimlik):
        with self.k:
            r = self._bul(kimlik)
            if r["durum"] in ("sirada", "indiriliyor", "bekliyor", "wifi"):
                r.update(durum="duraklatildi", hiz=0)
                self._kaydet()

    def devam(self, kimlik):
        with self.k:
            r = self._bul(kimlik)
            if r["durum"] in ("duraklatildi", "hata", "bekliyor"):
                r.update(durum="sirada", hata="", kod="", deneme=0, sonra=0)
                self._kaydet()

    def kaldir(self, kimlik):
        """Bitmişse yalnızca listeden siler, sürüyorsa iptal eder."""
        with self.k:
            r = self._bul(kimlik)
            r["durum"] = "iptal" if r["durum"] != "bitti" else "bitti"
            self.liste.remove(r)
            if kimlik not in self._aktif:
                self._parca(r).unlink(missing_ok=True)
            self._kaydet()

    def izleri_sil(self):
        with self.k:
            n = len(self.liste)
            self.liste = [r for r in self.liste if r["durum"] not in ("bitti", "hata")]
            for p in PARCA.glob("*.part"):
                if p.stem not in self._aktif and p.stem not in {r["id"] for r in self.liste}:
                    p.unlink(missing_ok=True)
            self._kaydet()
            return n - len(self.liste)

    def durumlar(self):
        with self.k:
            return [{a: r.get(a) for a in ALAN} for r in self.liste]

    def istatistik(self):
        t = time.localtime()
        bu = f"{t.tm_year}-{t.tm_mon:02}"
        gecen = f"{t.tm_year - 1}-12" if t.tm_mon == 1 else f"{t.tm_year}-{t.tm_mon - 1:02}"
        bos = {"adet": 0, "bayt": 0}
        with self.k:
            return {"bu": self.ist["aylar"].get(bu, bos), "gecen": self.ist["aylar"].get(gecen, bos),
                    "toplam": {"adet": self.ist["adet"], "bayt": self.ist["bayt"]}}

    # --- iç işleyiş
    @staticmethod
    def _parca(r):
        return PARCA / (r["id"] + ".part")

    def _kaydet(self):
        self._kirli = False
        json_yaz("indirmeler.json", self.liste)

    def _dongu(self):
        uyanik, son = False, 0
        while True:
            try:
                with self.k:
                    simdi = time.time()
                    adaylar = [r for r in reversed(self.liste)
                               if r["durum"] in ("sirada", "wifi") or (r["durum"] == "bekliyor" and r["sonra"] <= simdi)]
                    izin = not adaylar or not self.a["yalniz_wifi"] or ag.wifi_mi()
                    for r in adaylar:
                        if r["id"] in self._aktif or len(self._aktif) >= self.a["ayni_anda"]:
                            continue
                        if not izin:
                            r["durum"] = "wifi"
                            continue
                        r["durum"] = "indiriliyor"
                        self._aktif.add(r["id"])
                        threading.Thread(target=self._calis, args=(r,), daemon=True).start()
                    surer = bool(self._aktif) or any(r["durum"] in ("bekliyor", "sirada") for r in self.liste)
                    if self._kirli and simdi - son > 4:
                        son = simdi
                        self._kaydet()
                if surer != uyanik:  # indirme sürerken bilgisayar uyumasın, ekran kapanabilir
                    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if surer else 0x80000000)
                    uyanik = surer
            except Exception:
                istisna_yaz("İndirme döngüsü")
            time.sleep(0.4)

    def _calis(self, r):
        sonuc = {}
        try:
            self._indir(r)
        except Kalici as e:
            sonuc = {"durum": "hata", "hata": str(e), "kod": e.kod}
        except (Gecici, requests.RequestException) as e:
            if "DNSENGEL" in str(e):
                sonuc = {"durum": "hata", "hata": "Bu adres seçili DNS tarafından engellendi.", "kod": "dns"}
            elif isinstance(e, (requests.exceptions.InvalidURL, requests.exceptions.InvalidSchema,
                                requests.exceptions.TooManyRedirects)):
                sonuc = {"durum": "hata", "hata": "Bu linkten dosya alınamıyor.", "kod": ""}
            else:
                n = r["deneme"] + 1
                sure = getattr(e, "bekle", 0) or min(60, 3 * 2 ** min(n - 1, 5))
                sonuc = {"durum": "bekliyor", "deneme": n, "sonra": time.time() + sure,
                         "hata": str(e) if isinstance(e, Gecici) else "Bağlantı koptu, yeniden denenecek."}
                if n >= SON_DENEME:
                    sonuc.update(durum="hata", hata="Bağlantı kurulamadı.", kod="ag")
                if n >= 3 and any(x in str(e) for x in ("NameResolutionError", "getaddrinfo failed", "Adres bulunamadı")):
                    sonuc["kod"] = "adres"  # site kapanmış olabilir
        except OSError:
            istisna_yaz("Dosya yazma")
            sonuc = {"durum": "hata", "hata": "Dosya diske yazılamadı. Boş alanı ve klasör iznini denetleyin.", "kod": ""}
        except Exception:
            istisna_yaz("İndirme")
            sonuc = {"durum": "hata", "hata": "Beklenmeyen bir hata oldu.", "kod": ""}
        try:
            sonuc = self._arsive_bak(r, sonuc)
        except Exception:
            istisna_yaz("Arşiv araması")
        with self.k:
            self._aktif.discard(r["id"])
            r["arama"] = False
            r["hiz"] = 0
            if r["durum"] == "indiriliyor":
                r.update(sonuc)
            if r["durum"] == "iptal":
                self._parca(r).unlink(missing_ok=True)
            self._kaydet()

    def _arsive_bak(self, r, sonuc):
        """Link açılmıyorsa İnternet Arşivi'ndeki kopyaya geçer."""
        kod = sonuc.get("kod", "")
        pdf_yerine_sayfa = kod == "sayfa" and uzanti(adres_adi(r["url"])) in BELGE
        if r.get("arsiv") or r["durum"] != "indiriliyor" or not (
                kod in ("silinmis", "ag", "adres") or pdf_yerine_sayfa or (kod == "izin" and not r["kaynak"])):
            return sonuc
        r["arama"] = True
        try:
            a = tarama.arsivde_bul(r["url"])
        except tarama.KopyaYok:
            return {"durum": "hata", "kod": "yok", "hata": "PDF ne bu linkte ne de İnternet Arşivi'nde bulundu."}
        except Hata as e:  # arşive ulaşılamadı
            return sonuc if sonuc["durum"] == "bekliyor" else {"durum": "hata", "kod": "silinmis", "hata": str(e)}
        self._parca(r).unlink(missing_ok=True)
        return {"durum": "sirada", "asil": r["url"], "url": a["url"], "arsiv": a["tarih"], "etag": "", "uzanti": "",
                "boyut": 0, "inen": 0, "hata": "", "kod": "", "deneme": 0, "sonra": 0}

    def _indir(self, r):
        p = self._parca(r)
        var = p.stat().st_size if p.exists() else 0
        b = {"User-Agent": UA, "Accept-Encoding": "identity", "Accept": "application/pdf,*/*"}
        if var:
            b["Range"] = f"bytes={var}-"
            if r["etag"]:
                b["If-Range"] = r["etag"]
        with requests.get(r["url"], headers=b, stream=True, timeout=(15, 30)) as y:
            if y.status_code == 416 and var:
                m = re.search(r"/(\d+)$", y.headers.get("Content-Range", ""))
                if m and int(m[1]) == var and r["uzanti"]:
                    return self._bitir(r, p)
                p.unlink(missing_ok=True)
                raise Gecici("Baştan başlatılıyor.", 1)
            self._kod_denetle(y)
            if y.status_code == 206:
                m = re.match(r"bytes (\d+)-\d+/(\d+|\*)", y.headers.get("Content-Range", ""))
                if not m or int(m[1]) != var:
                    p.unlink(missing_ok=True)
                    raise Gecici("Baştan başlatılıyor.", 1)
                toplam = int(m[2]) if m[2] != "*" else 0
            else:
                var, toplam = 0, int(y.headers.get("Content-Length") or 0)
            etiket = y.headers.get("ETag", "")
            r["etag"] = etiket if etiket and not etiket.startswith("W/") else y.headers.get("Last-Modified", "")
            r.update(boyut=toplam, inen=var)
            ilk, zaman, sayac = var == 0, time.monotonic(), 0
            with open(p, "ab" if var else "wb") as f:
                for blok in y.iter_content(65536):
                    if ilk:
                        self._tani(r, y, blok)
                        ilk = False
                    f.write(blok)
                    r["inen"] += len(blok)
                    sayac += len(blok)
                    r["deneme"], r["hata"], self._kirli = 0, "", True
                    gecen = time.monotonic() - zaman
                    if gecen >= 0.8:
                        r["hiz"] = int(sayac / gecen)
                        zaman, sayac = time.monotonic(), 0
                    if r["durum"] != "indiriliyor":
                        return
        if ilk and not r["inen"]:
            raise Kalici("Sunucu boş dosya gönderdi.")
        if toplam and r["inen"] < toplam:
            raise Gecici("Bağlantı koptu, yeniden denenecek.")
        self._bitir(r, p)

    @staticmethod
    def _kod_denetle(y):
        k = y.status_code
        if k in (200, 206):
            return
        if k in (404, 410):
            raise Kalici("Dosya bulunamadı; link silinmiş olabilir.", "silinmis")
        if k in (401, 403):
            raise Kalici("Bu dosya için izin gerekiyor.", "izin")
        if k in (408, 425, 429) or k >= 500:
            s = y.headers.get("Retry-After", "")
            raise Gecici("Sunucu meşgul, yeniden denenecek.", min(int(s), 600) if s.isdigit() else 0)
        raise Kalici(f"Sunucu dosyayı vermedi ({k}).")

    @staticmethod
    def _tani(r, y, blok):
        tur = y.headers.get("Content-Type", "").split(";")[0].strip().lower()
        ad = baslik_adi(y.headers.get("Content-Disposition"))
        adres = adres_adi(y.url)
        eski = adres_adi(r["url"])
        for aday in (adres, eski):
            if not ad and uzanti(aday) in BELGE:
                ad = aday
        if b"%PDF-" in blok[:1024]:
            u = "pdf"
        elif re.match(rb"\s*(<!doctype html|<html|<head|<!--)", blok[:300], re.I) or tur in ("text/html", "application/xhtml+xml"):
            raise Kalici("Bu link bir dosya değil, bir web sayfası.", "sayfa")
        elif uzanti(ad) in BELGE - {"pdf"}:
            u = uzanti(ad)
        elif MIME.get(tur, "pdf") != "pdf":
            u = MIME[tur]
        elif tur in ("application/pdf", "application/x-pdf"):
            raise Kalici("Sunucunun gönderdiği dosya geçerli bir PDF değil.")
        else:
            raise Kalici("Bu dosya türü desteklenmiyor.")
        ad = ad or adres or eski or "belge"
        if uzanti(ad) != u:
            ad = temiz_ad((ad.rsplit(".", 1)[0] if uzanti(ad) in BELGE else ad) + "." + u)
        r.update(ad=ad, uzanti=u)

    def _bitir(self, r, p):
        with self.k:
            if r["durum"] != "indiriliyor":
                return
            ad = bos_ad(r["ad"])
            hedef = INDIRILENLER / ad
            os.replace(p, hedef)
            boy = hedef.stat().st_size
            r.update(durum="bitti", dosya=ad, ad=ad, boyut=boy, inen=boy, hata="", hiz=0)
            ay = self.ist["aylar"].setdefault(time.strftime("%Y-%m"), {"adet": 0, "bayt": 0})
            for s in (ay, self.ist):
                s["adet"] += 1
                s["bayt"] += boy
            json_yaz("istatistik.json", self.ist)
            self._kaydet()
        self.biten.append(ad)
        r["ayni"] = ayni_dosya(hedef)
