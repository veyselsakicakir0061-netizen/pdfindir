"""Sahaf — pencere, tepsi simgesi ve arayüz köprüsü."""
import ctypes
import functools
import os
import socket
import sys
import threading
import time
import urllib.parse
import winreg

import ortak
from ortak import KAYNAK, Ayarlar, Hata, hata_yaz, istisna_yaz

KAPI = 48731
SELAM = b"PDFINDIR1 "


def baska_kopya(mesaj):
    """Uygulama zaten açıksa linki ona iletir."""
    try:
        with socket.create_connection(("127.0.0.1", KAPI), 1) as s:
            s.sendall(SELAM + mesaj.encode() + b"\n")
            s.settimeout(2)
            return s.recv(16).startswith(b"TAMAM")
    except OSError:
        return False


def link_argumani():
    for a in sys.argv[1:]:
        if a.lower().startswith(("sahaf:", "pdfindir:")):  # ikincisi eski ad
            a = urllib.parse.unquote(a.split(":", 1)[1]).lstrip("/")
        if a.startswith(("http://", "https://")):
            return a[:4000]
    return ""


def guvenli(f):
    @functools.wraps(f)
    def sar(*a, **k):
        try:
            return {"ok": True, "v": f(*a, **k)}
        except Hata as e:
            return {"ok": False, "hata": str(e)}
        except Exception:
            istisna_yaz("API " + f.__name__)
            return {"ok": False, "hata": "Beklenmeyen bir hata oldu."}
    return sar


class Api:
    def __init__(self, u):
        self._u = u

    # --- genel
    @guvenli
    def baslangic(self):
        import ag
        u = self._u
        return {"ayar": u.ayar.disari(), "surum": ortak.SURUM, "klasor": str(ortak.INDIRILENLER),
                "saglayici": {k: {"ad": v["ad"], "ip": v["ip"][0]} for k, v in ag.SAGLAYICI.items()}}

    @guvenli
    def durum(self):
        import belgeler
        u = self._u
        gelen, u.gelen = u.gelen, ""
        pano, u.pano = u.pano, ""
        return {"liste": u.ind.durumlar(), "gun": u.gun.durum, "site": {**u.site.d, "bulunan": len(u.site.d["bulunan"])},
                "gelen": gelen, "pano": pano, "dns_acik": u.ayar["dns_acik"], "dns": u.ayar["dns"], "engellenen": u.ayar["engellenen"],
                "sistem_dns": u.ayar["sistem_dns_yedek"] is not None,
                "ocr": {**u.ocr.d, "sonuc": u.ocr.sonuclari_al(), "olmadi": belgeler.ocr_kaydi()["olmadi"]}}

    @guvenli
    def mini_durum(self):
        u = self._u
        return {"liste": u.ind.durumlar(), "dil": u.ayar["dil"], "tema": u.ayar["tema"]}

    @guvenli
    def ayarla(self, ad, deger):
        tur = Ayarlar.ACIK.get(ad)
        if tur is None:
            raise Hata("Geçersiz ayar.")
        if isinstance(tur, tuple):
            if deger not in tur:
                raise Hata("Geçersiz ayar.")
        else:
            deger = tur(deger)
        if ad == "hiz":
            deger = max(0.5, min(deger, 3))
        self._u.ayar[ad] = deger

    @guvenli
    def ac(self, hedef):
        izinli = {"klasor": str(ortak.INDIRILENLER), "ses": "ms-settings:speech"}
        if hedef in izinli:
            os.startfile(izinli[hedef])
        elif hedef.startswith(("https://", "http://")):
            os.startfile(hedef)

    @guvenli
    def kopyala(self, metin, html=""):
        self._u.panoya_yaz(metin, html)

    @guvenli
    def js_hata(self, metin):
        hata_yaz("ARAYÜZ " + str(metin)[:3000])

    @guvenli
    def hata_kaydi(self):
        try:
            return ortak.HATA_KAYDI.read_text(encoding="utf-8")[-20000:]
        except OSError:
            return ""

    @guvenli
    def istatistik(self):
        return self._u.ind.istatistik()

    # --- indirme
    @guvenli
    def ekle(self, metin, zorla=False):
        from linkler import linkleri_ayikla
        l = linkleri_ayikla(metin)
        if not l:
            raise Hata("Bu geçerli bir link değil.")
        return [{"url": x, **self._u.ind.ekle(x, zorla)} for x in l[:200]]

    @guvenli
    def duraklat(self, i): self._u.ind.duraklat(i)

    @guvenli
    def devam(self, i): self._u.ind.devam(i)

    @guvenli
    def kaldir(self, i): self._u.ind.kaldir(i)

    @guvenli
    def izleri_sil(self): return self._u.ind.izleri_sil()

    @guvenli
    def arsiv(self, url):
        from tarama import arsivde_bul
        return arsivde_bul(url)

    @guvenli
    def sayfada_bul(self, url):
        from linkler import linkleri_ayikla
        from tarama import sayfada_bul
        l = linkleri_ayikla(url)
        if not l:
            raise Hata("Bu geçerli bir link değil.")
        return sayfada_bul(l[0])

    @guvenli
    def site_ara(self, url, kelime):
        from linkler import linkleri_ayikla
        l = linkleri_ayikla(url)
        if not l:
            raise Hata("Bu geçerli bir link değil.")
        self._u.site.baslat(l[0], kelime)

    @guvenli
    def site_dur(self): self._u.site.durdur()

    @guvenli
    def site_sonuc(self, bas): return self._u.site.d["bulunan"][int(bas):]

    # --- dosyalar
    @guvenli
    def dosyalar(self):
        import belgeler
        return belgeler.listele(self._u.ayar)

    @guvenli
    def kapak(self, ad):
        import belgeler
        return belgeler.kapak(ad)

    @guvenli
    def dosya_ekle(self):
        import webview
        import belgeler
        s = self._u.pencere.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=True,
            file_types=("Belgeler (*.pdf;*.doc;*.docx;*.xls;*.xlsx;*.ppt;*.pptx;*.epub;*.zip;*.odt;*.rtf;*.txt)",))
        return {"secilen": len(s or []), "yeni": belgeler.yerinden_ekle(s)}

    @guvenli
    def favori(self, ad):
        import belgeler
        belgeler.yol(ad)
        f = list(self._u.ayar["favoriler"])
        f.remove(ad) if ad in f else f.append(ad)
        self._u.ayar["favoriler"] = f

    @guvenli
    def dosya_ac(self, ad):
        import belgeler
        os.startfile(belgeler.yol(ad))

    @guvenli
    def adlandir(self, ad, yeni):
        import belgeler
        yeni = belgeler.adlandir(self._u.ayar, ad, yeni)
        self._u.atif.pdf_tasi(ad, yeni)
        return yeni

    @guvenli
    def sil(self, adlar):
        import belgeler
        belgeler.sil(self._u.ayar, adlar)

    @guvenli
    def paylas(self, adlar):
        import belgeler
        belgeler.panoya_kopyala(adlar)

    @guvenli
    def bilgi(self, ad):
        import belgeler
        return belgeler.bilgi(ad)

    @guvenli
    def yazdir_diger(self, ad):
        import belgeler
        try:
            os.startfile(belgeler.yol(ad), "print")
        except OSError as e:
            raise Hata("Bu dosya türünü yazdıracak bir program bulunamadı.") from e

    # --- okuma
    @guvenli
    def sayfa(self, ad, no, en):
        import belgeler
        return belgeler.sayfa(ad, int(no), en)

    @guvenli
    def sayfa_metni(self, ad, no):
        import belgeler
        m = belgeler.metinler(ad)
        return m[int(no)] if 0 <= int(no) < len(m) else ""

    @guvenli
    def konus(self, metin, dil):
        import ses
        return ses.konus(metin, dil)

    @guvenli
    def sesler(self):
        import ses
        return ses.sesler()

    @guvenli
    def sayfalarda_ara(self, metin, ad):
        import belgeler
        belgeler.kelimeleri_ayir(metin)
        try:
            return belgeler.sayfalarda_ara(metin, ad)
        except Hata:
            return None  # bozuk ya da parolalı

    @guvenli
    def ocr_baslat(self, adlar): self._u.ocr.baslat(adlar)

    @guvenli
    def ocr_durdur(self): self._u.ocr.durdur()

    # --- araştırma
    @guvenli
    def tdv_ac(self, konu):
        import arastirma
        os.startfile(arastirma.tdv_adresi(konu))

    @guvenli
    def metni_isle(self, metin, konu):
        import arastirma
        return arastirma.metni_isle(metin, konu)

    @guvenli
    def makale_ara(self, konu):
        import arastirma
        return arastirma.makale_ara(konu)

    @guvenli
    def atiflar(self): return self._u.atif.hepsi()

    @guvenli
    def atif_kaydet(self, k): self._u.atif.kaydet(k)

    @guvenli
    def atif_onizle(self, k):
        import arastirma
        return arastirma.yaz(k)

    @guvenli
    def pdf_kunye(self, ad, no, yeniden=False): return self._u.atif.pdf_kunye(ad, int(no), bool(yeniden))

    @guvenli
    def pdf_kunye_kaydet(self, ad, k, no): self._u.atif.pdf_kaydet(ad, k, int(no))

    @guvenli
    def atif_sil(self, i): self._u.atif.sil(i)

    # --- gizli
    @guvenli
    def dns_ayarla(self, acik, saglayici):
        import ag
        if saglayici not in ag.SAGLAYICI:
            raise Hata("Geçersiz ayar.")
        self._u.ayar["dns"] = saglayici
        self._u.dns_degistir(bool(acik))

    @guvenli
    def sistem_dns(self, acik):
        import ag
        (ag.sistem_dns_ac if acik else ag.sistem_dns_kapat)(self._u.ayar)

    @guvenli
    def dns_testi(self):
        import ag
        return ag.hiz_testi()

    @guvenli
    def proton(self):
        import ag
        return ag.proton_ac()

    # --- uygulama
    @guvenli
    def guncelleme_denetle(self): return self._u.gun.denetle()

    @guvenli
    def guncelleme_yukle(self): self._u.gun.yukle()

    @guvenli
    def yeniden_baslat(self):
        if self._u.gun.durum["asama"] == "hazir":
            self._u.cik(yeniden=True)

    @guvenli
    def widget(self): self._u.widget_ac()

    @guvenli
    def goster(self): self._u.goster()

    @guvenli
    def tarayici_bagla(self):
        """sahaf: adreslerini bu exe'ye bağlar (yalnızca bu kullanıcı için)."""
        if not ortak.DONMUS:
            raise Hata("Bu özellik yalnızca exe sürümünde çalışır.")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\sahaf") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:Sahaf")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\sahaf\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'"{ortak.EXE}" "%1"')
        self._u.panoya_yaz("javascript:location.href='sahaf:'+encodeURIComponent(location.href)")


class Uygulama:
    def __init__(self, ilk_link):
        import ag
        from arastirma import Atiflar
        from guncelleme import Guncelleyici, eskiyi_sil
        from indirici import Indirici
        from ocr import Ocr
        from tarama import SiteArama
        self.ayar = Ayarlar()
        self.dns = ag.Dns(self.ayar)
        self.ind = Indirici(self.ayar)
        self.gun = Guncelleyici(self.ayar)
        self.site = SiteArama()
        self.atif = Atiflar()
        self.ocr = Ocr(self.ocr_bitti)
        self.gelen, self.pano = ilk_link, ""
        self._kendi_metni = ""
        self.pencere = self.kucuk = self.tepsi = None
        self._cikiyor = self._gizli = False
        threading.Thread(target=eskiyi_sil, daemon=True).start()

    def ocr_bitti(self, asil, kopya):
        """Favori işareti ve yazılmış künye OCR'li kopyaya geçer."""
        if asil in self.ayar["favoriler"]:
            self.ayar["favoriler"] = [kopya if x == asil else x for x in self.ayar["favoriler"] if x != kopya]
        self.atif.pdf_kopyala(asil, kopya)

    def dinle(self, sunucu):
        while True:
            try:
                c, _ = sunucu.accept()
                with c:
                    c.settimeout(2)
                    b = c.recv(8192)
                    if b.startswith(SELAM):
                        m = b[len(SELAM):].decode("utf-8", "ignore").strip()
                        if m.startswith(("http://", "https://")):
                            self.gelen = m
                        c.sendall(b"TAMAM")
                        self.goster(acilis=not m)
            except OSError:
                time.sleep(0.2)

    def goster(self, acilis=False):
        """acilis: exe'ye yeniden tıklandı; pencere saatin yanındaysa kitap ekranı bir daha oynar."""
        if self.pencere:
            if acilis and self._gizli:
                try:
                    self.pencere.evaluate_js("Acilis.oynat()")
                except Exception:  # süs; pencerenin açılmasını engellemesin
                    istisna_yaz("Açılış ekranı")
            self._gizli = False
            self.pencere.show()
            self.pencere.restore()

    def _kapaniyor(self):
        if self._cikiyor or not self.ayar["tepsi"] or not self.tepsi:
            self._cikiyor = True
            return True
        threading.Thread(target=self._gizle, daemon=True).start()
        return False

    def _gizle(self):
        self.pencere.hide()
        self._gizli = True
        if not self.ayar["tepsi_bildirildi"]:
            self.ayar["tepsi_bildirildi"] = True
            self.bildir("Uygulama saatin yanında çalışmaya devam ediyor.", "The app keeps running next to the clock.")

    def bildir(self, tr, en):
        try:
            self.tepsi.notify(tr if self.ayar["dil"] == "tr" else en, "Sahaf")
        except Exception:
            istisna_yaz("Bildirim")

    def cik(self, *_, yeniden=False):
        self._cikiyor = True
        try:
            if self.tepsi:
                self.tepsi.stop()
        except Exception:
            istisna_yaz("Tepsi kapanışı")
        with self.ind.k:
            self.ind._kaydet()
            if yeniden:
                self.gun.yeniden_baslat()
            os._exit(0)

    def dns_degistir(self, acik):
        self.dns.temizle()
        self.ayar["dns_acik"] = acik
        if self.tepsi:
            self.tepsi.update_menu()

    def tepsi_kur(self):
        import pystray
        from PIL import Image
        t = lambda tr, en: lambda _: tr if self.ayar["dil"] == "tr" else en
        self.tepsi = pystray.Icon("Sahaf", Image.open(KAYNAK / "arayuz" / "simge.png"), "Sahaf", pystray.Menu(
            pystray.MenuItem(t("Aç", "Open"), lambda *_: self.goster(), default=True),
            pystray.MenuItem(t("Mini pencere", "Mini window"), lambda *_: self.widget_ac()),
            pystray.MenuItem(t("DNS koruması", "DNS protection"), lambda *_: self.dns_degistir(not self.ayar["dns_acik"]),
                             checked=lambda _: self.ayar["dns_acik"]),
            pystray.MenuItem(t("İndirilenler klasörü", "Downloads folder"), lambda *_: os.startfile(ortak.INDIRILENLER)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(t("Çıkış", "Quit"), self.cik)))
        self.tepsi.run_detached()

    def widget_ac(self):
        import webview
        if self.kucuk:
            self.kucuk.destroy()
            return
        ekran = webview.screens[0]
        self.kucuk = webview.create_window(
            "Sahaf mini", str(KAYNAK / "arayuz" / "widget.html"), js_api=Api(self), width=340, height=212,
            x=ekran.x + ekran.width - 360, y=ekran.y + 60, frameless=True, easy_drag=False, on_top=True, resizable=False,
            background_color="#0A1530", min_size=(200, 100))
        self.kucuk.events.closed += lambda: setattr(self, "kucuk", None)

    # --- pano
    @staticmethod
    def _html_pano(govde):
        """Windows'un "HTML Format" biçimi; Word italikleri buradan alır."""
        bas = "Version:0.9\r\nStartHTML:{:010}\r\nEndHTML:{:010}\r\nStartFragment:{:010}\r\nEndFragment:{:010}\r\n"
        on, son = b"<html><body><!--StartFragment-->", b"<!--EndFragment--></body></html>"
        ic, n = govde.encode("utf-8"), len(bas.format(0, 0, 0, 0))
        a = n + len(on)
        return bas.format(n, a + len(ic) + len(son), a, a + len(ic)).encode() + on + ic + son + b"\0"

    def panoya_yaz(self, metin, html=""):
        self._kendi_metni = metin
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        k32.GlobalAlloc.restype = k32.GlobalLock.restype = ctypes.c_void_p
        k32.GlobalLock.argtypes = k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        u32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        icerik = [(13, (metin + "\0").encode("utf-16-le"))]
        if html:
            icerik.append((u32.RegisterClipboardFormatW("HTML Format"), self._html_pano(html)))
        for _ in range(10):
            if u32.OpenClipboard(None):
                break
            time.sleep(0.05)
        else:
            raise Hata("Pano meşgul, yeniden deneyin.")
        try:
            u32.EmptyClipboard()
            for tur, b in icerik:
                h = k32.GlobalAlloc(2, len(b))
                ctypes.memmove(k32.GlobalLock(h), b, len(b))
                k32.GlobalUnlock(h)
                u32.SetClipboardData(tur, h)
        finally:
            u32.CloseClipboard()

    def _pano_oku(self):
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        k32.GlobalLock.restype = ctypes.c_void_p
        k32.GlobalLock.argtypes = k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        u32.GetClipboardData.restype = ctypes.c_void_p
        if not u32.IsClipboardFormatAvailable(13) or not u32.OpenClipboard(None):
            return ""
        try:
            h = u32.GetClipboardData(13)
            p = k32.GlobalLock(h) if h else None
            if not p:
                return ""
            try:
                return ctypes.wstring_at(p)
            finally:
                k32.GlobalUnlock(h)
        finally:
            u32.CloseClipboard()

    def arka_plan(self):
        from linkler import belge_linki
        sira = ctypes.windll.user32.GetClipboardSequenceNumber()
        denetim = time.time() + 4
        while not self._cikiyor:
            time.sleep(0.7)
            try:
                yeni = ctypes.windll.user32.GetClipboardSequenceNumber()
                if yeni != sira:
                    sira = yeni
                    if self.ayar["pano"]:
                        m = self._pano_oku().strip()
                        if m != self._kendi_metni and len(m) < 4000 and m.startswith(("http://", "https://")) and " " not in m \
                                and "\n" not in m and belge_linki(m):
                            self.pano = m
                while self.ind.biten:
                    ad = self.ind.biten.pop(0)
                    self.bildir("İndirildi: " + ad, "Downloaded: " + ad)
                if time.time() > denetim:
                    denetim = time.time() + 6 * 3600
                    if self.ayar["guncelleme_denetle"] and self.gun.depo:
                        try:
                            if self.gun.denetle()["asama"] == "var":
                                s = self.gun.durum["surum"]
                                self.bildir(f"Yeni sürüm hazır: {s}", f"New version available: {s}")
                        except Hata as e:
                            hata_yaz("Güncelleme denetimi: " + str(e))
            except Exception:
                istisna_yaz("Arka plan")

    def calistir(self, sunucu):
        import webview
        threading.Thread(target=self.dinle, args=(sunucu,), daemon=True).start()
        self.pencere = webview.create_window("Sahaf", str(KAYNAK / "arayuz" / "index.html"), js_api=Api(self),
                                             width=1180, height=780, min_size=(820, 560), background_color="#070F24", text_select=True)
        self.pencere.events.closing += self._kapaniyor
        try:
            self.tepsi_kur()
        except Exception:
            istisna_yaz("Tepsi")
        threading.Thread(target=self.arka_plan, daemon=True).start()
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        webview.start(gui="edgechromium", icon=str(KAYNAK / "arayuz" / "simge.ico"), debug=bool(os.environ.get("PDFINDIR_DEBUG")))
        self.cik()


def eski_adi_birak(link):
    """PDFindir.exe adını Sahaf.exe yapar ve o adla yeniden açar. Paket exe'den okunduğu için ad değişince sürdürülemez."""
    if not ortak.DONMUS or ortak.EXE.name.lower() != "pdfindir.exe":
        return False
    import subprocess
    eski, yeni = ortak.EXE, ortak.EXE.with_name("Sahaf.exe")
    if yeni.exists():
        return False
    ortam = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    try:
        os.rename(eski, yeni)
    except OSError:
        return False
    try:
        subprocess.Popen([str(yeni), "--yenilendi"] + ([link] if link else []), env=ortam, cwd=str(yeni.parent),
                         creationflags=subprocess.DETACHED_PROCESS)
    except OSError:
        os.rename(yeni, eski)
        return False
    try:  # tarayıcıya eski adla bağlanmışsa bağlantı yeni exe'yi açsın
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\pdfindir\shell\open\command", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, f'"{yeni}" "%1"')
    except OSError:
        pass
    return True


def main():
    link = link_argumani()
    ortak.kancalari_kur()
    sunucu = None
    for _ in range(20 if "--yenilendi" in sys.argv else 1):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind(("127.0.0.1", KAPI))
            s.listen(5)
            sunucu = s
            break
        except OSError:
            s.close()
            if "--yenilendi" not in sys.argv and baska_kopya(link):
                return
            time.sleep(0.5)
    if sunucu is None:
        ctypes.windll.user32.MessageBoxW(None, "Sahaf başlatılamadı: 48731 numaralı bağlantı noktasını başka bir program kullanıyor.",
                                         "Sahaf", 0x10)
        return
    if eski_adi_birak(link):
        os._exit(0)
    try:
        ortak.yerles()
        ortak.klasorleri_kur()
        Uygulama(link).calistir(sunucu)
    except Exception:
        istisna_yaz("ÇÖKME")
        ctypes.windll.user32.MessageBoxW(None, "Sahaf beklenmedik biçimde kapandı.\nHata kaydı: " + str(ortak.HATA_KAYDI), "Sahaf", 0x10)
        os._exit(1)


if __name__ == "__main__":
    main()
