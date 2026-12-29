"""DNS (DoH), hız testi, Wi-Fi denetimi ve sistem DNS'i."""
import base64
import ctypes
import ipaddress
import json
import os
import random
import socket
import struct
import subprocess
import threading
import time

import requests

from ortak import Hata, hata_yaz

SAGLAYICI = {
    "google": {"ad": "Google", "ip": ["8.8.8.8", "8.8.4.4"],
               "ip6": ["2001:4860:4860::8888", "2001:4860:4860::8844"], "doh": "https://8.8.8.8/dns-query"},
    "cloudflare": {"ad": "Cloudflare", "ip": ["1.1.1.1", "1.0.0.1"],
                   "ip6": ["2606:4700:4700::1111", "2606:4700:4700::1001"], "doh": "https://1.1.1.1/dns-query"},
    "adguard": {"ad": "AdGuard", "ip": ["94.140.14.14", "94.140.15.15"],
                "ip6": ["2a10:50c0::ad1:ff", "2a10:50c0::ad2:ff"], "doh": "https://94.140.14.14/dns-query"},
}
_asil = socket.getaddrinfo


def sorgu_paketi(ad, tur=1, kimlik=0):
    parca = b"".join(bytes([len(p)]) + p for p in ad.encode("idna").strip(b".").split(b"."))
    return struct.pack(">HHHHHH", kimlik, 0x0100, 1, 0, 0, 0) + parca + b"\0" + struct.pack(">HH", tur, 1)


def _ad_atla(b, i):
    while True:
        n = b[i]
        if n == 0:
            return i + 1
        if n & 0xC0:
            return i + 2
        i += n + 1


def yanit_coz(b, tur=1):
    """(rcode, [ip], ttl) döndürür."""
    _, bayrak, soru, cevap, _, _ = struct.unpack(">HHHHHH", b[:12])
    i = 12
    for _ in range(soru):
        i = _ad_atla(b, i) + 4
    ipler, ttl = [], 300
    for _ in range(cevap):
        i = _ad_atla(b, i)
        t, _, sure, uz = struct.unpack(">HHIH", b[i:i + 10])
        i += 10
        if t == tur and uz in (4, 16):
            ipler.append(str(ipaddress.ip_address(b[i:i + uz])))
            ttl = min(ttl, sure)
        i += uz
    return bayrak & 15, ipler, ttl


class Dns:
    """Uygulamanın kendi isteklerini seçilen DNS üzerinden (şifreli) çözer."""

    def __init__(self, ayar):
        self.a = ayar
        self._onbellek = {}
        self._yerel = threading.local()
        socket.getaddrinfo = self._coz

    def temizle(self):
        self._onbellek.clear()

    def _doh(self, ad, tur):
        s = getattr(self._yerel, "s", None)
        if s is None:
            s = self._yerel.s = requests.Session()
        q = base64.urlsafe_b64encode(sorgu_paketi(ad, tur)).rstrip(b"=").decode()
        r = s.get(SAGLAYICI[self.a["dns"]]["doh"], params={"dns": q},
                  headers={"Accept": "application/dns-message"}, timeout=6)
        r.raise_for_status()
        return yanit_coz(r.content, tur)

    def _coz(self, host, port, family=0, type=0, proto=0, flags=0):
        ad = host.decode() if isinstance(host, bytes) else host
        if not self.a["dns_acik"] or not ad or "." not in ad or ad.endswith((".local", ".localhost")):
            return _asil(host, port, family, type, proto, flags)
        try:
            ipaddress.ip_address(ad)
            return _asil(host, port, family, type, proto, flags)
        except ValueError:
            pass
        anahtar = (self.a["dns"], ad.lower())
        kayit = self._onbellek.get(anahtar)
        if not kayit or kayit[0] < time.time():
            try:
                kod, ipler, ttl = self._doh(ad, 1)
                if not ipler and kod == 0:
                    kod, ipler, ttl = self._doh(ad, 28)
            except (requests.RequestException, struct.error, IndexError) as e:
                raise socket.gaierror(socket.EAI_AGAIN, "DNS yanıt vermedi") from e
            kayit = (time.time() + max(ttl, 30), ipler)
            self._onbellek[anahtar] = kayit
        ipler = kayit[1]
        if not ipler:
            raise socket.gaierror(socket.EAI_NONAME, "Adres bulunamadı")
        if all(ipaddress.ip_address(i).is_unspecified for i in ipler):
            self.a.artir("engellenen")
            raise socket.gaierror(socket.EAI_NONAME, "DNSENGEL")
        sonuc = []
        for ip in ipler:
            try:
                sonuc += _asil(ip, port, family, type, proto, flags)
            except socket.gaierror:
                pass
        if not sonuc:
            raise socket.gaierror(socket.EAI_NONAME, "Adres bulunamadı")
        return sonuc


def _udp_sure(ip):
    sureler = []
    for ad in ("example.com", "wikipedia.org", "archive.org", "github.com"):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(1.5)
        kimlik = random.randrange(65536)
        try:
            t = time.perf_counter()
            s.sendto(sorgu_paketi(ad, 1, kimlik), (ip, 53))
            while True:
                b, _ = s.recvfrom(4096)
                if b[:2] == struct.pack(">H", kimlik):
                    break
            sureler.append((time.perf_counter() - t) * 1000)
        except OSError:
            pass
        finally:
            s.close()
    return round(sorted(sureler)[len(sureler) // 2], 1) if sureler else None


def hiz_testi():
    sonuc = {}

    def olc(k):
        sonuc[k] = _udp_sure(SAGLAYICI[k]["ip"][0])
    isler = [threading.Thread(target=olc, args=(k,)) for k in SAGLAYICI]
    [t.start() for t in isler]
    [t.join() for t in isler]
    return sonuc


# --- Wi-Fi ---------------------------------------------------------------
class _IfRow(ctypes.Structure):
    _fields_ = [("ad", ctypes.c_wchar * 256), ("index", ctypes.c_ulong), ("tur", ctypes.c_ulong),
                ("mtu", ctypes.c_ulong), ("hiz", ctypes.c_ulong), ("fizuz", ctypes.c_ulong),
                ("fiz", ctypes.c_ubyte * 8), ("yonetim", ctypes.c_ulong), ("durum", ctypes.c_ulong),
                ("kalan", ctypes.c_ubyte * (12 * 4 + 4 + 256))]


def _arayuz(i):
    r = _IfRow()
    r.index = i
    return r if ctypes.windll.iphlpapi.GetIfEntry(ctypes.byref(r)) == 0 else None


def wifi_mi():
    """İnternete çıkan bağlantı Wi-Fi mi? VPN açıksa alttaki Wi-Fi'ye bakar."""
    i = ctypes.c_ulong()
    hedef = struct.unpack("<L", socket.inet_aton("1.1.1.1"))[0]
    if ctypes.windll.iphlpapi.GetBestInterface(hedef, ctypes.byref(i)):
        return False
    r = _arayuz(i.value)
    if r is None or r.tur == 71:
        return bool(r)
    if r.tur == 6 and r.fizuz and not r.ad.lower().count("tap"):
        return False
    return any((x := _arayuz(n)) and x.tur == 71 and x.durum >= 4 for n, _ in socket.if_nameindex())


# --- Bütün bilgisayarın DNS'i (yönetici onayı ister) ----------------------
def _ps(betik, sure=30):
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                        base64.b64encode(("[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ProgressPreference='SilentlyContinue';"
                                          + betik).encode("utf-16-le")).decode()],
                       capture_output=True, timeout=sure, creationflags=subprocess.CREATE_NO_WINDOW)
    return r.returncode, r.stdout.decode("utf-8", "replace").strip()


def _yonetici(betik):
    kod = base64.b64encode(betik.encode("utf-16-le")).decode()
    c, _ = _ps("try{$p=Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -PassThru -ArgumentList "
               f"'-NoProfile','-NonInteractive','-EncodedCommand','{kod}' -ErrorAction Stop; exit $p.ExitCode}}catch{{exit 99}}", 180)
    if c == 99:
        raise Hata("Yönetici izni verilmedi.")
    if c:
        hata_yaz(f"Sistem DNS betiği çıkış kodu: {c}")
        raise Hata("Bilgisayarın DNS ayarı değiştirilemedi.")


def _ip_listesi(metin):
    cikti = []
    for p in (metin or "").replace(",", " ").split():
        try:
            cikti.append(str(ipaddress.ip_address(p)))
        except ValueError:
            pass
    return cikti


def sistem_dns_ac(ayar):
    if ayar["sistem_dns_yedek"] is None:
        _, c = _ps(r"""$o=@(Get-NetAdapter -Physical|?{$_.Status -eq 'Up'}|%{$g=$_.InterfaceGuid
$a=(gp "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\$g" -ea 0).NameServer
$b=(gp "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip6\Parameters\Interfaces\$g" -ea 0).NameServer
@{guid=$g;v4="$a";v6="$b"}}); ConvertTo-Json -Compress -InputObject $o""")
        try:
            yedek = [{"guid": str(x["guid"]), "ip": _ip_listesi(x["v4"]) + _ip_listesi(x["v6"])} for x in json.loads(c)]
        except (ValueError, KeyError, TypeError):
            yedek = []
        if not yedek:
            raise Hata("Bağlı ağ bağdaştırıcısı bulunamadı.")
    else:
        yedek = ayar["sistem_dns_yedek"]
    s = SAGLAYICI[ayar["dns"]]
    adres = ",".join(f"'{i}'" for i in s["ip"] + s["ip6"])
    kimlik = ",".join("'" + _guid(y["guid"]) + "'" for y in yedek)
    onceki = ayar["sistem_dns_yedek"]
    ayar["sistem_dns_yedek"] = yedek  # önce yedek diske yazılır, sonra değişiklik yapılır
    try:
        _yonetici(f"$ErrorActionPreference='Stop';try{{Get-NetAdapter|?{{$_.InterfaceGuid -in {kimlik}}}|"
                  f"%{{Set-DnsClientServerAddress -InterfaceIndex $_.ifIndex -ServerAddresses {adres}}};"
                  "Clear-DnsClientCache}catch{exit 5}")
    except Hata as e:
        if "izni" in str(e):
            ayar["sistem_dns_yedek"] = onceki
        raise


def _guid(g):
    import uuid
    return "{" + str(uuid.UUID(g)).upper() + "}"


def sistem_dns_kapat(ayar):
    yedek = ayar["sistem_dns_yedek"]
    if yedek is None:
        return
    b = "$ErrorActionPreference='Stop';try{"
    for y in yedek:
        b += f"$a=Get-NetAdapter|?{{$_.InterfaceGuid -eq '{_guid(y['guid'])}'}};if($a){{Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex -ResetServerAddresses;"
        if y["ip"]:
            b += "Set-DnsClientServerAddress -InterfaceIndex $a.ifIndex -ServerAddresses " + ",".join(f"'{i}'" for i in _ip_listesi(" ".join(y["ip"]))) + ";"
        b += "};"
    _yonetici(b + "Clear-DnsClientCache}catch{exit 5}")
    ayar["sistem_dns_yedek"] = None


def proton_ac():
    for kok in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
        for yol in (r"Proton\VPN\ProtonVPN.Launcher.exe", r"Proton Technologies\ProtonVPN\ProtonVPN.exe"):
            tam = os.path.join(kok, yol)
            if kok and os.path.exists(tam):
                os.startfile(tam)
                return "acildi"
    os.startfile("https://protonvpn.com/download-windows")
    return "site"
