"""Ortak yollar, ayarlar ve hata kaydı."""
import ctypes
import filecmp
import json
import os
import shutil
import sys
import threading
import time
import traceback
from pathlib import Path

SURUM = "1.0.0"
# GitHub Actions derlerken burayı "kullanici/depo" olarak doldurur.
DEPO = ""

DONMUS = bool(getattr(sys, "frozen", False))
EXE = Path(sys.executable) if DONMUS else None
KOK = Path(os.environ["PDFINDIR_KOK"]) if (not DONMUS and os.environ.get("PDFINDIR_KOK")) else (
    EXE.parent if DONMUS else Path(__file__).resolve().parent.parent)
KAYNAK = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
UYGULAMA_KLASORU = "Sahaf Uygulaması"
ESKI_KLASOR = "PDF Uygulaması"  # uygulamanın adı PDFindir iken
INDIRILENLER = KOK / "indirilenler"  # exe'de yerles() bunları Belgeler'e çevirir
VERI = KOK / "veri"
HATA_KAYDI = VERI / "hata.log"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Sahaf/" + SURUM


class Hata(Exception):
    """Kullanıcıya gösterilecek hata."""


def klasorleri_kur():
    INDIRILENLER.mkdir(parents=True, exist_ok=True)
    VERI.mkdir(parents=True, exist_ok=True)


def _kok_sec(kok):
    global KOK, INDIRILENLER, VERI, HATA_KAYDI
    KOK, INDIRILENLER, VERI = kok, kok / "indirilenler", kok / "veri"
    HATA_KAYDI = VERI / "hata.log"


def yerles():
    """Klasörleri Belgeler\\Sahaf Uygulaması altına alır; exe olduğu yerde kalır.

    Öteki modüller yüklenmeden ve tek kopya olduğu kesinleştikten sonra çağrılır. Belgeler'e
    yazılamıyorsa ya da taşıma başarısızsa eski düzen (exe'nin yanı) sürer, sonraki açılışta yeniden denenir.
    """
    if not DONMUS:
        return
    try:
        t = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, t) or not t.value:  # 5: Belgeler
            raise OSError("Belgeler klasörü bulunamadı")
        yeni = Path(t.value) / UYGULAMA_KLASORU
        yeni.mkdir(parents=True, exist_ok=True)
        deneme = yeni / "~sahaf.tmp"
        deneme.write_bytes(b"x")
        deneme.unlink()
        eski = Path(t.value) / ESKI_KLASOR
        eskiden_tasi(eski, eski / "OCR PDF'ler", yeni)
        eskiden_tasi(EXE.parent, Path(t.value) / "OCR PDF'ler", yeni)
        _kok_sec(yeni)
    except Exception:
        istisna_yaz("Klasör taşıma")
        return
    try:
        bekleyeni_tasi(yeni)
    except Exception:
        istisna_yaz("Dosya taşıma")


def _kurulu(veri):
    return any((veri / a).is_file() for a in ("ayarlar.json", "indirmeler.json", "ekli.json"))


def eskiden_tasi(eski, eski_ocr, yeni):
    """Eski klasördeki (PDF Uygulaması ya da exe'nin yanı) kayıtları kopyalar; dosyaların taşınmasını tasima.json'a yazar."""
    veri = yeni / "veri"
    if _kurulu(veri) or not _kurulu(eski / "veri") or os.path.normcase(eski) == os.path.normcase(yeni):
        return
    gecici = yeni / "veri.tasiniyor"
    if gecici.exists():
        shutil.rmtree(gecici)
    shutil.copytree(eski / "veri", gecici)
    is_ = {"tasi": [[str(eski / "indirilenler"), "indirilenler"], [str(eski_ocr), "OCR PDF'ler"]], "sil": str(eski / "veri")}
    try:  # önceki taşımadan kalan iş varsa sürdürülür
        is_["tasi"] += json.loads((gecici / "tasima.json").read_text(encoding="utf-8"))["tasi"]
    except (OSError, ValueError, KeyError):
        pass
    (gecici / "tasima.json").write_text(json.dumps(is_, ensure_ascii=False), encoding="utf-8")
    if veri.exists():
        shutil.rmtree(veri)  # kurulu değil: içinde yalnızca önbellek ya da hata kaydı olabilir
    os.rename(gecici, veri)  # buraya kadar kesilirse eski kayıtlar olduğu gibi durur


def bekleyeni_tasi(yeni):
    """Yarım kalan taşımayı tamamlar. Açık olduğu için taşınamayan dosya sonraki açılışta yeniden denenir."""
    not_ = yeni / "veri" / "tasima.json"
    if not not_.is_file():
        return
    is_ = json.loads(not_.read_text(encoding="utf-8"))
    kalan = []
    for eski, ad in is_["tasi"]:
        bitti = _klasoru_tasi(Path(eski), yeni / ad)
        _yollari_duzelt(yeni / "veri", eski, str(yeni / ad))
        if not bitti:
            kalan.append([eski, ad])
    sil = is_["sil"]
    if sil:
        shutil.rmtree(sil, ignore_errors=True)
        try:
            if Path(sil).parent.name == ESKI_KLASOR:
                Path(sil).parent.rmdir()  # yalnızca boşsa silinir
        except OSError:
            pass
        sil = sil if os.path.exists(sil) else ""
    if kalan or sil:
        not_.write_text(json.dumps({"tasi": kalan, "sil": sil}, ensure_ascii=False), encoding="utf-8")
    else:
        not_.unlink()


def _klasoru_tasi(eski, yeni):
    if not eski.is_dir():
        return True
    tamam = True
    for f in [f for f in eski.rglob("*") if f.is_file()]:
        hedef = yeni / f.relative_to(eski)
        try:
            hedef.parent.mkdir(parents=True, exist_ok=True)
            n = 2
            while hedef.exists():
                if filecmp.cmp(f, hedef, shallow=False):
                    break
                hedef = hedef.with_name(f"{f.stem} ({n}){f.suffix}")
                n += 1
            if hedef.exists():
                f.unlink()
            else:
                shutil.move(str(f), str(hedef))
        except OSError:
            tamam = False
            istisna_yaz("Taşınamadı: " + f.name)
    for k in sorted((k for k in eski.rglob("*") if k.is_dir()), key=lambda k: -len(k.parts)) + [eski]:
        try:
            k.rmdir()  # yalnızca boş klasör silinir
        except OSError:
            pass
    return tamam


def _yollari_duzelt(veri, eski, yeni):
    """Kayıtlarda, taşınan dosyaların eski yolunu yenisiyle değiştirir."""
    on = os.path.normcase(eski + os.sep)

    def duzelt(x):
        if isinstance(x, dict):
            return {duzelt(a): duzelt(b) for a, b in x.items()}
        if isinstance(x, list):
            return [duzelt(a) for a in x]
        if isinstance(x, str) and os.path.normcase(x).startswith(on):
            y = os.path.join(yeni, x[len(on):])
            return y if os.path.exists(y) and not os.path.exists(x) else x
        return x
    for ad in ("ekli.json", "ocr.json", "kunyeler.json", "atiflar.json", "ayarlar.json"):
        try:
            once = json.loads((veri / ad).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sonra = duzelt(once)
        if sonra != once:
            gecici = veri / (ad + ".tmp")
            gecici.write_text(json.dumps(sonra, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(gecici, veri / ad)


def json_oku(ad, varsayilan):
    try:
        return json.loads((VERI / ad).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return varsayilan
    except (OSError, ValueError):
        hata_yaz("Okunamayan veri dosyası: " + ad)
        try:
            os.replace(VERI / ad, VERI / (ad + ".bozuk"))
        except OSError:
            pass
        return varsayilan


_yaz_kilit = threading.Lock()


def json_yaz(ad, veri):
    with _yaz_kilit:
        gecici = VERI / (ad + ".tmp")
        gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
        for deneme in range(6):  # OneDrive veya virüs tarayıcı dosyayı kısa süre tutabilir
            try:
                os.replace(gecici, VERI / ad)
                return
            except PermissionError:
                if deneme == 5:
                    raise
                time.sleep(0.1)


def hata_yaz(metin):
    try:
        if HATA_KAYDI.exists() and HATA_KAYDI.stat().st_size > 400_000:
            HATA_KAYDI.write_text(HATA_KAYDI.read_text(encoding="utf-8")[-100_000:], encoding="utf-8")
        with open(HATA_KAYDI, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] v{SURUM} {metin}\n")
    except OSError:
        pass


def istisna_yaz(baslik=""):
    hata_yaz(baslik + "\n" + traceback.format_exc())


def kancalari_kur():
    def ana(t, d, iz):
        hata_yaz("ÇÖKME\n" + "".join(traceback.format_exception(t, d, iz)))
    sys.excepthook = ana
    threading.excepthook = lambda a: ana(a.exc_type, a.exc_value, a.exc_traceback)


class Ayarlar:
    VARSAYILAN = {
        "dil": "tr", "tema": "koyu", "ses_dili": "tr", "hiz": 1.0,
        "yalniz_wifi": False, "ayni_anda": 3, "tepsi": True, "pano": True,
        "guncelleme_denetle": True, "dns_acik": False,
        "dns": "cloudflare", "engellenen": 0, "favoriler": [], "sistem_dns_yedek": None,
        "tepsi_bildirildi": False,
    }
    # Arayüzün doğrudan değiştirebileceği alanlar
    ACIK = {"dil": ("tr", "en"), "tema": ("koyu", "acik"), "ses_dili": ("tr", "en"), "hiz": float,
            "yalniz_wifi": bool, "ayni_anda": (1, 2, 3, 4, 5), "tepsi": bool, "pano": bool,
            "guncelleme_denetle": bool}

    def __init__(self):
        self._k = threading.RLock()
        self._v = {**self.VARSAYILAN, **json_oku("ayarlar.json", {})}

    def __getitem__(self, a):
        return self._v[a]

    def __setitem__(self, a, d):
        with self._k:
            self._v[a] = d
            json_yaz("ayarlar.json", self._v)

    def artir(self, a):
        with self._k:
            self[a] = self._v[a] + 1

    def disari(self):
        with self._k:
            return {k: v for k, v in self._v.items() if k != "sistem_dns_yedek"}
