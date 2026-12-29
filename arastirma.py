"""Konu araştırma ve Chicago (dipnot-kaynakça) atıf.

TDV İslâm Ansiklopedisi otomatik araçla çekmeyi yasakladığı için maddeyi kullanıcı kendi
tarayıcısında açar; burada yalnızca kullanıcının kopyalayıp yapıştırdığı metin işlenir.
Makale araması Crossref'in herkese açık API'sini kullanır.
"""
import html
import re
import time
import uuid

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


def makale_ara(konu):
    if not konu.strip():
        raise Hata("Bir konu yazın.")
    try:
        r = requests.get("https://api.crossref.org/works", timeout=25, headers={"User-Agent": "PDFindir"},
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


def dipnot(k):
    y = _yazarlar(k["yazar"])
    y = (y[0] + " vd." if len(y) > 3 else _baglan(y)) if y else ""
    bas = y + ", " if y else ""
    b = k["baslik"].strip()
    if k["tur"] == "kitap":
        kunye = _kunye(k)
        return bas + b + (f" ({kunye})" if kunye else "") + (f", {k['sayfa']}" if k["sayfa"] else "") + "."
    if k["tur"] == "makale":
        s = f"{bas}“{b},” {k['eser']}" + (f" {k['cilt']}" if k["cilt"] else "") + (f", sy. {k['sayi']}" if k["sayi"] else "")
        s += (f" ({k['yil']})" if k["yil"] else "") + (f": {k['sayfa']}" if k["sayfa"] else "")
        return s + (f", {k['url']}" if k["url"] else "") + "."
    s = f"{bas}“{b},” {k['eser']}"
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


def kaynakca(k):
    y = _yazarlar(k["yazar"])
    bas = _baglan([_ters(y[0])] + y[1:]) if y else ""
    bas = bas + (" " if bas.endswith(".") else ". ") if bas else ""
    b = k["baslik"].strip()
    if k["tur"] == "kitap":
        return f"{bas}{b}. {_kunye(k)}".rstrip(". ") + "."
    if k["tur"] == "makale":
        s = f"{bas}“{b}.” {k['eser']}" + (f" {k['cilt']}" if k["cilt"] else "") + (f", sy. {k['sayi']}" if k["sayi"] else "")
        s += (f" ({k['yil']})" if k["yil"] else "") + (f": {k['sayfa']}" if k["sayfa"] else "") + "."
        return s + (f" {k['url']}." if k["url"] else "")
    s = f"{bas}“{b}.” {k['eser']}"
    if k["cilt"]:
        s += f", {k['cilt']}" + (f":{k['sayfa']}" if k["sayfa"] else "")
    s += "."
    if k["yil"]:
        s += f" {_kunye(k)}."
    if k["url"] and not k["cilt"]:
        s += (f" Erişim {k['erisim']}." if k["erisim"] else "") + f" {k['url']}."
    return s


ALANLAR = ("tur", "yazar", "baslik", "eser", "yer", "yayinevi", "yil", "cilt", "sayi", "sayfa", "url", "erisim")


class Atiflar:
    def __init__(self):
        self.l = json_oku("atiflar.json", [])

    def hepsi(self):
        def sira(k):  # Türk alfabesine göre
            alfabe = " abcçdefgğhıijklmnoöpqrsştuüvwxyz"
            s = kaynakca(k).replace("I", "ı").replace("İ", "i").lower().translate(str.maketrans("âîû", "aiu"))
            return [alfabe.find(c) for c in s if c in alfabe]
        return [{**k, "dipnot": dipnot(k), "kaynakca": kaynakca(k)} for k in sorted(self.l, key=sira)]

    def kaydet(self, k):
        t = {a: str(k.get(a) or "").strip()[:600] for a in ALANLAR}
        if not t["baslik"]:
            raise Hata("Başlık boş olamaz.")
        if t["tur"] not in ("ansiklopedi", "kitap", "makale"):
            t["tur"] = "kitap"
        t["id"] = k.get("id") or uuid.uuid4().hex
        self.l = [x for x in self.l if x["id"] != t["id"]] + [t]
        json_yaz("atiflar.json", self.l)

    def sil(self, kimlik):
        self.l = [x for x in self.l if x["id"] != kimlik]
        json_yaz("atiflar.json", self.l)
