"""İnternetsiz motor testleri: python testler/test_motor.py"""
import http.server
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

KOK = tempfile.mkdtemp(prefix="pdfindir-test-")
os.environ["PDFINDIR_KOK"] = KOK
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

import ag  # noqa: E402
import arastirma  # noqa: E402
import belgeler  # noqa: E402
import guncelleme  # noqa: E402
import linkler  # noqa: E402
import ortak  # noqa: E402
import tarama  # noqa: E402
from indirici import Indirici  # noqa: E402

ortak.klasorleri_kur()


def pdf_yap(metin, dolgu=0):
    ic = f"BT /F1 24 Tf 72 700 Td ({metin}) Tj ET".encode()
    n = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
         b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
         b"<</Length %d>>stream\n%s\nendstream" % (len(ic), ic), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
         b"<</Length %d>>stream\n%s\nendstream" % (dolgu, os.urandom(dolgu))]
    b, yer = b"%PDF-1.4\n", []
    for i, x in enumerate(n, 1):
        yer.append(len(b))
        b += b"%d 0 obj%s endobj\n" % (i, x)
    x = len(b)
    b += b"xref\n0 7\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % y for y in yer)
    return b + b"trailer<</Size 7/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x


BUYUK, KUCUK = pdf_yap("Buyuk dosya", 3_000_000), pdf_yap("Tasavvuf hakkinda bir metin")
sayac, araliklar = {}, []


robots = [b"/yasak"]


class S(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a): pass

    def yolla(self, kod, veri, tur="application/pdf", **b):
        self.send_response(kod)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(veri)))
        for k, v in b.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(veri)

    def do_GET(self):
        y = self.path
        n = sayac[y] = sayac.get(y, 0) + 1
        if y == "/kopan.pdf":  # her istekte 1 MB gönderip bağlantıyı koparır
            m = re.match(r"bytes=(\d+)-", self.headers.get("Range", ""))
            a = int(m[1]) if m else 0
            araliklar.append(a)
            self.send_response(206 if m else 200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("ETag", '"abc"')
            self.send_header("Content-Length", str(len(BUYUK) - a))
            if m:
                self.send_header("Content-Range", f"bytes {a}-{len(BUYUK) - 1}/{len(BUYUK)}")
            self.end_headers()
            self.wfile.write(BUYUK[a:a + 1_200_000])
            self.close_connection = True
        elif y == "/yavas.pdf":
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(len(BUYUK)))
            self.end_headers()
            try:
                for i in range(0, len(BUYUK), 60000):
                    self.wfile.write(BUYUK[i:i + 60000])
                    time.sleep(0.05)
            except OSError:
                pass
        elif y == "/mesgul.pdf":
            self.yolla(503, b"x", Retry_After="1") if n == 1 else self.yolla(200, KUCUK)
        elif y == "/adli":
            self.yolla(200, KUCUK, "application/octet-stream", Content_Disposition="attachment; filename*=UTF-8''%C5%9Feyh%20risalesi.pdf")
        elif y == "/ic.pdf":
            self.yolla(200, KUCUK)
        elif y == "/robots.txt":
            self.yolla(200, b"User-agent: *\nDisallow: " + robots[0], "text/plain")
        elif y == "/mesgul_belge.pdf":
            self.yolla(429, b"cok istek", "text/html")
        elif y == "/yasak.pdf":
            self.yolla(200, KUCUK)
        elif y in ("/", "/alt", "/yasak"):
            h = {"/": '<a href="/alt">alt</a><a href="/yasak">y</a><a href="/ic.pdf">Tasavvuf <b>kitabı</b></a>',
                 "/alt": '<a href="baska.pdf?x=1">Fıkıh</a><a href="/">ana</a>', "/yasak": '<a href="/gizli.pdf">g</a>'}[y]
            self.yolla(200, ("<!doctype html><html>" + h).encode(), "text/html; charset=utf-8")
        elif y == "/sahte.pdf":
            self.yolla(200, b"<html>ana sayfa", "text/html")
        else:
            self.yolla(404, b"yok", "text/plain")


sunucu = http.server.ThreadingHTTPServer(("127.0.0.1", 0), S)
sunucu.daemon_threads = True
sunucu.handle_error = lambda *a: None  # bilerek koparılan bağlantılar
threading.Thread(target=sunucu.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{sunucu.server_port}"


def bekle(f, sure=25):
    son = time.time() + sure
    while time.time() < son:
        if f():
            return
        time.sleep(0.05)
    raise AssertionError("zaman aşımı")


def test_linkler():
    c = lambda u: linkler.cevir(u)[0]
    assert "id=ABC_1" in c("https://drive.google.com/file/d/ABC_1/view?usp=sharing")
    assert "id=XY" in c("https://drive.google.com/open?id=XY")
    assert c("https://docs.google.com/document/d/AA/edit") == "https://docs.google.com/document/d/AA/export?format=pdf"
    assert c("https://docs.google.com/presentation/d/AA/edit#s") == "https://docs.google.com/presentation/d/AA/export/pdf"
    assert c("https://www.dropbox.com/s/a/b.pdf?rlkey=1&dl=0") == "https://www.dropbox.com/s/a/b.pdf?rlkey=1&dl=1"
    assert c("https://github.com/a/b/blob/main/c d.pdf").endswith("/a/b/raw/main/c d.pdf")
    assert c("https://arxiv.org/abs/1706.03762v2") == "https://arxiv.org/pdf/1706.03762v2"
    assert linkler.linkleri_ayikla("bak: https://a.com/x_(1).pdf, ve http://b.com/y.pdf") == ["https://a.com/x_(1).pdf", "http://b.com/y.pdf"]
    v = "https://tr.wikisource.org/wiki/Dosya:D%C3%82F%C4%B0'%C3%9C'L-GUM.pdf"
    assert linkler.linkleri_ayikla(v) == [v] and linkler.linkleri_ayikla(f"<a href='{U}/a.pdf'>") == [U + "/a.pdf"]
    assert linkler.linkleri_ayikla("'https://a.com/x.pdf','https://b.com/y.pdf'") == ["https://a.com/x.pdf", "https://b.com/y.pdf"]
    assert c(v) == "https://tr.wikisource.org/wiki/Special:Redirect/file/D%C3%82F%C4%B0%27%C3%9C%27L-GUM.pdf" and c(c(v)) == c(v)
    assert linkler.belge_linki(v) and not linkler.belge_linki(v.replace("Dosya:", "Dizin:"))
    assert c("https://tr.wikipedia.org/wiki/Trabzon") == "https://tr.wikipedia.org/wiki/Trabzon"
    assert linkler.baslik_adi('attachment; filename="a/b.pdf"') == "a b.pdf"
    assert linkler.temiz_ad("CON.pdf") == "_CON.pdf"


def test_indirme():
    def yanitsiz(url):
        raise ortak.Hata("yanıt yok")
    asil, tarama.arsivde_bul = tarama.arsivde_bul, yanitsiz
    try:
        indirme_adimlari()
    finally:
        tarama.arsivde_bul = asil


def indirme_adimlari():
    i = Indirici(ortak.Ayarlar())
    al = lambda k: next(r for r in i.liste if r["id"] == k)
    ind = ortak.INDIRILENLER
    k = i.ekle(U + "/kopan.pdf")["id"]
    m = i.ekle(U + "/mesgul.pdf")["id"]
    bekle(lambda: al(k)["durum"] == al(m)["durum"] == "bitti", 40)
    assert (ind / "kopan.pdf").read_bytes() == BUYUK
    assert araliklar[0] == 0 and araliklar[1] > 0 and len(araliklar) >= 3, araliklar
    assert "ayni" in i.ekle(U + "/kopan.pdf")

    a = i.ekle(U + "/adli")["id"]
    y = i.ekle(U + "/yok.pdf")["id"]
    s = i.ekle(U + "/alt")["id"]
    bekle(lambda: al(a)["durum"] == "bitti" and al(y)["durum"] == al(s)["durum"] == "hata")
    assert al(a)["dosya"] == "şeyh risalesi.pdf" and al(y)["kod"] == "silinmis" and al(s)["kod"] == "sayfa"
    bekle(lambda: al(a)["ayni"] == "mesgul.pdf")

    w = i.ekle(U + "/yavas.pdf")["id"]
    bekle(lambda: al(w)["inen"] > 200_000)
    i.duraklat(w)
    time.sleep(0.5)
    n = al(w)["inen"]
    time.sleep(0.4)
    assert al(w)["durum"] == "duraklatildi" and al(w)["inen"] == n
    i.devam(w)
    bekle(lambda: al(w)["durum"] == "indiriliyor" and al(w)["inen"] > 100_000)
    i.kaldir(w)
    bekle(lambda: w not in i._aktif)
    assert not (ind / "yavas.pdf").exists() and not (ortak.VERI / "parca" / (w + ".part")).exists()
    assert i.istatistik()["bu"]["adet"] == 3
    assert i.izleri_sil() == 5 and (ind / "kopan.pdf").exists()


def test_arsiv():
    k = lambda *l: tarama.en_iyi_kopya([[z, "u", t, b] for z, t, b in l])
    p = "application/pdf"
    assert k(("1", p, "4664175"), ("2", p, "4617585"), ("3", "text/plain", "9000000"), ("4", p, "812"))[0] == "2"
    assert k(("1", p, "812")) is None and k() is None
    i = Indirici(ortak.Ayarlar())
    al = lambda k: next(r for r in i.liste if r["id"] == k)

    def sahte(url):
        if "kopyasiz" in url:
            raise tarama.KopyaYok("yok")
        if "mesgularsiv" in url:
            raise ortak.Hata("İnternet Arşivi şu an yanıt vermiyor.")
        return {"url": U + "/adli", "tarih": "01.02.2020"}
    asil, tarama.arsivde_bul = tarama.arsivde_bul, sahte
    try:
        s, h, y, m = (i.ekle(U + x)["id"] for x in ("/silinen.pdf", "/sahte.pdf", "/kopyasiz.pdf", "/mesgularsiv.pdf"))
        bekle(lambda: al(s)["durum"] == al(h)["durum"] == "bitti" and al(y)["durum"] == al(m)["durum"] == "hata")
        assert al(s)["arsiv"] == "01.02.2020" and al(y)["kod"] == "yok" and al(m)["kod"] == "silinmis"
        assert "ayni" in i.ekle(U + "/silinen.pdf")
    finally:
        tarama.arsivde_bul = asil


def test_tarama():
    sayfa = "".join(f'<a href="{h}">x</a>' for h in ("/wiki/Dosya:A'B_C.pdf", "/wiki/Dizin:A%27B_C.pdf", "https://commons.wikimedia.org/wiki/File:A%27B_C.pdf",
                    "https://upload.wikimedia.org/wikipedia/commons/2/20/A%27B_C.pdf?utm_source=x", "/wiki/%C3%96zel:SayfayaBa%C4%9Flant%C4%B1lar/Dosya:A%27B_C.pdf", "/wiki/Dosya:D.pdf"))
    b, diger = tarama.ayristir("https://tr.wikisource.org/wiki/Dosya:A'B_C.pdf", sayfa)
    assert [x["ad"] for x in b] == ["A'B C.pdf", "D.pdf"] and "https://tr.wikisource.org/wiki/Dizin:A%27B_C.pdf" in diger, b
    s = tarama.sayfada_bul(U + "/")
    assert [x["ad"] for x in s] == ["Tasavvuf kitabı"], s
    t = tarama.SiteArama()
    t.baslat(U + "/", "")
    bekle(lambda: t.d["bitti"])
    assert {x["dosya"] for x in t.d["bulunan"]} == {"ic.pdf", "baska.pdf"}, t.d
    t.baslat(U + "/", "FIKIH")
    bekle(lambda: t.d["bitti"])
    assert [x["dosya"] for x in t.d["bulunan"]] == ["baska.pdf"]
    # Verilen sayfa kapalı olsa da açılır; kalanı için robots.txt geçerlidir
    t.baslat(U + "/yasak", "")
    bekle(lambda: t.d["bitti"])
    assert {x["dosya"] for x in t.d["bulunan"]} == {"gizli.pdf", "ic.pdf", "baska.pdf"} and not t.d["hata"], t.d
    assert tarama.sayfada_bul(U + "/mesgul_belge.pdf")[0]["ad"] == "mesgul belge.pdf"
    robots[0] = b"/"
    try:
        for u, dosya in (("/yasak.pdf", "yasak.pdf"), ("/mesgul_belge.pdf", "mesgul_belge.pdf"), ("/", "ic.pdf")):
            t.baslat(U + u, "")
            bekle(lambda: t.d["bitti"])
            assert [x["dosya"] for x in t.d["bulunan"]] == [dosya] and t.d["sayfa"] == 1 and "yalnızca" in t.d["hata"], t.d
    finally:
        robots[0] = b"/yasak"


def test_belgeler():
    a = ortak.Ayarlar()
    (ortak.INDIRILENLER / "tek.pdf").write_bytes(KUCUK)
    (ortak.INDIRILENLER / "bozuk.pdf").write_bytes(b"%PDF-1.4 bozuk")
    r = belgeler.sayfalarda_ara("TASAVVUF  hakkında", "tek.pdf")
    assert r[0]["sayfalar"] == [[1, 1]] and r[0]["alinti"][1] == "Tasavvuf hakkinda", r
    try:
        belgeler.sayfalarda_ara("tasavvuf", "bozuk.pdf")
        raise AssertionError("bozuk PDF açıldı")
    except ortak.Hata:
        pass
    s = belgeler.sayfalarda_ara("tasavvuf, METİN,Trabzon,, tasavvuf", "tek.pdf")
    assert [(x["kelime"], x["sayfalar"]) for x in s] == [("tasavvuf", [[1, 1]]), ("METİN", [[1, 1]]), ("Trabzon", [])], s
    assert belgeler.kapak("tek.pdf").startswith("data:image/jpeg")
    assert belgeler.sayfa("tek.pdf", 0)["toplam"] == 1
    a["favoriler"] = ["tek.pdf"]
    assert belgeler.adlandir(a, "tek.pdf", "yeni: ad") == "yeni ad.pdf" and a["favoriler"] == ["yeni ad.pdf"]
    for kotu in ("../ortak.py", "..", "a/b"):
        try:
            belgeler.yol(kotu)
            raise AssertionError(kotu)
        except ortak.Hata:
            pass
    assert belgeler.katla("İSTANBUL Iğdır ÂLÎ") == "istanbul igdir ali"


def test_yerinden_ekle():
    a, dis = ortak.Ayarlar(), Path(tempfile.mkdtemp()) / "Benim kitabım.pdf"
    dis.write_bytes(KUCUK)
    onceki = sorted(x.name for x in ortak.INDIRILENLER.iterdir())
    assert belgeler.yerinden_ekle([str(dis), str(dis).upper(), str(dis.parent / "yok.pdf")]) == 1
    ad = str(dis)
    assert sorted(x.name for x in ortak.INDIRILENLER.iterdir()) == onceki  # kopya yok
    k = next(x for x in belgeler.listele(a) if x["ad"] == ad)
    assert k["ekli"] and not k["eksik"] and k["boyut"] == len(KUCUK)
    assert belgeler.kapak(ad) and belgeler.sayfalarda_ara("tasavvuf", ad)[0]["sayfalar"] == [[1, 1]]
    assert belgeler.bilgi(ad)["ad"] == "Benim kitabım.pdf"
    belgeler._ekli = None  # uygulama yeniden açılmış gibi
    assert ad in belgeler.ekliler()
    try:
        belgeler.adlandir(a, ad, "x")
        raise AssertionError
    except ortak.Hata:
        pass
    belgeler.sil(a, [ad])
    assert dis.read_bytes() == KUCUK and ad not in belgeler.ekliler()  # asıl dosya duruyor
    try:
        belgeler.yol(ad)
        raise AssertionError
    except ortak.Hata:
        pass
    belgeler.yerinden_ekle([ad])
    dis.unlink()
    assert next(x for x in belgeler.listele(a) if x["ad"] == ad)["eksik"]
    belgeler.sil(a, [ad])


def test_dns():
    paket = ag.sorgu_paketi("a.com", 1, 7)
    yanit = paket[:2] + b"\x81\x80\0\1\0\1\0\0\0\0" + paket[12:] + b"\xc0\x0c\0\1\0\1\0\0\0\x3c\0\4\x01\x02\x03\x04"
    assert ag.yanit_coz(yanit) == (0, ["1.2.3.4"], 60)
    a = ortak.Ayarlar()
    d = ag.Dns(a)
    d._doh = lambda ad, tur: (0, ["0.0.0.0"], 60)
    a["dns_acik"] = True
    try:
        import socket
        socket.getaddrinfo("reklam.example.com", 443)
        raise AssertionError
    except OSError as e:
        assert "DNSENGEL" in str(e) and a["engellenen"] == 1
    finally:
        a["dns_acik"] = False


def test_atif():
    m = arastirma.metni_isle("TASAVVUF\nMüellif:\nREŞAT ÖNGÖREN\n" + "Tasavvuf bu uzun paragrafta anlatılan konudur ve yeterince uzundur, evet öyle.\n"
                             + "Bu paragraf bambaşka bir konudan söz eder ve aranan kelimeyi hiç içermez, tamam.\nBİBLİYOGRAFYA\nSerrâc, el-Lümaʿ.\nKuşeyrî, er-Risâle.\n\n"
                             "Bu bölüm ilk olarak 2011 yılında İstanbul'da basılan 40. cildinde, 119-126 numaralı sayfalarda yer almıştır.", "tasavvuf")
    k = m["kunye"]
    assert k["yazar"] == "Reşat Öngören" and len(m["bolumler"]) == 1 and len(m["kaynakca"]) == 2, m
    assert arastirma.dipnot(k) == "Reşat Öngören, “Tasavvuf,” Türkiye Diyanet Vakfı İslâm Ansiklopedisi (İstanbul: TDV Yayınları, 2011), 40:119-126.", arastirma.dipnot(k)
    assert arastirma.kaynakca(k).startswith("Öngören, Reşat. “Tasavvuf.” ")
    assert arastirma.tdv_adresi("Ebû Hanîfe") == "https://islamansiklopedisi.org.tr/ebu-hanife"
    at = arastirma.Atiflar()
    for y in ("Ali Zeki", "Veli Çelik", "Can Demir", "İsa Şahin", "Oya Işık"):
        at.kaydet({"tur": "kitap", "yazar": y, "baslik": "X"})
    assert [x["yazar"].split()[1] for x in at.hepsi()] == ["Çelik", "Demir", "Işık", "Şahin", "Zeki"]


def test_pdf_atif():
    (ortak.INDIRILENLER / "Klasik_Çağ.pdf").write_bytes(KUCUK)
    at = arastirma.Atiflar()
    k = at.pdf_kunye("Klasik_Çağ.pdf", 1)
    assert k["baslik"] == "Klasik Çağ" and k["sayfa"] == "1" and not k["kayitli"], k
    k.update(yazar="Halil İnalcık", baslik="Klasik Çağ", yer="İstanbul", yayinevi="YKY", yil="2003", sayfa="45", pdf="Klasik_Çağ.pdf")
    y = arastirma.yaz(k)
    assert y["dipnot_html"] == "Halil İnalcık, <i>Klasik Çağ</i> (İstanbul: YKY, 2003), 45.", y
    assert y["kaynakca_html"] == "İnalcık, Halil. <i>Klasik Çağ</i>. İstanbul: YKY, 2003.", y
    at.pdf_kaydet("Klasik_Çağ.pdf", k, 1)
    at = arastirma.Atiflar()
    s = at.pdf_kunye("Klasik_Çağ.pdf", 3)
    assert s["sayfa"] == "47" and s["yazar"] == "Halil İnalcık" and s["kayitli"]  # basılı numara farkı hatırlanır
    at.pdf_tasi("Klasik_Çağ.pdf", "yeni.pdf")
    assert "yeni.pdf" in at.pdfler
    m = arastirma.yaz({"tur": "makale", "yazar": "A B", "baslik": "C <x>", "eser": "D", "sayfa": "7", "aralik": "5-20", "pdf": "x"})
    assert m["dipnot"].endswith(": 7.") and m["kaynakca"].endswith(": 5-20.") and "&lt;x&gt;" in m["dipnot_html"]
    import main
    h = main.Uygulama._html_pano("<i>Çağ</i>")
    a, z = (int(re.search(x + rb":(\d+)", h)[1]) for x in (b"StartFragment", b"EndFragment"))
    assert h[a:z].decode() == "<i>Çağ</i>"


def test_ocr():
    import ocr
    from PIL import Image
    assert belgeler._satir_birlestir("ineme\xad\xa0\r\ndikleri mem\ufffe\r\nleket Anadolu \xad Bağdat") == "inemedikleri memleket Anadolu - Bağdat"
    assert ocr._saglam("Trabzon'da,") and ocr._saglam("1461") and not ocr._saglam("xypaıyauqo.1Qî")
    kapak, bos = Image.new("L", (800, 1100), 245), Image.new("L", (800, 1100), 250)
    kapak.save(ortak.INDIRILENLER / "tarama.pdf", save_all=True, append_images=[bos], resolution=100)
    asil, onceki = (ortak.INDIRILENLER / "tarama.pdf").read_bytes(), ocr.kelimeler
    kutu = lambda t, x, y: (t, (x, y + 40), (x + 30 * len(t), y + 40), (x, y))
    sayfalar = iter([([kutu("Tarihî", 200, 300), kutu("Trabzon", 420, 300), kutu("şehrinde", 200, 400), kutu("çalışma", 500, 400)], 0), ([], 0)])
    ocr.kelimeler = lambda im, dil: next(sayfalar)
    try:
        y = ocr.isle("tarama.pdf", "tr", lambda *a: None, lambda: False)
    finally:
        ocr.kelimeler = onceki
    assert Path(y).parent.name == "OCR PDF'ler" and Path(y).name == "tarama.pdf" and (ortak.INDIRILENLER / "tarama.pdf").read_bytes() == asil
    assert " ".join(belgeler.metinler(y)[0].split()) == "Tarihî Trabzon şehrinde çalışma", belgeler.metinler(y)
    assert belgeler.sayfalarda_ara("trabzon şehrinde", y)[0]["sayfalar"] == [[1, 1]]
    assert belgeler.sayfa("tarama.pdf", 0, 600)["resim"] == belgeler.sayfa(y, 0, 600)["resim"]  # görünüm değişmez
    ayar = {"favoriler": []}
    gorunen = lambda: [x["ad"] for x in belgeler.listele(ayar)]
    assert y in gorunen() and "tarama.pdf" not in gorunen()  # OCR'li olan asıl dosyanın yerine geçti
    assert ocr.isle("tarama.pdf", "tr", lambda *a: None, lambda: False) == y  # ikinci kopya oluşmaz
    assert len(list(Path(y).parent.iterdir())) == 1
    os.rename(y, y + ".x")
    assert "tarama.pdf" in gorunen() and y not in gorunen()  # kopya silinirse asıl dosya geri gelir
    os.rename(y + ".x", y)

    # metni olan PDF'e OCR yapılmaz
    from pypdfium2 import PdfDocument
    d = PdfDocument(y)
    d.del_page(1) if hasattr(d, "del_page") else d.__delitem__(1)
    d.save(str(ortak.INDIRILENLER / "metinli.pdf"))
    d.close()
    try:
        ocr.isle("metinli.pdf", "tr", lambda *a: None, lambda: False)
        raise AssertionError("metni olan PDF'e OCR yapıldı")
    except ortak.Hata as e:
        assert "zaten" in str(e)

    # 1.5.0'dan kalan kopyalar: biri asıl dosyanın yerine geçer, fazlası listeden çıkar, diskte kalır
    dis = ortak.KOK / "dis"
    dis.mkdir()
    for a in ("k.pdf", "k (OCR).pdf", "k (OCR 2).pdf"):
        (dis / a).write_bytes(asil)
    belgeler.yerinden_ekle([str(p) for p in dis.iterdir()])
    kayit, belgeler._ocr = belgeler._ocr, None
    (ortak.VERI / "ocr.json").unlink()
    g = gorunen()
    assert str(dis / "k (OCR).pdf") in g and str(dis / "k.pdf") not in g and str(dis / "k (OCR 2).pdf") not in g, g
    assert len(list(dis.iterdir())) == 3
    belgeler.sil(ayar, [str(dis / "k (OCR).pdf")])
    assert not [a for a in belgeler.ekliler() if a.startswith(str(dis))] and len(list(dis.iterdir())) == 3
    belgeler.yerinden_ekle([str(dis / "k.pdf")])
    assert str(dis / "k (OCR).pdf") in gorunen() and str(dis / "k.pdf") not in gorunen()


def test_tasima():
    import json
    b = Path(tempfile.mkdtemp(prefix="pdfindir-tasima-"))
    exe, ocr_, yeni = b / "exe", b / "Belgeler" / "OCR PDF'ler", b / "Belgeler" / ortak.UYGULAMA_KLASORU
    for k in (exe / "veri" / "parca", exe / "indirilenler" / "alt", ocr_, yeni):
        k.mkdir(parents=True)
    # Uygulamaya ait olmayan "indirilenler" klasörüne dokunulmaz
    (exe / "indirilenler" / "a.pdf").write_bytes(b"a")
    ortak.eskiden_tasi(exe, ocr_, yeni)
    ortak.bekleyeni_tasi(yeni)
    assert (exe / "indirilenler" / "a.pdf").exists() and not (yeni / "veri").exists()

    (exe / "PDFindir.exe").write_bytes(b"exe")
    (exe / "baska.txt").write_bytes(b"x")
    (exe / "indirilenler" / "alt" / "c.pdf").write_bytes(b"c")
    (exe / "veri" / "parca" / "p.part").write_bytes(b"p")
    (ocr_ / "k.pdf").write_bytes(b"k")
    dis, o = str(b / "dis" / "k.pdf"), str(ocr_ / "k.pdf")
    (exe / "veri" / "ayarlar.json").write_text(json.dumps({"favoriler": [o]}), encoding="utf-8")
    (exe / "veri" / "ekli.json").write_text(json.dumps({dis: 1, o: 2}), encoding="utf-8")
    (exe / "veri" / "ocr.json").write_text(json.dumps({"yerine": {dis: {"kopya": o, "boyut": 1}}, "olmadi": []}), encoding="utf-8")
    (yeni / "veri.tasiniyor").mkdir()  # yarım kalmış önceki deneme
    ortak.eskiden_tasi(exe, ocr_, yeni)
    assert (exe / "veri" / "ekli.json").exists()  # dosyalar taşınana dek eski kayıt durur
    with open(exe / "indirilenler" / "a.pdf", "rb"):  # açık dosya taşınamaz, sonraki açılışa kalır
        ortak.bekleyeni_tasi(yeni)
    assert (exe / "indirilenler" / "a.pdf").exists() and (yeni / "veri" / "tasima.json").exists()
    (yeni / "indirilenler" / "a.pdf").write_bytes(b"baska")  # aynı adda farklı dosya ezilmez
    ortak.eskiden_tasi(exe, ocr_, yeni)
    ortak.bekleyeni_tasi(yeni)
    assert sorted(p.name for p in exe.iterdir()) == ["PDFindir.exe", "baska.txt"] and not ocr_.exists()
    assert (yeni / "indirilenler" / "a (2).pdf").read_bytes() == b"a" and (yeni / "indirilenler" / "a.pdf").read_bytes() == b"baska"
    assert (yeni / "indirilenler" / "alt" / "c.pdf").exists() and (yeni / "veri" / "parca" / "p.part").exists()
    n = str(yeni / "OCR PDF'ler" / "k.pdf")
    oku = lambda a: json.loads((yeni / "veri" / a).read_text(encoding="utf-8"))
    assert oku("ekli.json") == {dis: 1, n: 2} and oku("ocr.json")["yerine"][dis]["kopya"] == n and oku("ayarlar.json")["favoriler"] == [n]
    assert not (yeni / "veri" / "tasima.json").exists() and os.path.exists(n)


def test_ad_degisimi():
    """1.6.0'ın PDF Uygulaması klasörü Sahaf Uygulaması olur."""
    import json
    b = Path(tempfile.mkdtemp(prefix="pdfindir-ad-"))
    eski, yeni = b / ortak.ESKI_KLASOR, b / ortak.UYGULAMA_KLASORU
    for a in ("indirilenler", "veri", "OCR PDF'ler"):
        (eski / a).mkdir(parents=True)
    yeni.mkdir()
    (eski / "indirilenler" / "a.pdf").write_bytes(b"a")
    o = eski / "OCR PDF'ler" / "k.pdf"
    o.write_bytes(b"k")
    (eski / "veri" / "ekli.json").write_text(json.dumps({str(o): 1}), encoding="utf-8")
    kalan = b / "kalan"
    kalan.mkdir()
    (kalan / "z.pdf").write_bytes(b"z")  # önceki taşımadan kalmış dosya
    (eski / "veri" / "tasima.json").write_text(json.dumps({"tasi": [[str(kalan), "indirilenler"]], "sil": ""}), encoding="utf-8")
    ortak.eskiden_tasi(eski, eski / "OCR PDF'ler", yeni)
    ortak.bekleyeni_tasi(yeni)
    assert not eski.exists() and sorted(p.name for p in yeni.iterdir()) == ["OCR PDF'ler", "indirilenler", "veri"]
    assert (yeni / "indirilenler" / "a.pdf").exists() and (yeni / "indirilenler" / "z.pdf").exists()
    assert json.loads((yeni / "veri" / "ekli.json").read_text(encoding="utf-8")) == {str(yeni / "OCR PDF'ler" / "k.pdf"): 1}


def test_kunye():
    import kunye
    kapak = "T.C.\nOTUZ MAYIS ÜNİVERSİTESİ\nSOSYAL BİLİMLER ENSTİTÜSÜ\nTARİH ANABİLİM DALI\nII. ABDÜLHAMİD DÖNEMİNDE\nRİZE VE “ÇAY” (1876-1909)\nDOKTORA TEZİ\nAyşe YILMAZ\nDanışman\nProf. Dr. Ali KAYA\nSAMSUN-2015"
    k = kunye.bul([kapak], 300, "", "pc", "dosya")
    assert k == {"tur": "tez", "yazar": "Ayşe Yılmaz", "baslik": "II. Abdülhamid Döneminde Rize ve “Çay” (1876-1909)", "eser": "Doktora tezi",
                 "yayinevi": "Otuz Mayıs Üniversitesi", "yil": "2015"}, k
    y = arastirma.yaz({**k, "sayfa": "12"})
    assert y["dipnot"] == "Ayşe Yılmaz, “II. Abdülhamid Döneminde Rize ve ‘Çay’ (1876-1909)” (Doktora tezi, Otuz Mayıs Üniversitesi, 2015), 12.", y
    assert y["kaynakca"] == "Yılmaz, Ayşe. “II. Abdülhamid Döneminde Rize ve ‘Çay’ (1876-1909).” Doktora tezi, Otuz Mayıs Üniversitesi, 2015.", y
    m = kunye.bul(["2021 7 / 13 (215-247)\nKaya, Ali, “Rize Kalesi Üzerine”, Deneme Araştırmaları Dergisi, 7/13, ss.215-247.\nDOI: 10.1234/abc.5"], 33)
    assert (m["tur"], m["yazar"], m["baslik"], m["eser"], m["cilt"], m["sayi"], m["aralik"], m["yil"]) == \
        ("makale", "Ali Kaya", "Rize Kalesi Üzerine", "Deneme Araştırmaları Dergisi", "7", "13", "215-247", "2021"), m
    b = kunye.bul(["Rize Tarihi\nAli Kaya", "Deneme Yayınları, İstanbul 1998\nISBN 975"], 200)
    assert (b["tur"], b["yazar"], b["baslik"], b["yayinevi"], b["yer"], b["yil"]) == ("kitap", "Ali Kaya", "Rize Tarihi", "Deneme Yayınları", "İstanbul", "1998"), b
    assert kunye.ad_buyut("19. YÜZYILIN OF KAZASI") == "19. Yüzyılın Of Kazası" and kunye.ad_buyut("RİZE'NİN OF İLÇESİ") == "Rize'nin Of İlçesi"
    assert kunye.ad_buyut("RIZE DÖNEMI RESIMLERI") == "Rıze Dönemi Resimleri" and kunye.ad_buyut("JOURNAL OF BLACK SEA STUDIES") == "Journal of Black Sea Studies"
    # Kapakta olmayan ad yazar sayılmaz
    c = kunye.bul(["Bu eserin;\nhazırlanması\nDeneme Kurumu\nProje Sahibi\nBüyük Şehir\nVeli Demir\nAli Kaya"], 90, "", "", "dosya adı")
    assert (c["tur"], c["baslik"], c["yazar"]) == ("kitap", "dosya adı", ""), c
    assert kunye.bul([""], 5, "", "YOK", "Bilinmeyen")["baslik"] == "Bilinmeyen"
    assert kunye.sayfa_farki(kunye.sayfa_numaralari(["kapak", "iii"] + [f"metin {i}\nson\n{i}" for i in range(1, 9)])) == -2
    n = kunye.sayfa_numaralari([str(i) for i in range(1, 21)] + ["levha", "levha"] + [str(i) for i in range(21, 31)])
    assert kunye.sayfa_farki(n, 5) == 0 and kunye.sayfa_farki(n, 28) == -2  # araya numarasız levha girmiş
    assert kunye.sayfa_farki(kunye.sayfa_numaralari([f"Ad {1950 + i}" for i in range(9)] + ["x"] * 30), 5) is None  # doğum yılları
    assert kunye.sayfa_farki(kunye.sayfa_numaralari(["a", "b 7", "c"]), 2) is None
    assert belgeler._satir_birlestir("ÇEġMELER ĠLE DanıĢman") == "ÇEŞMELER İLE Danışman"


def test_guncelleme():
    s = guncelleme.surum_sayisi
    assert s("v1.10.0") > s("1.9.9")
    import hashlib
    g = guncelleme.Guncelleyici(ortak.Ayarlar())
    hedef = Path(KOK) / "x.yeni"
    v = {"browser_download_url": U + "/ic.pdf", "size": len(KUCUK), "digest": "sha256:" + hashlib.sha256(KUCUK).hexdigest()}
    g.dosyayi_al(v, hedef)
    exe = Path(KOK) / "x.exe"
    exe.write_bytes(b"eski")
    guncelleme.degistir(exe, hedef)
    assert exe.read_bytes() == KUCUK and Path(str(exe) + ".eski").read_bytes() == b"eski"
    for d in ("sha256:" + "0" * 64, None):
        try:
            g.dosyayi_al({**v, "digest": d}, hedef)
            raise AssertionError
        except ortak.Hata:
            pass


def test_ceviri():
    kok = Path(__file__).resolve().parent.parent
    js = (kok / "arayuz" / "app.js").read_text(encoding="utf-8")
    dil = (kok / "arayuz" / "dil.js").read_text(encoding="utf-8")
    coz = lambda x: x.replace("\\'", "'")
    var = {coz(a or b) for a, b in re.findall(r"""(?:'((?:[^'\\]|\\.)*)'|"([^"]*)")\s*:""", dil)}
    ister = {coz(x) for x in re.findall(r"\bT\('((?:[^'\\]|\\.)*)'", js)}
    for f in kok.glob("*.py"):
        ister |= set(re.findall(r'raise (?:Hata|Kalici|Gecici)\("([^"]+)"', f.read_text(encoding="utf-8")))
    assert not ister - var, ister - var


kaldi = 0
for ad, f in list(globals().items()):
    if ad.startswith("test_"):
        try:
            f()
            print("GEÇTİ ", ad)
        except Exception:
            import traceback
            kaldi += 1
            print("KALDI ", ad)
            traceback.print_exc()
sys.stdout.flush()
sys.stderr.flush()
os._exit(1 if kaldi else 0)
