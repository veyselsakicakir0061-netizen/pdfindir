"""Bilinen sitelerin linklerini doğrudan indirme adresine çevirir; dosya adı yardımcıları."""
import re
import urllib.parse as up

BELGE = {"pdf", "doc", "docx", "odt", "rtf", "xls", "xlsx", "ods", "csv", "ppt", "pptx", "pps", "ppsx", "odp",
         "epub", "zip", "txt"}
MIME = {
    "application/pdf": "pdf", "application/x-pdf": "pdf", "application/msword": "doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.ms-excel": "xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.ms-powerpoint": "ppt",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "application/epub+zip": "epub", "application/zip": "zip", "application/x-zip-compressed": "zip",
    "application/rtf": "rtf", "text/csv": "csv", "text/plain": "txt",
}


def linkleri_ayikla(metin):
    # Kesme işareti adresin parçası olabilir (…DÂFİ'Ü'L…); yalnızca link tırnak içindeyse sınır sayılır
    bulunan = re.findall(r"(?<=')https?://[^\s<>\"'“”]+|(?<!')https?://[^\s<>\"“”]+", metin or "")
    if not bulunan and re.fullmatch(r"\s*[\w-]+(\.[\w-]+)+(/\S*)?\s*", metin or ""):
        bulunan = ["https://" + metin.strip()]
    temiz = []
    for u in bulunan:
        u = u.rstrip(".,;'")
        if u.endswith(")") and "(" not in u:
            u = u[:-1]
        if u not in temiz:
            temiz.append(u)
    return temiz


_VIKI = re.compile(r"(?:^|\.)(?:wikipedia|wikisource|wikimedia|wikibooks|wiktionary|wikiquote)\.org$")


def viki_dosyasi(url):
    """Vikipedi, Vikikaynak ve Commons: "/wiki/Dosya:ad.pdf" PDF değil, onu tanıtan sayfadır.
    None: viki sayfası değil; "": başka bir viki sayfası; yoksa dosyanın doğrudan adresi."""
    p = up.urlsplit(url)
    h = (p.hostname or "").lower()
    if not _VIKI.search(h) or h.startswith("upload.") or not p.path.startswith(("/wiki/", "/w/")):
        return None
    if p.path.startswith("/wiki/Special:Redirect/file/"):
        return url
    m = re.match(r"/wiki/(?:Dosya|File|Datei|Fichier|Archivo|Файл|ملف|پرونده|Image|Resim):([^/]+)$", up.unquote(p.path), re.I)
    if not m or uzanti(m[1]) not in BELGE:
        return ""
    return f"{p.scheme}://{p.netloc}/wiki/Special:Redirect/file/" + up.quote(m[1])


def cevir(url):
    """(indirme adresi, kaynak adı) döndürür."""
    p = up.urlsplit(url.strip())
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("Geçersiz link")
    h, q = p.hostname.lower(), up.parse_qs(p.query)
    if h in ("drive.google.com", "drive.usercontent.google.com"):
        m = re.search(r"/file/(?:u/\d+/)?d/([\w-]+)", p.path)
        kimlik = m.group(1) if m else q.get("id", [None])[0]
        if kimlik:
            ek = {"id": kimlik, "export": "download", "confirm": "t"}
            if "resourcekey" in q:
                ek["resourcekey"] = q["resourcekey"][0]
            return "https://drive.usercontent.google.com/download?" + up.urlencode(ek), "Google Drive"
    if h == "docs.google.com":
        m = re.match(r"/(document|spreadsheets|presentation)/(?:u/\d+/)?d/(?!e/)([\w-]+)", p.path)
        if m:
            son = "/export/pdf" if m[1] == "presentation" else "/export?format=pdf"
            return f"https://docs.google.com/{m[1]}/d/{m[2]}{son}", "Google Docs"
    if h == "dropbox.com" or h.endswith(".dropbox.com"):
        q2 = [(k, v) for k, v in up.parse_qsl(p.query, keep_blank_values=True) if k not in ("dl", "raw")]
        return up.urlunsplit((p.scheme, p.netloc, p.path, up.urlencode(q2 + [("dl", "1")]), "")), "Dropbox"
    if h in ("github.com", "www.github.com"):
        m = re.match(r"/([^/]+)/([^/]+)/(?:blob|raw)/(.+)", p.path)
        if m:
            return f"https://github.com/{m[1]}/{m[2]}/raw/{m[3]}", "GitHub"
    if h == "arxiv.org" or h.endswith(".arxiv.org"):
        m = re.match(r"/(?:abs|pdf|html)/(.+?)(?:\.pdf)?/?$", p.path)
        if m:
            return "https://arxiv.org/pdf/" + m[1], "arXiv"
    viki = viki_dosyasi(up.urlunsplit((p.scheme, p.netloc, p.path, "", "")))
    if viki:
        return viki, "Wikimedia"
    return up.urlunsplit((p.scheme, p.netloc, p.path, p.query, "")), ""


def uzanti(ad):
    return ad.rsplit(".", 1)[-1].lower() if "." in ad else ""


def belge_linki(url):
    """Link, sayfa açılmadan belge olarak tanınabiliyor mu?"""
    try:
        yeni, kaynak = cevir(url)
    except ValueError:
        return False
    yol = up.urlsplit(yeni).path.lower()
    if kaynak in ("Google Drive", "Google Docs", "arXiv", "Wikimedia"):
        return True
    if viki_dosyasi(url) is not None:
        return False
    return uzanti(yol) in BELGE - {"txt", "csv"}


def temiz_ad(ad):
    ad = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", ad)
    ad = re.sub(r"\s+", " ", ad).strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", ad):
        ad = "_" + ad
    if len(ad) > 140:
        u = uzanti(ad)
        ad = ad[:130].strip() + ("." + u if u and len(u) < 6 else "")
    return ad


def adres_adi(url):
    return temiz_ad(up.unquote(up.urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]))


def baslik_adi(cd):
    """Content-Disposition başlığından dosya adı."""
    if not cd:
        return ""
    m = re.search(r"filename\*\s*=\s*([\w-]+)''([^;]+)", cd, re.I)
    if m:
        try:
            return temiz_ad(up.unquote(m[2].strip().strip('"'), encoding=m[1]))
        except LookupError:
            pass
    m = re.search(r'filename\s*=\s*(?:"([^"]*)"|([^;]+))', cd, re.I)
    if not m:
        return ""
    ad = (m[1] or m[2] or "").strip()
    try:
        ad = ad.encode("latin-1").decode("utf-8")
    except UnicodeError:
        pass
    return temiz_ad(up.unquote(ad))
