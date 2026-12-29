"""Konu araştırma ve Chicago (dipnot-kaynakça) atıf.

TDV İslâm Ansiklopedisi otomatik araçla çekmeyi yasakladığı için maddeyi kullanıcı kendi
tarayıcısında açar; burada yalnızca kullanıcının kopyalayıp yapıştırdığı metin işlenir.
Makale araması Crossref'in herkese açık API'sini kullanır.
"""
import html
import re
import time
import uuid
from urllib.parse import quote

import requests

from belgeler import katla
from ortak import Hata, json_oku, json_yaz

TDV = "https://islamansiklopedisi.org.tr/"
TDV_AD = "Türkiye Diyanet Vakfı İslâm Ansiklopedisi"


def tdv_adresi(konu):
    s = re.sub(r"[^a-z0-9]+", "-", katla(konu).replace("'", "")).strip("-")
    if not s:
        raise Hata("Bir konu yazın.")
    return TDV + s


def _buyuk_baslik(s):
    if not s.isupper():
        return s
    kucuk = s.replace("I", "ı").replace("İ", "i").lower()
    return re.sub(r"(^|[\s\-(])(\w)", lambda m: m[1] + {"i": "İ", "ı": "I"}.get(m[2], m[2].upper()), kucuk)


def metni_isle(metin, konu=""):
    """Yapıştırılan madde metninden yazar, ilgili bölümler, kaynakça ve künye çıkarır."""
    metin = metin.replace("\r\n", "\n").strip()
    if len(metin) < 20:
        raise Hata("Önce maddenin metnini yapıştırın.")
    k = {"tur": "ansiklopedi", "yazar": "", "baslik": "", "eser": TDV_AD, "yer": "İstanbul", "yayinevi": "TDV Yayınları",
         "yil": "", "cilt": "", "sayfa": "", "url": "", "erisim": time.strftime("%d.%m.%Y"), "sayi": ""}
    m = re.search(r"https?://(?:www\.)?islamansiklopedisi\.org\.tr/[\w\-#]+", metin)
    if m:
        k["url"] = m[0]
    m = re.search(r"([^\n\"“”:;]{4,80}?),\s*[\"“”]([^\"“”\n]{2,120}?),?[\"“”],?\s*(?:TDV|Türkiye Diyanet)", metin)
    if m:
        k["yazar"], k["baslik"] = m[1].strip(), _buyuk_baslik(m[2].strip())
    m = re.search(r"(?:Müellif|Yazar|Author)\s*:?\s*\n?\s*([^\n]{4,80})", metin)
    if m and not k["yazar"]:
        k["yazar"] = _buyuk_baslik(m[1].strip())
    # "... 2011 yılında İstanbul'da basılan 40. cildinde, 119-126 numaralı sayfalarda ..."
    m = re.search(r"(\d{4})\s+yılında\s+([^\W\d_]+)['’]\w+\s+basılan\s+(\d+)\.\s*cildinde", metin)
    if m:
        k["yil"], k["yer"], k["cilt"] = m[1], m[2], m[3]
        s = re.search(r"cildinde,?\s*(\d+(?:\s*[-–]\s*\d+)?)\s*(?:numaralı|\.)", metin)
        if s:
            k["sayfa"] = re.sub(r"\s", "", s[1])
    if not k["baslik"]:
        ilk = metin.split("\n", 1)[0].strip()
        k["baslik"] = _buyuk_baslik(ilk) if len(ilk) < 70 else konu.strip()
    govde, _, kaynak = re.sub(r"\n\s*(BİBLİYOGRAFYA|Bibliyografya|KAYNAKÇA|Kaynakça)\s*:?\s*\n", "\n\0", metin, count=1).partition("\0")
    kaynaklar = []
    for s in kaynak.split("\n"):
        s = s.strip()
        if re.match(r"(Bu bölüm|Bu madde|Maddenin|Müellif|https?://)", s):
            break
        if len(s) > 6:
            kaynaklar.append(s)
    kelimeler = [x for x in katla(konu).split() if len(x) > 2]
    bolum = []
    for s in re.split(r"\n+", govde):
        s = s.strip()
        if len(s) < 60:
            continue
        f = katla(s)
        puan = sum(f.count(x) for x in kelimeler)
        if puan or not kelimeler:
            bolum.append({"metin": s, "puan": puan})
    if kelimeler:
        bolum.sort(key=lambda x: -x["puan"])
    return {"kunye": k, "bolumler": bolum[:12], "kaynakca": kaynaklar[:300]}


def doi_kunyesi(doi):
    """Makalenin DOI numarasıyla Crossref kaydı; ulaşılamazsa boş. Belgeden yalnızca DOI gönderilir."""
    try:
        r = requests.get("https://api.crossref.org/works/" + quote(doi), timeout=6, headers={"User-Agent": "Sahaf"})
        x = r.json()["message"] if r.status_code == 200 else {}
    except (requests.RequestException, ValueError, KeyError):
        return {}
    temiz = lambda s: " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())
    tarih = ((x.get("published-print") or x.get("issued") or {}).get("date-parts") or [[None]])[0][0]
    return {"baslik": temiz((x.get("title") or [""])[0]), "eser": temiz((x.get("container-title") or [""])[0]),
            "yazar": "; ".join(" ".join(filter(None, (y.get("given"), y.get("family")))) for y in x.get("author", [])),
            "cilt": x.get("volume", ""), "sayi": x.get("issue", ""), "aralik": x.get("page", "") if "-" in x.get("page", "") else "", "yil": str(tarih or "")}


def makale_ara(konu):
    if not konu.strip():
        raise Hata("Bir konu yazın.")
    try:
        r = requests.get("https://api.crossref.org/works", timeout=25, headers={"User-Agent": "Sahaf"},
                         params={"query.bibliographic": konu, "rows": 15, "filter": "type:journal-article",
                                 "select": "title,author,container-title,volume,issue,page,issued,DOI,abstract"})
        r.raise_for_status()
        ogeler = r.json()["message"]["items"]
    except (requests.RequestException, ValueError, KeyError) as e:
        raise Hata("Makale araması şu an yanıt vermiyor.") from e
    cikti = []
    for x in ogeler:
        if not x.get("title"):
            continue
        tarih = (x.get("issued", {}).get("date-parts") or [[None]])[0][0]
        temiz = lambda s: " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())
        cikti.append({"tur": "makale", "baslik": temiz(x["title"][0]),
                      "yazar": "; ".join(" ".join(filter(None, (y.get("given"), y.get("family")))) for y in x.get("author", [])),
                      "eser": temiz((x.get("container-title") or [""])[0]), "cilt": x.get("volume", ""), "sayi": x.get("issue", ""),
                      "sayfa": x.get("page", ""), "yil": str(tarih or ""), "url": "https://doi.org/" + x["DOI"],
                      "yer": "", "yayinevi": "", "erisim": "", "ozet": temiz(x.get("abstract"))[:900]})
    return cikti


# --- Chicago ---------------------------------------------------------------
def _yazarlar(s):
    return [y.strip() for y in re.split(r"\s*;\s*", s or "") if y.strip()]


def _ters(ad):
    if "," in ad or " " not in ad:
        return ad
    on, soy = ad.rsplit(" ", 1)
    return f"{soy}, {on}"


def _baglan(l):
    return l[0] if len(l) < 2 else (" ve ".join(l) if len(l) == 2 else ", ".join(l[:-1]) + " ve " + l[-1])


def _egik(s):
    return f"\x02{s}\x03" if s else ""


def duz(s):
    return s.replace("\x02", "").replace("\x03", "")


def bicimli(s):
    """Eser adı italik HTML."""
    return html.escape(s, quote=False).replace("\x02", "<i>").replace("\x03", "</i>")


def _alanlar(k):
    return {a: str(k.get(a) or "").strip() for a in ALANLAR}


def _dipnot(k):
    k = _alanlar(k)
    y = _yazarlar(k["yazar"])
    y = (y[0] + " vd." if len(y) > 3 else _baglan(y)) if y else ""
    bas = y + ", " if y else ""
    b = k["baslik"]
    if k["tur"] == "kitap":
        kunye = _kunye(k)
        return bas + _egik(b) + (f" ({kunye})" if kunye else "") + (f", {k['sayfa']}" if k["sayfa"] else "") + "."
    b = _ic_tirnak(b)
    if k["tur"] == "tez":
        ic = ", ".join(filter(None, (k["eser"], k["yayinevi"], k["yil"])))
        return f"{bas}“{b}”" + (f" ({ic})" if ic else "") + (f", {k['sayfa']}" if k["sayfa"] else "") + "."
    if k["tur"] == "makale":
        s = f"{bas}“{b},” {_egik(k['eser'])}" + (f" {k['cilt']}" if k["cilt"] else "") + (f", sy. {k['sayi']}" if k["sayi"] else "")
        s += (f" ({k['yil']})" if k["yil"] else "") + (f": {k['sayfa']}" if k["sayfa"] else "")
        return s + (f", {k['url']}" if k["url"] else "") + "."
    s = f"{bas}“{b},” {_egik(k['eser'])}"
    kunye = _kunye(k) if k["yil"] else ""
    s += f" ({kunye})" if kunye else ""
    if k["cilt"]:
        s += f", {k['cilt']}" + (f":{k['sayfa']}" if k["sayfa"] else "")
    elif k["sayfa"]:
        s += f", {k['sayfa']}"
    if k["url"] and not k["cilt"]:
        s += (f", erişim {k['erisim']}" if k["erisim"] else "") + f", {k['url']}"
    return s + "."


def _kunye(k):
    yer = ": ".join(filter(None, (k["yer"], k["yayinevi"])))
    return ", ".join(filter(None, (yer, k["yil"])))


def _kaynakca(k):
    k = _alanlar(k)
    # Kaynakçada tek sayfa değil, makalenin ya da maddenin sayfa aralığı yazılır
    aralik = k["aralik"] or ("" if k["pdf"] else k["sayfa"])
    y = _yazarlar(k["yazar"])
    bas = _baglan([_ters(y[0])] + y[1:]) if y else ""
    bas = bas + (" " if bas.endswith(".") else ". ") if bas else ""
    b = k["baslik"]
    if k["tur"] == "kitap":
        return f"{bas}{_egik(b)}. {_kunye(k)}".rstrip(". ") + "."
    b = _ic_tirnak(b)
    if k["tur"] == "tez":
        return f"{bas}“{b}.” " + ", ".join(filter(None, (k["eser"], k["yayinevi"], k["yil"]))) + "."
    if k["tur"] == "makale":
        s = f"{bas}“{b}.” {_egik(k['eser'])}" + (f" {k['cilt']}" if k["cilt"] else "") + (f", sy. {k['sayi']}" if k["sayi"] else "")
        s += (f" ({k['yil']})" if k["yil"] else "") + (f": {aralik}" if aralik else "") + "."
        return s + (f" {k['url']}." if k["url"] else "")
    s = f"{bas}“{b}.” {_egik(k['eser'])}"
    if k["cilt"]:
        s += f", {k['cilt']}" + (f":{aralik}" if aralik else "")
    s += "."
    if k["yil"]:
        s += f" {_kunye(k)}."
    if k["url"] and not k["cilt"]:
        s += (f" Erişim {k['erisim']}." if k["erisim"] else "") + f" {k['url']}."
    return s


def _ic_tirnak(b):
    """Tırnak içindeki başlığın kendi tırnakları tek olur."""
    return b.replace("“", "‘").replace("”", "’")


def dipnot(k):
    return duz(_dipnot(k))


def kaynakca(k):
    return duz(_kaynakca(k))


def yaz(k):
    """Atfın düz ve italikli hâlleri."""
    d, b = _dipnot(k), _kaynakca(k)
    return {"dipnot": duz(d), "dipnot_html": bicimli(d), "kaynakca": duz(b), "kaynakca_html": bicimli(b)}


ALANLAR = ("tur", "yazar", "baslik", "eser", "yer", "yayinevi", "yil", "cilt", "sayi", "sayfa", "aralik", "url", "erisim", "pdf")


class Atiflar:
    def __init__(self):
        self.l = json_oku("atiflar.json", [])
        self._okunan, self._numaralar = {}, {}  # PDF'lerden okunanlar (bu oturumda)
        self.pdfler = json_oku("kunyeler.json", {})  # PDF başına künye: bir kez yazılır, hatırlanır

    def hepsi(self):
        def sira(k):  # Türk alfabesine göre
            alfabe = " abcçdefgğhıijklmnoöpqrsştuüvwxyz"
            s = kaynakca(k).replace("I", "ı").replace("İ", "i").lower().translate(str.maketrans("âîû", "aiu"))
            return [alfabe.find(c) for c in s if c in alfabe]
        return sorted(({**k, **yaz(k), "no": i} for i, k in enumerate(self.l)), key=sira)

    def kaydet(self, k):
        t = {a: x[:600] for a, x in _alanlar(k).items()}
        if not t["baslik"]:
            raise Hata("Başlık boş olamaz.")
        if t["tur"] not in ("ansiklopedi", "kitap", "makale", "tez"):
            t["tur"] = "kitap"
        t["id"] = k.get("id") or uuid.uuid4().hex
        for i, x in enumerate(self.l):
            if x["id"] == t["id"]:
                self.l[i] = t
                break
        else:
            self.l.append(t)
        json_yaz("atiflar.json", self.l)

    def sil(self, kimlik):
        self.l = [x for x in self.l if x["id"] != kimlik]
        json_yaz("atiflar.json", self.l)

    def _metin(self, ad):
        import belgeler
        try:
            return belgeler.metinler(ad)
        except Hata:  # metni okunamayan PDF'e de elle atıf yazılabilsin
            return []

    def _pdften(self, ad, bilgi):
        """PDF'in kendi metninden künye."""
        import kunye
        if ad not in self._okunan:
            m = self._metin(ad)
            k = kunye.bul(m[:8] + m[-1:], len(m), bilgi["ic_baslik"], bilgi["yazar"], bilgi["baslik"])
            if k["tur"] == "makale" and k.get("url") and not (k.get("eser") and k.get("aralik") and k["yazar"]):
                for a, b in doi_kunyesi(k["url"].split("doi.org/")[1]).items():
                    if b and not (a in ("baslik", "yazar") and k.get(a)):  # başlık ve yazar PDF'te yazıldığı gibi kalsın
                        k[a] = b
            self._okunan[ad] = k
        return self._okunan[ad]

    def _sayfa(self, ad, no, bilgi):
        """no. sayfanın (1'den başlar) üzerinde basılı numara; bulunamazsa PDF'teki sırası."""
        import kunye
        if ad not in self._numaralar:
            self._numaralar[ad] = kunye.sayfa_numaralari(self._metin(ad))
        fark = kunye.sayfa_farki(self._numaralar[ad], no)
        return str(no + fark) if fark is not None and no + fark > 0 else bilgi["etiket"] or str(no)

    def pdf_kunye(self, ad, no, yeniden=False):
        """PDF'in künyesi ve no. sayfanın (1'den başlar) atıfta yazılacak numarası."""
        import belgeler
        k = None if yeniden else self.pdfler.get(ad)
        bilgi = belgeler.kunye_bilgisi(ad, no - 1)
        if k:
            fark = k.get("fark")
            sayfa = str(no + fark) if fark is not None and no + fark > 0 else self._sayfa(ad, no, bilgi)
            return {**_alanlar(k), "sayfa": sayfa, "kayitli": True}
        return {**_alanlar({}), **self._pdften(ad, bilgi), "sayfa": self._sayfa(ad, no, bilgi), "kayitli": False}

    def pdf_kaydet(self, ad, k, no):
        import belgeler
        t = _alanlar(k)
        m = re.match(r"\d+", t["sayfa"])
        t["fark"] = int(m[0]) - no if m else self.pdfler.get(ad, {}).get("fark")
        if m and m[0] == self._sayfa(ad, no, belgeler.kunye_bilgisi(ad, no - 1)):
            t["fark"] = None  # kullanıcı değiştirmedi: her sayfada yeniden bakılsın
        t["sayfa"] = ""
        self.pdfler[ad] = t
        json_yaz("kunyeler.json", self.pdfler)

    def pdf_kopyala(self, eski, yeni):
        if eski in self.pdfler and yeni not in self.pdfler:
            self.pdfler[yeni] = dict(self.pdfler[eski])
            json_yaz("kunyeler.json", self.pdfler)

    def pdf_tasi(self, eski, yeni):
        if eski != yeni and eski in self.pdfler:
            self.pdfler[yeni] = self.pdfler.pop(eski)
            json_yaz("kunyeler.json", self.pdfler)
