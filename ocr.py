"""Taranmış PDF'lere aranabilir metin ekler (OCR).

Tanımayı Windows'un kendi motoru yapar, belge bilgisayardan çıkmaz. Asıl dosyaya dokunulmaz;
tanınan metin görünmez yazı olarak Belgeler\\OCR PDF'ler klasöründeki bir kopyaya konur.
"""
import asyncio
import ctypes
import math
import os
import re
import shutil
import threading
import time
from collections import deque
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as c
from PIL import Image

import belgeler
from ortak import DONMUS, KOK, VERI, Hata, istisna_yaz

SAGDAN = ("ar", "fa", "ur", "he", "ps", "ug", "sd", "yi")
EN_BUYUK = 5000


class _Iptal(Exception):
    pass


def dil_sec():
    """Türkçe varsa Türkçe, yoksa soldan sağa yazılan ilk dil."""
    from winrt.windows.media.ocr import OcrEngine
    d = [x.language_tag for x in OcrEngine.available_recognizer_languages]
    uygun = [x for x in d if x.split("-")[0].lower() not in SAGDAN]
    return next((x for x in uygun if x.lower().startswith("tr")), uygun[0] if uygun else "")


async def _tani(im, dil):
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter
    motor = OcrEngine.try_create_from_language(Language(dil))
    if motor is None:
        raise Hata("Windows'ta Türkçe metin tanıma kurulu değil. Windows dil ayarlarından Türkçe'yi ekleyin.")
    y = DataWriter()
    y.write_bytes(im.convert("RGBA").tobytes("raw", "BGRA"))
    b = SoftwareBitmap.create_copy_from_buffer(y.detach_buffer(), BitmapPixelFormat.BGRA8, im.width, im.height)
    r = await motor.recognize_async(b)
    satirlar = []
    for s in r.lines:
        satirlar.append([(k.text, k.bounding_rect.x, k.bounding_rect.y, k.bounding_rect.width, k.bounding_rect.height)
                         for k in s.words])
    return satirlar, r.text_angle or 0.0


def _geri_dondur(x, y, w, h, aci):
    """Motor kutuları, eğikliği düzeltilmiş sayfaya göre verir; resimdeki gerçek yere çevirir."""
    if not aci:
        return x, y
    a, mx, my = math.radians(aci), w / 2, h / 2
    dx, dy = x - mx, y - my
    return mx + dx * math.cos(a) - dy * math.sin(a), my + dx * math.sin(a) + dy * math.cos(a)


def kelimeler(im, dil):
    """([(kelime, sol alt, sağ alt, sol üst)], düzeltme açısı); noktalar resim pikseli olarak."""
    def dene(donus):
        r = im if not donus else im.transpose({90: Image.ROTATE_90, 180: Image.ROTATE_180, 270: Image.ROTATE_270}[donus])
        satirlar, aci = asyncio.run(_tani(r, dil))
        w, h = im.size

        def asil(x, y):
            x, y = _geri_dondur(x, y, r.width, r.height, aci)
            return {0: (x, y), 90: (w - y, x), 180: (w - x, h - y), 270: (y, h - x)}[donus]
        cikti = []
        for s in satirlar:
            alt, ust = max((k[2] + k[4] for k in s), default=0), min((k[2] for k in s), default=0)
            for t, x, _, g, _ in s:  # satırın ortak yüksekliği: metin seçimi ve çıkarma düzgün olur
                cikti.append((t, asil(x, alt), asil(x + g, alt), asil(x, ust)))
        return cikti
    iyi, yon = dene(0), 0
    if kalite(iyi) < 0.6 or len(iyi) < 5:  # yan ya da ters taranmış olabilir
        for d in (180, 90, 270):
            b = dene(d)
            if _puan(b) > _puan(iyi):
                iyi, yon = b, d
            if len(iyi) >= 5 and kalite(iyi) >= 0.75:
                break
    if kalite(iyi) < 0.35 and not _rakamli(iyi):
        return [], 0  # anlamsız metin eklemektense hiç ekleme
    return iyi, yon


_KELIME = re.compile(r"[^\W\d_]?[^\W\d_A-ZÇĞİÖŞÜÂÎÛ]+|[A-ZÇĞİÖŞÜÂÎÛ]+")
_SESLI = re.compile(r"[aeıioöuüâîûy]", re.I)
_YIGIN = re.compile(r"[^\W\d_aeıioöuüâîûyAEIİOÖUÜÂÎÛY]{5}")


def _saglam(t):
    """Gerçek bir kelimeye ya da sayıya benziyor mu?"""
    t = t.strip(".,;:!?()[]{}«»<>'\"’‘“”…*/-–—")
    parcalar = [p for p in re.split(r"['’\-–/.]", t) if p]
    if not parcalar:
        return False
    return all(p.isdigit() or (_KELIME.fullmatch(p) and _SESLI.search(p) and not _YIGIN.search(p)) for p in parcalar)


def _harfli(l):
    return [k[0] for k in l if len(k[0]) > 2 and any(x.isalpha() for x in k[0])]


def _puan(l):
    return sum(len(t) for t in _harfli(l) if _saglam(t))


def kalite(l):
    """Harfli uzun kelimelerin ne kadarı anlamlı görünüyor (0-1)."""
    toplam = sum(len(t) for t in _harfli(l))
    return _puan(l) / toplam if toplam else 0.0


def _rakamli(l):
    """Yalnızca sayılardan oluşan sayfa (çizelge, sayfa numarası)."""
    return bool(l) and not _harfli(l) and sum(len(k[0]) > 2 and _saglam(k[0]) for k in l) * 2 >= len(l)


def _yazi_tipi(pdf):
    for ad in ("verdana.ttf", "arial.ttf", "segoeui.ttf"):
        p = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / ad
        if p.exists():
            veri = p.read_bytes()
            dizi = (ctypes.c_uint8 * len(veri)).from_buffer_copy(veri)
            t = c.FPDFText_LoadFont(pdf, dizi, len(veri), c.FPDF_FONT_TRUETYPE, True)
            if t:
                return t, dizi
    raise Hata("Beklenmeyen bir hata oldu.")


def _metin_koy(pdf, sayfa, tip, liste, w, h):
    def nokta(p):
        x, y = ctypes.c_double(), ctypes.c_double()
        # 100 kat büyütülmüş tamsayı pikselle ondalık hassasiyet korunur
        c.FPDF_DeviceToPage(sayfa, 0, 0, w * 100, h * 100, 0, int(p[0] * 100), int(p[1] * 100), x, y)
        return x.value, y.value
    for metin, sol, sag, ust in liste:
        (x0, y0), (x1, y1), (x2, y2) = nokta(sol), nokta(sag), nokta(ust)
        boy, en = math.hypot(x2 - x0, y2 - y0), math.hypot(x1 - x0, y1 - y0)
        if boy < 0.5 or en < 0.5:
            continue
        n = c.FPDFPageObj_CreateTextObj(pdf, tip, 1.0)

        def yaz(s):
            b = (s + "\0").encode("utf-16-le")
            c.FPDFText_SetText(n, ctypes.cast(ctypes.create_string_buffer(b, len(b)), ctypes.POINTER(ctypes.c_ushort)))
        yaz(metin)
        l, a, r, u = (ctypes.c_float() for _ in range(4))
        c.FPDFPageObj_GetBounds(n, l, a, r, u)
        genis = r.value - l.value
        if genis <= 0:
            c.FPDFPageObj_Destroy(n)
            continue
        yaz(metin + " ")
        c.FPDFTextObj_SetTextRenderMode(n, c.FPDF_TEXTRENDERMODE_INVISIBLE)
        boy *= 0.8
        yb = math.hypot(x2 - x0, y2 - y0)
        c.FPDFPageObj_Transform(n, (x1 - x0) / genis, (y1 - y0) / genis, (x2 - x0) / yb * boy, (y2 - y0) / yb * boy,
                                x0 + (x2 - x0) * 0.2, y0 + (y2 - y0) * 0.2)
        c.FPDFPage_InsertObject(sayfa, n)
    if not c.FPDFPage_GenerateContent(sayfa):
        raise Hata("OCR kopyası oluşturulamadı.")


def _metinli(sayfa):
    t = sayfa.get_textpage()
    try:
        return sum(x.isalnum() for x in t.get_text_bounded()) >= 20
    finally:
        t.close()


def isle(ad, dil, ilerle, iptal):
    """Kopyayı üretir, yolunu döndürür."""
    kaynak = belgeler.yol(ad)
    hazir = belgeler.ocr_kopyasi(ad)
    if hazir:  # aynı dosya için ikinci kopya oluşturulmaz
        belgeler.ocr_yerine_koy(ad, hazir)
        return hazir
    hedef = klasor()
    with belgeler._pdf:
        pdf = belgeler._ac(kaynak)
        toplam = len(pdf)
        tip = None
    gecici = VERI / "ocr.tmp"
    eklenen = 0
    try:
        dolu = []
        for i in range(toplam):
            if iptal():
                raise _Iptal
            with belgeler._pdf:
                s = pdf[i]
                dolu.append(_metinli(s))
                s.close()
        if sum(dolu) >= toplam * 0.8:  # kalanı kapak, resim ya da boş sayfadır
            raise Hata("Bu PDF'de zaten aranabilir metin var.")
        for i in range(toplam):
            if iptal():
                raise _Iptal
            ilerle(i, toplam)
            if dolu[i]:
                continue
            with belgeler._pdf:
                s = pdf[i]
                olcek = min(300 / 72, EN_BUYUK / max(s.get_width(), s.get_height(), 1))
                im = s.render(scale=olcek).to_pil().convert("RGB")
            liste, yon = kelimeler(im, dil) if min(im.size) >= 40 else ([], 0)
            with belgeler._pdf:
                if liste:
                    if tip is None:
                        tip = _yazi_tipi(pdf)
                    _metin_koy(pdf, s, tip[0], liste, *im.size)
                    if yon:  # yan ya da ters taranmış sayfa kopyada düz dursun
                        s.set_rotation((s.get_rotation() + 360 - yon) % 360)
                    eklenen += len(liste)
                s.close()
        ilerle(toplam, toplam)
        if not eklenen:
            belgeler.ocr_olmadi(ad)
            raise Hata("Bu PDF'de tanınabilecek yazı bulunamadı.")
        with belgeler._pdf:
            pdf.save(str(gecici))
            d = pdfium.PdfDocument(gecici.read_bytes())  # yazılan dosya sağlam mı?
            try:
                if len(d) != toplam or not any(_metinli(d[i]) for i in range(toplam)):
                    raise Hata("OCR kopyası oluşturulamadı.")
            finally:
                d.close()
        return _yerlestir(ad, kaynak, gecici, hedef)
    finally:
        with belgeler._pdf:
            if tip:
                c.FPDFFont_Close(tip[0])
            pdf.close()
        gecici.unlink(missing_ok=True)


def klasor():
    """Belgeler\\OCR PDF'ler; yazılabildiği baştan denenir."""
    if DONMUS:
        t = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, t) or not t.value:  # 5: Belgeler
            raise Hata("Belgeler klasörüne yazılamadı. Boş alanı ve klasör iznini denetleyin.")
        k = Path(t.value) / "OCR PDF'ler"
    else:
        k = KOK / "Belgeler" / "OCR PDF'ler"
    try:
        k.mkdir(parents=True, exist_ok=True)
        deneme = k / "~pdfindir.tmp"
        deneme.write_bytes(b"x")
        deneme.unlink()
    except OSError as e:
        raise Hata("Belgeler klasörüne yazılamadı. Boş alanı ve klasör iznini denetleyin.") from e
    return k


def _yerlestir(ad, kaynak, gecici, k):
    n, hedef = 2, k / kaynak.name
    while hedef.exists():
        hedef = k / f"{kaynak.stem} ({n}).pdf"
        n += 1
    try:
        shutil.copyfile(gecici, hedef)
    except OSError as e:
        try:
            hedef.unlink(missing_ok=True)
        except OSError:
            pass
        raise Hata("Belgeler klasörüne yazılamadı. Boş alanı ve klasör iznini denetleyin.") from e
    belgeler.ocr_yerine_koy(ad, str(hedef))
    return str(hedef)


class Ocr:
    def __init__(self, bitince=lambda asil, kopya: None):
        self._bitince = bitince
        self._k = threading.Lock()
        self._sira = deque()
        self._dur = False
        self.d = {"calisiyor": False, "ad": "", "sayfa": 0, "toplam": 0, "kalan": 0, "sonuc": []}

    def baslat(self, adlar):
        dil = dil_sec()
        if not dil:
            raise Hata("Windows'ta Türkçe metin tanıma kurulu değil. Windows dil ayarlarından Türkçe'yi ekleyin.")
        with self._k:
            for a in adlar:
                belgeler.yol(a)
                if a not in self._sira and not (self.d["calisiyor"] and a == self.d["ad"]):
                    self._sira.append(a)
            self.d["kalan"] = len(self._sira)
            if self.d["calisiyor"] or not self._sira:
                return
            self._dur = False
            self.d.update(calisiyor=True, ad=self._sira[0], sayfa=0, toplam=0)
        threading.Thread(target=self._calis, args=(dil,), daemon=True).start()

    def durdur(self):
        with self._k:
            self._sira.clear()
            self._dur = True

    def sonuclari_al(self):
        with self._k:
            s, self.d["sonuc"] = self.d["sonuc"], []
            return s

    def _calis(self, dil):
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # sürerken bilgisayar uyumasın
        while True:
            with self._k:
                if self._dur or not self._sira:
                    self.d.update(calisiyor=False, ad="", kalan=0)
                    break
                ad = self._sira.popleft()
                self.d.update(ad=ad, sayfa=0, toplam=0, kalan=len(self._sira))
            s = {"ad": ad, "yeni": "", "hata": ""}
            try:
                s["yeni"] = isle(ad, dil, lambda i, n: self.d.update(sayfa=i, toplam=n), lambda: self._dur)
                self._bitince(ad, s["yeni"])
            except _Iptal:
                continue
            except Hata as e:
                s["hata"] = str(e)
            except Exception:
                istisna_yaz("OCR")
                s["hata"] = "Beklenmeyen bir hata oldu."
            with self._k:
                self.d["sonuc"].append(s)
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
