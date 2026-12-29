"""Ortak yollar, ayarlar ve hata kaydı."""
import json
import os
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
INDIRILENLER = KOK / "indirilenler"
VERI = KOK / "veri"
HATA_KAYDI = VERI / "hata.log"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PDFindir/" + SURUM


class Hata(Exception):
    """Kullanıcıya gösterilecek hata."""


def klasorleri_kur():
    INDIRILENLER.mkdir(parents=True, exist_ok=True)
    VERI.mkdir(parents=True, exist_ok=True)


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
        "guncelleme_denetle": True, "depo": "", "dns_acik": False,
        "dns": "cloudflare", "engellenen": 0, "favoriler": [], "sistem_dns_yedek": None,
        "tepsi_bildirildi": False,
    }
    # Arayüzün doğrudan değiştirebileceği alanlar
    ACIK = {"dil": ("tr", "en"), "tema": ("koyu", "acik"), "ses_dili": ("tr", "en"), "hiz": float,
            "yalniz_wifi": bool, "ayni_anda": (1, 2, 3, 4, 5), "tepsi": bool, "pano": bool,
            "guncelleme_denetle": bool, "depo": str}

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
