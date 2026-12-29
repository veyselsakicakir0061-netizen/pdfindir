"""PDF'in kendi metninden künye çıkarır: tür (tez, makale, ansiklopedi maddesi, kitap), yazar, başlık, yayın bilgileri.

Yalnızca ilk sayfalardaki yazıya bakar. Emin olunamayan alan boş bırakılır; yanlış bilgi yazmaktansa kullanıcıya bırakılır.
"""
import re
from collections import Counter

from belgeler import katla

B, K = "A-ZÇĞİÖŞÜÂÎÛ", "a-zçğıöşüâîû"
_ROMA = re.compile(r"(?:X{1,3}(?:IX|IV|V?I{0,3})|IX|IV|V?I{1,3}|V)")
_UNVAN = re.compile(r"^(?:prof|do[cç]|dr|yrd|yard|[oö][gğ]r|ar[sş]|okt)\b", re.I)
_KURUM = re.compile(r"universite|enstitu|\ben\w{4,}su\b|ana ?bilim|bilim dal|programi|bolumu\b|fakulte|^t\. ?c\.?$|^tc$|yuksekogretim kurulu|dokumantasyon"
                    r"|referans no|egitim dali|^\W*(?:ocak|subat|mart|nisan|mayis|haziran|temmuz|agustos|eylul|ekim|kasim|aralik)\b")
_TEZ = re.compile(r"(yuksek\s*lisans|doktora|sanatta\s*yeterlik|bilim\s*uzmanligi)\s*tezi")
_ILLER = ("Adana Adıyaman Afyonkarahisar Ağrı Aksaray Amasya Ankara Antalya Ardahan Artvin Aydın Balıkesir Bartın Batman Bayburt Bilecik Bingöl "
          "Bitlis Bolu Burdur Bursa Çanakkale Çankırı Çorum Denizli Diyarbakır Düzce Edirne Elazığ Erzincan Erzurum Eskişehir Gaziantep Giresun "
          "Gümüşhane Hakkari Hatay Iğdır Isparta İstanbul İzmir Kahramanmaraş Karabük Karaman Kars Kastamonu Kayseri Kırıkkale Kırklareli Kırşehir "
          "Kilis Kocaeli Konya Kütahya Malatya Manisa Mardin Mersin Muğla Muş Nevşehir Niğde Ordu Osmaniye Rize Sakarya Samsun Siirt Sinop Sivas "
          "Şanlıurfa Şırnak Tekirdağ Tokat Trabzon Tunceli Uşak Van Yalova Yozgat Zonguldak Lefkoşa Bakü Leipzig Berlin Wien Paris London Londra "
          "Oxford Cambridge Leiden Boston Chicago Warsaw Tiflis Tbilisi Moskova").split()
_IL = {katla(x): x for x in _ILLER}
_YAYIN = re.compile(r"yayinlari|yayinevi|yayincilik|yayinlar\b|kitabevi|basimevi|matbaasi|\bpress\b|publish|\bverlag\b|nesriyat")
_DERGI = re.compile(r"dergisi|mecmuasi|\bjournal\b|bulteni|belleten|studies\b")
_YIL = re.compile(r"(?<!\d)(1[89]\d\d|20[0-4]\d)(?!\d)")
_KUCUK = {"ve", "ile", "veya", "ya", "da", "de", "ki", "ila"}
_AD_DEGIL = re.compile(r"\b(?:tez|danis|damsman|enstitu|juri|proje|anabilim|bilim|universite|onsoz|icindekiler|ozet|abstract|giris|insaat|sirket|limited|ltd"
                       r"|beton|kurumu|ajansi|mudurlug|baskanlig|belediye|vakfi|dernegi|yayin|basim|destek|bolum|kaynak|sayfa|dergi|kitap|degerlendirme|review|gesellschaft|aktien|book|library|introduction)")


def ad_buyut(s):
    """TÜMÜ BÜYÜK yazılmış başlığı ya da adı düzgün yazar; Roma rakamı ve kısaltma (TBMM) korunur."""
    # Türkçe değilse I -> i. "Of" ilçe adı da olduğundan tek başına yetmez.
    if not re.search("[ÇĞİÖŞçğış]", s) and re.search(r"\b(?:the|and|for|und|journal|studies|review|history)\b", s, re.I):
        return re.sub(r"[^\W\d_]+", lambda m: m[0].lower() if m.start() and m[0].lower() in ("of", "the", "and", "for", "in", "on", "to")
                      else (m[0] if _ROMA.fullmatch(m[0]) else m[0].capitalize()), s) if s.isupper() else s
    harf = [c for c in s if c.isalpha()]
    if not harf or sum(c.isupper() for c in harf) < 0.6 * len(harf):
        return s

    def kelime(m):
        w, ek = m[1], m[2] or ""
        ek = ek.replace("I", "ı").replace("İ", "i").lower()
        if _ROMA.fullmatch(w) or (len(w) > 1 and w.isupper() and not re.search("[AEIİOÖUÜÂÎÛ]", w)):
            return w + ek
        k = w.replace("I", "ı").replace("İ", "i").lower()
        if "İ" not in s and "yüzyıl" not in k:  # DÖNEMI yazımı: ince ünlüden sonra ı gelmez
            k = re.sub(r"(?<=[eiöü])([^aeıioöuüâîû]+)ı", r"\1i", k)
        if s[:m.start()].endswith("-") and len(w) < 3 and len(s[:m.start()]) > 2 and s[m.start() - 2].isalpha():  # Hukuk-ı
            return k + ek
        if k in _KUCUK and m.start() and s[:m.start()].rstrip()[-1:] not in (":", "–", "-"):
            return k + ek
        return {"i": "İ", "ı": "I"}.get(k[0], k[0].upper()) + k[1:] + ek
    return re.sub(r"([^\W\d_]+)(['’`][^\W\d_]+)?", kelime, s)


def _kisi_adi(s):
    """Satır bir kişi adıysa düzgün yazılmış hâli, değilse boş."""
    s = " ".join(s.strip(" *:,-—–").split())
    p = s.split()
    if not 2 <= len(p) <= 4 or len(s) > 40 or _UNVAN.match(s) or _AD_DEGIL.search(katla(s)):
        return ""
    if not all(re.fullmatch(rf"[{B}]\.|[{B}][{B}{K}'’\-]+", x) for x in p) or katla(s) in _IL:
        return ""
    if len(p[-1]) < 2 or p[-1].endswith("."):
        return ""
    return " ".join(x if x.endswith(".") else ad_buyut(x) for x in p)


def _karisik(s):  # "Turan AÇIK": soyadı büyük yazılmış, kişi adı olduğu neredeyse kesin
    p = s.split()
    return len(p) > 1 and p[-1].isupper() and len(p[-1]) > 1 and any(x[1:].islower() and len(x) > 2 for x in p[:-1])


def _satirlar(t):
    l = [" ".join(re.sub("[\ue000-\uf8ff\x00-\x08]", "", s).split()) for s in t.split("\n")]
    return [s for s in l if s and not re.fullmatch(r"\W*(?:\d{1,3}|[ivxl]{1,6})\W*", s)]


def _tarih_yer(f):
    """Yalnızca ay, yıl ve şehirden oluşan satır."""
    kalan = re.sub(r"\b(?:ocak|subat|mart|nisan|mayis|haziran|temmuz|agustos|eylul|ekim|kasim|aralik)\b|(?:19[5-9]|20[0-4])\d|[\W_]", " ", f)
    return all(k in _IL or k == "turkiye" for k in kalan.split())


def _tez(sayfalar):
    kapak = None
    for i, s in enumerate(sayfalar[:8]):
        f = katla(s)
        if len(s) < 1600 and ("universite" in f or "enstitu" in f) and (_TEZ.search(f) or re.search(r"kabul edilen tez", f)):
            kapak = i
            break
    if kapak is None:
        return None
    hepsi = katla(" ".join(sayfalar[:8]))
    m = _TEZ.search(katla(sayfalar[kapak])) or _TEZ.search(hepsi) or re.search(r"(yuksek\s*lisans|doktora)", hepsi)
    tur = {"y": "Yüksek lisans tezi", "d": "Doktora tezi", "s": "Sanatta yeterlik tezi", "b": "Yüksek lisans tezi"}[m[1][0]] if m else "Yüksek lisans tezi"

    satir, rol = _satirlar(sayfalar[kapak]), []
    danisman = hazirlayan = 0
    yazar = ""
    for s in satir:
        f = katla(s)
        d = re.sub(r"\s", "", f)
        if re.match(r"(?:tez)?dan[iı]s?m", d) or d.startswith("damsman"):
            rol.append("-")
            danisman = 0 if re.search(r":\s*\S", s) else 2
        elif re.match(r"hazirlayan|yazan|ogrencinin|yazar:?$", d):
            rol.append("-")
            ad = _kisi_adi(s.split(":", 1)[1]) if ":" in s else ""
            yazar = yazar or ad
            hazirlayan = 0 if ad else 2
        elif _TEZ.search(f) or _KURUM.search(f) or _tarih_yer(f):
            rol.append("-")
        elif _UNVAN.match(s):
            rol.append("-")
            danisman = 0
        elif hazirlayan and _kisi_adi(s):
            yazar, hazirlayan = yazar or _kisi_adi(s), 0
            rol.append("-")
        elif danisman and _kisi_adi(s) and danisman == 2:
            rol.append("-")
            danisman = 0
        elif re.search(r"kabul edilen|verilmesi icin|teslim|juri|oybirligi|hazirlanmis|savunma|numarasi|enstitusunce|sertifika|desteklen", f):
            rol.append("x")
        else:
            rol.append("?")
        hazirlayan, danisman = max(0, hazirlayan - (rol[-1] == "?")), max(0, danisman - (rol[-1] == "?"))
    if "x" in rol:  # onay yazılarından sonrası kapak değildir
        rol = rol[:rol.index("x")] + ["x"] * (len(rol) - rol.index("x"))

    def ad_bul(kosul):
        for i, r in enumerate(rol):
            if r == "?" and kosul(i):
                ad = _kisi_adi(satir[i])
                if ad:
                    rol[i] = "y"
                    return ad
        return ""
    if yazar:
        for i, r in enumerate(rol):
            if r == "?" and katla(_kisi_adi(satir[i])) == katla(yazar):
                rol[i] = "y"
    yazar = yazar or ad_bul(lambda i: _karisik(satir[i]))
    yazar = yazar or ad_bul(lambda i: not satir[i].isupper() and any(r == "?" and satir[j].isupper() for j, r in enumerate(rol) if j != i))
    # Hepsi büyük yazılmışsa: başlık bloğunun son satırı
    yazar = yazar or ad_bul(lambda i: i and rol[i - 1] == "?" and (i + 1 == len(rol) or rol[i + 1] != "?"))

    blok, en = [], []
    for s, r in zip(satir + [""], rol + ["-"]):
        if r == "?":
            blok.append(s)
        else:
            if sum(map(len, blok)) > sum(map(len, en)):
                en = blok
            blok = []
    if not (t := " ".join(en)).isupper() and sum(c.isupper() for c in t) < 0.6 * sum(c.isalpha() for c in t):
        en = [ad_buyut(x) for x in en]
    baslik = ad_buyut(re.sub(r"\s+([:;,.)])", r"\1", " ".join(en)).replace("( ", "(")).strip(" *—-")
    baslik = re.sub(r"(\d{4}) - (\d{4})", r"\1-\2", baslik)
    # Kapakta bitişik yazılmış kelimeyi ("VETÜRBESİ") iç kapaktan düzelt
    sik = lambda x: re.sub(r"\W", "", katla(x))
    for s in sayfalar[kapak + 1:kapak + 4]:
        l = _satirlar(s)
        for i in range(len(l)):
            for j in range(i + 1, min(i + 6, len(l) + 1)):
                y = " ".join(l[i:j])
                if sik(y) == sik(baslik) and len(y.split()) > len(baslik.split()) and y.isupper():
                    baslik = ad_buyut(y)

    uni = Counter()
    for s in sayfalar[:8]:
        for x in re.findall(rf"((?:[{B}][{B}{K}]+[ \t]+){{1,5}}[Üü](?:niversitesi|NİVERSİTESİ))", s):
            uni[ad_buyut(re.sub(r"^(?:TC|Bu)\s+", "", " ".join(x.split())))] += 1
    yillar = [y for s, r in zip(satir, rol) if r != "?" for y in _YIL.findall(s) if y >= "1950"]
    if not yillar:
        yillar = re.findall(r"\d{1,2}[./]\d{1,2}[./]((?:19[5-9]|20[0-4])\d)", " ".join(sayfalar[:4]))
    return {"tur": "tez", "yazar": yazar, "baslik": baslik, "eser": tur, "yayinevi": uni.most_common(1)[0][0] if uni else "",
            "yil": yillar[-1] if yillar else ""}


def _satirlari_buyut(l):  # satırların bir kısmı büyük harfliyse yalnızca onlar düzelir
    t = " ".join(l)
    return ad_buyut(t) if t.isupper() else " ".join(map(ad_buyut, l))


def _baslik_yazar(sayfalar, en_cok=3, kitap=False):
    """Kişi adı satırı ile hemen üstündeki başlık satırları. Kitapta ikisi sayfanın en başında olmalı."""
    bulunan = ("", "")
    for s in sayfalar[:en_cok]:
        l = _satirlar(s)[:25]
        for i, x in enumerate(l):
            ham = re.sub(r"[*¹²³\d]+$", "", re.split(r"\s*[|•]\s*|\s+/\s*", x)[0]).strip()
            ad = _kisi_adi(ham)
            if not ad or not i or _KURUM.search(katla(x)) or (ham.isupper() and l[i - 1].isupper()):
                continue
            ust = []
            tanitim = next((j for j, y in enumerate(l[:i]) if re.search(r"kitap (?:degerlendirme|tanitim)|book review", katla(y))), None)
            if tanitim is not None and _karisik(ham):  # başlık olarak tanıtılan kitabın yazarı ve adı
                b = re.split(r",\s*[^,]*(?:Yayın|Kurumu|Basım)", " ".join(l[tanitim + 1:i]))[0]
                return ad_buyut(b), ad
            for y in reversed(l[:i]):
                f = katla(y)
                if _DERGI.search(f) or _KURUM.search(f) or re.search(r"doi|issn|isbn|https?:|www\.|@|makale|article|permission|izin|\bcilt\b|\bvol", f) \
                        or len(ust) == 5 or (ust and y.endswith(".")):
                    break
                ust.insert(0, y)
            b = " ".join(ust).strip()
            if 8 <= len(b) <= 300 and not b[0].islower():
                if not kitap:
                    return _satirlari_buyut(ust), ad
                # Kapağın taraması bozuksa iç kapaktaki aynı ad daha düzgündür
                if len(ust) == i and not re.search(r";( |$)", b) and (not bulunan[1] or katla(bulunan[1]) == katla(ad) and len(b.split()) > len(bulunan[0].split())):
                    bulunan = _satirlari_buyut(ust), ad
                break
    return bulunan


def _duz_ad(s):  # "Babul, Esra" -> "Esra Babul"
    p = [x.strip() for x in s.split(",")]
    return ad_buyut(f"{p[1]} {p[0]}") if len(p) == 2 and all(p) else ad_buyut(s.strip())


def _dergi_bilgisi(t, k):
    """Cilt, sayı, yıl ve sayfa aralığı; t: ilk sayfaların tek satır hâli."""
    for alan, kalip in (("cilt", r"\b(?:cilt|volume|vol\.?|c\.)\s*[:.]?\s*(\d{1,3})\b"),
                        ("sayi", r"\b(?:sayi|issue|number|no\.?|sy?\.)\s*[:.]?\s*(\d{1,3})\b"),
                        ("aralik", r"\b(?:ss?|pp?|sayfa|pages?)\s*[.:]\s*(\d{1,4}\s*[-–]\s*\d{1,4})\b")):
        m = re.search(kalip, katla(t))
        if m and not k.get(alan):
            k[alan] = re.sub(r"\s", "", m[1]).replace("–", "-")


def _makale(sayfalar, toplam):
    t = " ".join(" ".join(sayfalar[:2]).split())
    f = katla(t[:6000])
    k = {"tur": "makale"}
    m = re.search(r"10\.\d{4,9}/[^\s\"<>,;)]+", t[:6000])
    if m:
        k["url"] = "https://doi.org/" + m[0].rstrip(".")
    # Derginin kendi verdiği künye: Soyad, Ad, “Başlık”, Dergi, 7/13, ss.215-247
    m = re.search(rf"([{B}][^“”\"\d/()]{{3,80}}?),\s*[“\"]([^“”\"]{{8,300}})[”\"],\s*([^,\d]{{5,120}}?),\s*(?:C\.\s*)?(\d+)\s*(?:/|,\s*S\.\s*)\s*(\d+)"
                  r"[^“”]{0,40}?ss?\.\s*(\d+)\s*[-–]\s*(\d+)", t[:4000])
    if m:
        k.update(yazar=_duz_ad(m[1]), baslik=ad_buyut(m[2].strip(" ,")), eser=m[3].strip(), cilt=m[4], sayi=m[5], aralik=f"{m[6]}-{m[7]}")
    else:
        # Sayfa başlığı: Karadeniz İncelemeleri Dergisi, Bahar 2019; (26): 623-626
        m = re.search(rf"((?:[{B}][{B}{K}âîû]+\s+){{1,6}}(?:Dergisi|DERGİSİ|Mecmuası|Bülteni))[,;:\s]*(?:[{B}][{K}]+\s*)?(\d{{4}})?[;,\s]*\(?(\d{{1,3}})?\)?\s*:\s*(\d+)\s*[-–]\s*(\d+)", t[:4000])
        if m:
            k.update(eser=ad_buyut(m[1]), yil=m[2] or "", sayi=m[3] or "", aralik=f"{m[4]}-{m[5]}")
        else:
            for s, ara in [(s, a) for a in (re.compile(r"dergisi|mecmuasi|\bjournal\b|bulteni|belleten"), _DERGI) for s in sayfalar[:2]]:
                l = _satirlar(s)[:14]
                for i, x in enumerate(l):
                    if ara.search(katla(x)) and len(x) < 90 and not _KURUM.search(katla(x)) and not re.search(r"https?:|@", x):
                        # "JOURNAL OF / KARTVELOLOGICAL / STUDIES" gibi bölünmüş ad
                        j = i + 1
                        while re.search(r"\b(?:of|for|and|ve)$", katla(l[j - 1])) or (j < len(l) and katla(l[j]) in ("studies", "dergisi")):
                            x += " " + l[j] if j < len(l) else ""
                            j += 1
                            if j >= len(l):
                                break
                        ad = re.split(r"[,;(]|\s\d|\b(?:Cilt|Sayı|Vol|No)\b", x)[0].strip()
                        if len(ad.split()) > 1:
                            k["eser"] = ad_buyut(ad)
                            break
                if k.get("eser"):
                    break
        k["baslik"], k["yazar"] = _baslik_yazar(sayfalar)
        _dergi_bilgisi(t[:3000], k)
    if not k.get("yil"):
        y = [x for x in _YIL.findall(t[:1500]) if x >= "1920"]
        k["yil"] = y[0] if y else ""
    puan = bool(k.get("eser")) * 2 + ("url" in k) * 2 + bool(re.search(r"\babstract\b|anahtar kelime|key ?words|\boz\b:?", f)) + bool(k.get("aralik")) - ("isbn" in f and not k.get("eser")) * 3
    return k, puan


def _ansiklopedi(sayfalar, toplam):
    if toplam > 60:
        return None
    bas = " ".join(sayfalar[0].split())[:1500] + " " + " ".join(sayfalar[-1].split())[-1500:]
    m = re.search(rf"((?:[{B}][{B}{K}]+\s+){{0,5}}(?:Ansiklopedisi|ANSİKLOPEDİSİ|Encyclop[a-z]+(?:\s+of(?:\s+[A-Z]\w+)+)?))", bas)
    if not m or _DERGI.search(katla(bas)):
        return None
    if re.search(r"islam ansiklopedisi", katla(m[1])) or "islamansiklopedisi.org" in bas:
        import arastirma
        k = arastirma.metni_isle("\n".join(sayfalar))["kunye"]
        k["aralik"], k["sayfa"] = k["sayfa"], ""
    else:
        k = {"tur": "ansiklopedi", "eser": ad_buyut(m[1].strip()), "yazar": "", "baslik": ""}
        c = re.search(r"\b(?:cilt|c\.)\s*:?\s*(\d{1,3})", katla(bas))
        k["cilt"] = c[1] if c else ""
        y = [x for x in _YIL.findall(bas) if x >= "1920"]
        k["yil"] = y[0] if y else ""
    l = _satirlar(sayfalar[0])
    if not k["baslik"] or len(k["baslik"]) < 2:
        k["baslik"] = next((ad_buyut(x) for x in l[:6] if x.isupper() and len(x) < 70 and not re.search("ansiklopedi", katla(x))), "")
    if not k["yazar"]:  # madde yazarı en sonda yazar
        k["yazar"] = next((_kisi_adi(x) for x in reversed(_satirlar(sayfalar[-1])) if _kisi_adi(x)), "")
    return k


def _kitap(sayfalar, meta):
    k = {"tur": "kitap"}
    l = [x for s in sayfalar[:6] for x in _satirlar(s)[:60]]
    for x in l:
        for p in re.split(r"\s+[—–|•]\s+|,\s*", x):
            f = katla(p)
            if _YAYIN.search(f) and len(p) < 70 and not re.search(r"sertifika|tel\b|hakki|copyright", f) and len(p.split()) > 1:
                k["yayinevi"] = ad_buyut(p.strip(" .:"))
                break
        if k.get("yayinevi"):
            y = _YIL.findall(x)
            k["yil"] = y[-1] if y else ""
            k["yer"] = next((_IL[w] for w in re.findall(r"\w+", katla(x)) if w in _IL), "")
            break
    m = _dolu(re.search(r"(?:bask[iı]|bas[iı]m|©|copyright)[^\n]{0,40}?((?:1[89]|20)\d\d)", katla(x)) for x in l)
    if not k.get("yil") and m:
        k["yil"] = m[1]
    if not k.get("yil"):
        i = next((i for i, x in enumerate(l) if "isbn" in katla(x)), None)
        y = _YIL.findall(" ".join(l[max(0, i - 3):i + 5])) if i is not None else []
        k["yil"] = y[-1] if y else ""
    if not k.get("yer") and (k.get("yayinevi") or re.search(r"isbn|\bbask[iı]\b", katla(" ".join(l)))):
        k["yer"] = next((_IL[katla(x.strip(" .,"))] for x in l if katla(x.strip(" .,")) in _IL), "")
    k["baslik"], k["yazar"] = _baslik_yazar(sayfalar, kitap=True)
    return k


def _dolu(it):
    return next((x for x in it if x), None)


def _meta_yazar(s):
    s = re.sub(r"\((?:ed|eds|hrsg)\.?\)", "", " ".join((s or "").split()))
    adlar = [_kisi_adi(x) for x in re.split(r"\s*[,;&]\s*|\s+(?:and|ve|und)\s+", s) if x]
    if re.search(r"computer|office|user|kullanici|windows|\bpc\b|software", katla(s)):
        return ""
    return "; ".join(adlar) if adlar and all(adlar) else ""


def bul(sayfalar, toplam, meta_baslik="", meta_yazar="", dosya_adi=""):
    """sayfalar: ilk sayfaların (ve en sonda son sayfanın) metni. meta_baslik: PDF özelliklerindeki güvenilir başlık."""
    sayfalar = [s for s in sayfalar if s.strip()] or [""]
    meta_yazar = _meta_yazar(meta_yazar)
    k = _tez(sayfalar)
    if k is None:
        k = _ansiklopedi(sayfalar, toplam)
    if k is None:
        makale, puan = _makale(sayfalar, toplam)
        k = makale if puan >= 3 or (toplam <= 40 and puan >= 1) else _kitap(sayfalar, meta_baslik)
        if k["tur"] == "kitap" and " " in meta_baslik and meta_yazar:
            k["baslik"], k["yazar"] = meta_baslik, meta_yazar
    k["baslik"] = k.get("baslik") or (meta_baslik if " " in meta_baslik else "") or dosya_adi
    k["yazar"] = k.get("yazar") or meta_yazar
    return {a: str(b or "") for a, b in k.items() if a != "erisim" or k.get("url")}


def sayfa_numaralari(sayfalar):
    """Her sayfanın en üstünde ya da en altında duran sayılar (basılı sayfa numarası adayları); boş sayfada None."""
    cikti = []
    for s in sayfalar:
        l = [" ".join(x.split()) for x in s.split("\n") if x.strip()]
        aday = set()
        for x in l[:2] + l[-2:]:
            m = re.fullmatch(r"\W*(\d{1,4})\W*", x)
            if m:
                aday.add(int(m[1]))
            elif len(x) < 160:
                aday |= {int(y) for y in re.findall(r"^(\d{1,4})\s|\s(\d{1,4})$", x) for y in y if y}
        cikti.append(aday if l else None)
    return cikti


def sayfa_farki(numaralar, no=None):
    """Basılı sayfa numarası ile PDF sırası arasındaki fark; bulunamazsa None.
    Araya numarasız levha girebildiği için önce no. sayfanın (1'den başlar) çevresine bakılır."""
    if no:
        yakin = Counter(a - i for i in range(max(1, no - 4), min(len(numaralar), no + 4) + 1) for a in numaralar[i - 1] or ()
                        if not 1800 <= a < 2050)  # yıl olabilir
        ilk = yakin.most_common(2)
        if ilk and ilk[0][1] >= 3 and (len(ilk) == 1 or ilk[0][1] > ilk[1][1]):
            return ilk[0][0]
    oy = Counter(a - i for i, n in enumerate(numaralar, 1) for a in n or ())
    if not oy:
        return None
    fark, n = oy.most_common(1)[0]
    return fark if n >= 3 and n >= 0.4 * sum(x is not None for x in numaralar) else None
