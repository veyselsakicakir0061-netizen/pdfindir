"""GitHub sürümlerinden (Releases) uygulama içi güncelleme."""
import hashlib
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import requests

import ortak
from ortak import Hata, istisna_yaz

DOSYA = "Sahaf.exe"


def surum_sayisi(s):
    return tuple(int(x) for x in re.findall(r"\d+", s or "")[:3])


def eskiyi_sil():
    if ortak.EXE:
        Path(str(ortak.EXE) + ".yeni").unlink(missing_ok=True)
        for _ in range(20):  # önceki sürüm kapanırken dosyasını kısa süre tutar
            try:
                Path(str(ortak.EXE) + ".eski").unlink(missing_ok=True)
                ortak.EXE.with_name("PDFindir.exe.eski").unlink(missing_ok=True)
                return
            except OSError:
                time.sleep(1)


def degistir(exe, yeni):
    """Çalışan exe silinemez ama adı değiştirilebilir: eskisini kenara al, yenisini yerine koy."""
    eski = Path(str(exe) + ".eski")
    eski.unlink(missing_ok=True)
    os.rename(exe, eski)
    try:
        os.rename(yeni, exe)
    except OSError:
        os.rename(eski, exe)
        raise


class Guncelleyici:
    def __init__(self, ayar):
        self.a = ayar
        self.durum = {"asama": "bos", "yuzde": 0, "surum": "", "not": "", "hata": ""}
        self._varlik = None
        self._k = threading.Lock()

    @property
    def depo(self):
        return ortak.DEPO

    def denetle(self):
        if not self.depo:
            raise Hata("Bu kopyada güncelleme kapalı.")
        if self.durum["asama"] in ("indiriliyor", "hazir"):
            return self.durum
        try:
            r = requests.get(f"https://api.github.com/repos/{self.depo}/releases/latest", timeout=15,
                             headers={"Accept": "application/vnd.github+json", "User-Agent": "Sahaf"})
        except requests.RequestException as e:
            raise Hata("Güncelleme sunucusuna ulaşılamadı.") from e
        if r.status_code == 404:
            raise Hata("Yayımlanmış sürüm bulunamadı.")
        if r.status_code != 200:
            raise Hata("Güncelleme sunucusu şu an yanıt vermiyor.")
        j = r.json()
        if surum_sayisi(j.get("tag_name")) <= surum_sayisi(ortak.SURUM):
            self.durum = {**self.durum, "asama": "guncel", "surum": ortak.SURUM, "hata": ""}
            return self.durum
        self._varlik = next((v for v in j.get("assets", []) if v["name"] == DOSYA), None)
        if not self._varlik:
            raise Hata("Yeni sürümün exe dosyası henüz hazır değil. Birkaç dakika sonra deneyin.")
        self.durum = {"asama": "var", "yuzde": 0, "surum": j["tag_name"].lstrip("v"),
                      "not": (j.get("body") or "")[:3000], "hata": ""}
        return self.durum

    def yukle(self):
        if not ortak.DONMUS:
            raise Hata("Güncelleme yalnızca exe sürümünde çalışır.")
        with self._k:
            if self.durum["asama"] != "var":
                raise Hata("Yüklenecek güncelleme yok.")
            self.durum["asama"] = "indiriliyor"
        threading.Thread(target=self._indir, daemon=True).start()

    def _indir(self):
        yeni = Path(str(ortak.EXE) + ".yeni")
        try:
            self.dosyayi_al(self._varlik, yeni)
            degistir(ortak.EXE, yeni)
            self.durum["asama"] = "hazir"
        except Exception as e:
            istisna_yaz("Güncelleme")
            yeni.unlink(missing_ok=True)
            self.durum.update(asama="var", hata=str(e) if isinstance(e, Hata) else "Güncelleme indirilemedi. Yeniden deneyin.")

    def dosyayi_al(self, varlik, hedef):
        beklenen = (varlik.get("digest") or "")
        if not beklenen.startswith("sha256:"):
            raise Hata("Güncellemenin doğrulama özeti yok; güvenlik için yüklenmedi.")
        ozet, inen = hashlib.sha256(), 0
        with requests.get(varlik["browser_download_url"], stream=True, timeout=(15, 60),
                          headers={"User-Agent": "Sahaf"}) as r:
            r.raise_for_status()
            with open(hedef, "wb") as f:
                for b in r.iter_content(262144):
                    f.write(b)
                    ozet.update(b)
                    inen += len(b)
                    self.durum["yuzde"] = round(inen * 100 / max(varlik["size"], 1))
        if ozet.hexdigest() != beklenen[7:].lower():
            raise Hata("İndirilen güncelleme doğrulanamadı; yüklenmedi.")

    @staticmethod
    def yeniden_baslat():
        ortam = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
        subprocess.Popen([str(ortak.EXE), "--yenilendi"], env=ortam, cwd=str(ortak.KOK),
                         creationflags=subprocess.DETACHED_PROCESS)
