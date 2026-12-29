"""İndirilenler klasörü: listeleme, kapak, metin, arama, dosya işlemleri."""
import base64
import ctypes
import hashlib
import io
import json
import re
import os
import subprocess
import threading
import time
import unicodedata
from ctypes import wintypes
from pathlib import Path

import pypdfium2 as pdfium

from linkler import BELGE, temiz_ad, uzanti
from ortak import INDIRILENLER, VERI, Hata, hata_yaz, json_oku, json_yaz

METIN = VERI / "metin"
_pdf = threading.RLock()  # pdfium aynı anda tek iş parçacığı ister


def _tablo():
    t = {}
    for n in list(range(0x21, 0x250)) + list(range(0x1E00, 0x1F00)):
        c = unicodedata.normalize("NFKD", chr(n))[0].lower()
        t[n] = c if len(c) == 1 else chr(n)
    t[ord("ı")] = t[ord("İ")] = "i"
    for a, b in (("’", "'"), ("‘", "'"), ("ʿ", "'"), ("ʾ", "'"), ("\n", " "), ("\r", " "), ("\t", " "), ("\u00a0", " ")):
        t[ord(a)] = b
    return t


_T = _tablo()


def katla(s):
    """Uzunluğu değiştirmeden küçük harfe ve aksansız biçime çevirir (İ/ı, â/î/û dahil)."""
    return s.translate(_T)


# Bilgisayardaki yerinden eklenen dosyalar: {tam yol: eklenme zamanı}. Bunların adı olarak tam yol kullanılır.
_ekli = None


def ekliler():
    global _ekli
    if _ekli is None:
        _ekli = json_oku("ekli.json", {})
    return _ekli


# OCR'li kopya listede asıl dosyanın yerine geçer: {"yerine": {asıl: {"kopya", "boyut"}}, "olmadi": [ad]}
_ocr = None
_OCR_ADI = re.compile(r" \(OCR(?: \d+)?\)$")


def ocr_kaydi():
    global _ocr
    if _ocr is None:
        ilk = not (VERI / "ocr.json").exists()
        _ocr = {"yerine": {}, "olmadi": [], **json_oku("ocr.json", {})}
        if ilk:
            _eski_kopyalari_esle()
    return _ocr


def _boyut(ad):
    try:
        return os.stat(os.path.join(INDIRILENLER, ad)).st_size
    except OSError:
        return None


def ocr_kopyasi(ad):
    """Dosyanın diskte duran OCR'li kopyası. Asıl dosya sonradan değiştiyse kopya geçersizdir."""
    k = ocr_kaydi()["yerine"].get(ad)
    if k and _boyut(k["kopya"]) is not None and _boyut(ad) in (None, k["boyut"]):
        return k["kopya"]
    return None


def ocr_yerine_koy(ad, kopya):
    """Listede asıl dosyanın yerine, aynı sırada OCR'li kopyası görünür."""
    k = ocr_kaydi()
    k["yerine"][ad] = {"kopya": kopya, "boyut": _boyut(ad)}
    if ad in k["olmadi"]:
        k["olmadi"].remove(ad)
    json_yaz("ocr.json", k)
    if os.path.isabs(kopya):
        ekliler()[kopya] = ekliler().get(ad) or yol(ad).stat().st_mtime
        json_yaz("ekli.json", dict(_ekli))


def ocr_olmadi(ad):
    k = ocr_kaydi()
    if ad not in k["olmadi"]:
        k["olmadi"].append(ad)
        json_yaz("ocr.json", k)


def _eski_kopyalari_esle():
    """1.5.0'ın asıl dosyanın yanına koyduğu kopyaları bir kez eşler; fazla kopyalar listeden çıkar, diskte kalır."""
    adlar = list(ekliler()) + sorted(p.name for p in INDIRILENLER.glob("*.pdf"))
    for a in sorted(adlar, key=lambda x: (len(x), x)):
        govde = a[:-4]
        asil = _OCR_ADI.sub("", govde) + a[-4:]
        if asil == a or asil not in adlar or _boyut(a) is None:
            continue
        if ocr_kopyasi(asil) is None:
            ocr_yerine_koy(asil, a)
        elif a in _ekli:
            del _ekli[a]
    json_yaz("ekli.json", dict(_ekli))
    json_yaz("ocr.json", _ocr)


def yol(ad):
    if ad in ekliler():
        if not os.path.isfile(ad):
            raise Hata("Dosya yerinde yok; taşınmış ya da silinmiş olabilir.")
        return Path(ad)
    if not ad or ad != os.path.basename(ad) or ad in (".", ".."):
        raise Hata("Geçersiz dosya adı.")
    p = INDIRILENLER / ad
    if not p.is_file():
        raise Hata("Dosya bulunamadı.")
    return p


def listele(ayar):
    fav, cikti = set(ayar["favoriler"]), []
    gizli, ocrli = set(), set()
    for asil, k in list(ocr_kaydi()["yerine"].items()):
        kopya = k["kopya"]
        if ocr_kopyasi(asil) and (kopya in ekliler() or not os.path.isabs(kopya)):
            gizli.add(asil)
            ocrli.add(kopya)
        elif _boyut(kopya) is None and _boyut(asil) is not None:
            gizli.add(kopya)  # kopya silinmiş: asıl dosya geri gelir
    for d in INDIRILENLER.iterdir():
        u = uzanti(d.name)
        if u in BELGE and d.name not in gizli and d.is_file():
            s = d.stat()
            cikti.append({"ad": d.name, "uzanti": u, "boyut": s.st_size, "tarih": s.st_mtime, "favori": d.name in fav, "ocrli": d.name in ocrli})
    for tam, zaman in list(ekliler().items()):
        if tam in gizli:
            continue
        try:
            boy, eksik = os.stat(tam).st_size, False
        except OSError:
            boy, eksik = 0, True
        cikti.append({"ad": tam, "uzanti": uzanti(tam), "boyut": boy, "tarih": zaman, "favori": tam in fav,
                      "ekli": True, "eksik": eksik, "ocrli": tam in ocrli})
    return sorted(cikti, key=lambda x: -x["tarih"])


def _ac(p):
    try:
        return pdfium.PdfDocument(p.read_bytes())  # dosyayı kilitlememek için bellekten açılır
    except pdfium.PdfiumError as e:
        raise Hata("PDF açılamadı; dosya bozuk ya da parolalı olabilir.") from e


class _Acik:
    """Okuyucu için son açılan belgeyi elde tutar."""
    anahtar = belge = None


def _belge(ad):
    p = yol(ad)
    s = p.stat()
    a = (ad, s.st_size, s.st_mtime_ns)
    if _Acik.anahtar != a:
        if _Acik.belge:
            _Acik.belge.close()
        _Acik.belge, _Acik.anahtar = None, None
        _Acik.belge = _ac(p)
        _Acik.anahtar = a
    return _Acik.belge


def _jpeg(sayfa, en, kalite=82):
    olcek = min(en / max(sayfa.get_width(), 1), 6)
    resim = sayfa.render(scale=olcek).to_pil().convert("RGB")
    b = io.BytesIO()
    resim.save(b, "JPEG", quality=kalite)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


_kapaklar = {}


def kapak(ad):
    p = yol(ad)
    s = p.stat()
    a = (ad, s.st_size, s.st_mtime_ns)
    if a not in _kapaklar:
        with _pdf:
            b = _ac(p)
            try:
                _kapaklar[a] = _jpeg(b[0], 300, 78) if len(b) else ""
            finally:
                b.close()
        if len(_kapaklar) > 400:
            _kapaklar.pop(next(iter(_kapaklar)))
    return _kapaklar[a]


def sayfa(ad, no, en=1100):
    with _pdf:
        b = _belge(ad)
        if not 0 <= no < len(b):
            raise Hata("Bu sayfa yok.")
        return {"resim": _jpeg(b[no], max(400, min(int(en), 2600)), 88), "toplam": len(b)}


def _satir_birlestir(t):
    """Satır sonunda bölünen kelimeleri birleştirir. pdfium tireyi U+FFFE, OCR ise U+00AD ile işaretler."""
    t = t.replace("\r\n", "\n").replace("\xa0", " ")
    t = re.sub(r"(?<=\w)\xad[ \t]*\n[ \t]*(?=\w)", "", t.replace("\ufffe\n", "").replace("\ufffe", ""))
    return t.replace("\xad", "-")


def metinler(ad):
    """Sayfa sayfa metin; bir kez çıkarılır, sonra diskten okunur."""
    p = yol(ad)
    s = p.stat()
    METIN.mkdir(exist_ok=True)
    dosya = METIN / (hashlib.sha1(f"2|{ad}|{s.st_size}|{s.st_mtime_ns}".encode()).hexdigest() + ".json")
    try:
        return json.loads(dosya.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    cikti = []
    with _pdf:
        b = _ac(p)
        try:
            for i in range(len(b)):
                t = b[i].get_textpage()
                cikti.append(_satir_birlestir(t.get_text_bounded()))
                t.close()
        finally:
            b.close()
    dosya.write_text(json.dumps(cikti, ensure_ascii=False), encoding="utf-8")
    return cikti


def kelimeleri_ayir(metin):
    """Virgülle ayrılan kelimeler: [(yazıldığı gibi, aranacak biçim)]"""
    cikti = {}
    for p in metin.split(","):
        p = " ".join(p.split())
        if len(p) > 1:
            cikti.setdefault(katla(p), p)
    if not cikti:
        raise Hata("En az iki harf yazın.")
    return [(p, k) for k, p in cikti.items()]


def sayfalarda_ara(metin, ad):
    """Her kelimenin geçtiği bütün sayfalar; PDF'de okunabilir metin yoksa None."""
    m = metinler(ad)
    if not any(x.strip() for x in m):
        return None
    sayfalar = [" ".join(x.split()) for x in m]
    katli = [katla(x) for x in sayfalar]
    cikti = []
    for yazi, k in kelimeleri_ayir(metin):
        bulunan, alinti = [], None
        for i, f in enumerate(katli):
            n = f.count(k)
            if n:
                bulunan.append([i + 1, n])
                if alinti is None:
                    b, t = f.find(k), sayfalar[i]
                    a, z = max(0, b - 60), min(len(t), b + len(k) + 80)
                    alinti = [("…" if a else "") + t[a:b], t[b:b + len(k)], t[b + len(k):z] + ("…" if z < len(t) else "")]
        cikti.append({"kelime": yazi, "sayfalar": bulunan, "alinti": alinti})
    return cikti


def ara(kelime, adlar):
    kelimeler = [k for _, k in kelimeleri_ayir(kelime)]
    sonuc, atlanan = [], []
    for ad in adlar:
        try:
            m = metinler(ad)
        except Hata:
            atlanan.append(ad)
            continue
        if not any(x.strip() for x in m):
            atlanan.append(ad)
            continue
        for i, ham in enumerate(m):
            t = " ".join(ham.split())
            f = katla(t)
            for k in kelimeler:
                bas = 0
                for _ in range(5):  # sayfa başına en çok 5 alıntı
                    n = f.find(k, bas)
                    if n < 0:
                        break
                    a, z = max(0, n - 70), min(len(t), n + len(k) + 90)
                    sonuc.append({"ad": ad, "sayfa": i + 1, "on": ("…" if a else "") + t[a:n], "es": t[n:n + len(k)],
                                  "son": t[n + len(k):z] + ("…" if z < len(t) else "")})
                    bas = n + len(k)
            if len(sonuc) >= 500:
                return {"sonuc": sonuc, "atlanan": atlanan, "kesildi": True}
    return {"sonuc": sonuc, "atlanan": atlanan, "kesildi": False}


def bilgi(ad):
    p = yol(ad)
    s = p.stat()
    b = {"ad": p.name, "boyut": s.st_size, "tarih": s.st_mtime, "yol": str(p), "sayfa": None, "baslik": "", "yazar": ""}
    if uzanti(ad) == "pdf":
        with _pdf:
            d = _ac(p)
            try:
                m = d.get_metadata_dict()
                b.update(sayfa=len(d), baslik=m.get("Title", ""), yazar=m.get("Author", ""))
            finally:
                d.close()
    return b


def kunye_bilgisi(ad, no):
    """PDF'in içindeki başlık ve yazar ile sayfanın basılı numarası (yazılmışsa)."""
    with _pdf:
        b = _belge(ad)
        m = b.get_metadata_dict()
        etiket = (b.get_page_label(no) or "").strip() if 0 <= no < len(b) else ""
    baslik = " ".join(m.get("Title", "").split())
    ham = _OCR_ADI.sub("", yol(ad).name.rsplit(".", 1)[0])
    if len(baslik) < 4 or baslik.lower().startswith(("microsoft word", "untitled", "adsız")) \
            or uzanti(baslik) in BELGE | {"indd", "tex", "dvi", "qxd"}:
        baslik = " ".join(ham.replace("_", " ").split())
    return {"baslik": baslik, "yazar": " ".join(m.get("Author", "").split()), "etiket": etiket}


def adlandir(ayar, ad, yeni):
    if ad in ekliler():
        raise Hata("Bilgisayardan eklenen dosyanın adı buradan değiştirilemez.")
    p = yol(ad)
    u = uzanti(ad)
    yeni = temiz_ad(yeni)
    if uzanti(yeni) != u:
        yeni += "." + u
    if yeni == ad:
        return ad
    if len(yeni) <= len(u) + 1:
        raise Hata("Geçersiz dosya adı.")
    hedef = INDIRILENLER / yeni
    if hedef.exists() and yeni.lower() != ad.lower():
        raise Hata("Bu adda bir dosya zaten var.")
    try:
        os.rename(p, hedef)
    except OSError as e:
        raise Hata("Dosya başka bir programda açık olabilir.") from e
    if ad in ayar["favoriler"]:
        ayar["favoriler"] = [yeni if x == ad else x for x in ayar["favoriler"]]
    return yeni


class _SHOP(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", ctypes.c_void_p), ("pTo", ctypes.c_void_p),
                ("fFlags", ctypes.c_uint16), ("iptal", wintypes.BOOL), ("esleme", ctypes.c_void_p), ("baslik", wintypes.LPCWSTR)]


def sil(ayar, adlar):
    """İndirilenleri Geri Dönüşüm Kutusu'na taşır. Bilgisayardan eklenenlere dokunmaz, yalnızca listeden çıkarır."""
    disari = [a for a in adlar if a in ekliler()]
    if disari:  # OCR'li kopya, yerine geçtiği asıl dosyayla birlikte çıkar
        disari += [a for a, k in ocr_kaydi()["yerine"].items() if k["kopya"] in disari and a in ekliler() and a not in disari]
        for a in disari:
            del _ekli[a]
        json_yaz("ekli.json", _ekli)
        ayar["favoriler"] = [f for f in ayar["favoriler"] if f not in disari]
        adlar = [a for a in adlar if a not in disari]
    if not adlar:
        return
    tampon = ctypes.create_unicode_buffer("\0".join(str(yol(a)) for a in adlar) + "\0\0")
    # FOF_ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
    op = _SHOP(None, 3, ctypes.cast(tampon, ctypes.c_void_p), None, 0x40 | 0x10 | 0x4 | 0x400, False, None, None)
    kod = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    kalan = [a for a in adlar if (INDIRILENLER / a).exists()]
    ayar["favoriler"] = [f for f in ayar["favoriler"] if f not in adlar or f in kalan]
    if kalan:
        hata_yaz(f"Silme kodu {kod}")
        raise Hata("Bazı dosyalar silinemedi; başka bir programda açık olabilir.")


def panoya_kopyala(adlar):
    """Dosyaları panoya koyar: WhatsApp, e-posta veya klasöre Ctrl+V ile yapıştırılır."""
    yollar = ",".join("'" + str(yol(a)).replace("'", "''").replace("’", "’’").replace("‘", "‘‘") + "'" for a in adlar)
    kod = base64.b64encode(f"Set-Clipboard -LiteralPath {yollar}".encode("utf-16-le")).decode()
    if len(kod) > 30000:
        raise Hata("Bir seferde daha az dosya seçin.")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Sta", "-EncodedCommand", kod],
                       capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode:
        raise Hata("Dosyalar panoya kopyalanamadı.")


def yerinden_ekle(yollar):
    """Dosyaları kopyalamadan, bulundukları yerle listeye ekler."""
    var, n = {os.path.normcase(x) for x in ekliler()}, 0
    for y in yollar or []:
        y = os.path.abspath(y)
        if uzanti(y) in BELGE and os.path.isfile(y) and os.path.normcase(y) not in var \
                and os.path.normcase(os.path.dirname(y)) != os.path.normcase(str(INDIRILENLER)):
            _ekli[y] = time.time()
            var.add(os.path.normcase(y))
            kopya = ocr_kopyasi(y)
            if kopya and os.path.isabs(kopya):  # daha önce OCR yapılmış
                _ekli[kopya] = _ekli[y]
            n += 1
    if n:
        json_yaz("ekli.json", _ekli)
    return n
