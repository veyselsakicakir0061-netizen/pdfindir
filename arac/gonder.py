"""Kaynak klasörünü Git kurmadan, GitHub CLI ile gönderir.

  gonder.py kullanici/depo --ilk        ana dala ilk yükleme
  gonder.py kullanici/depo              "surum-X.Y.Z" dalı ve PR açar (sürüm: surum.txt, açıklama: notlar/vX.Y.Z.md)
"""
import base64
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
ATLA = {"__pycache__", "cikti", "build", "dist", "veri", "indirilenler", ".git"}
GH = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"


def api(yontem, yol, veri=None):
    r = subprocess.run([GH, "api", "-X", yontem, yol] + (["--input", "-"] if veri is not None else []),
                       input=json.dumps(veri).encode() if veri is not None else None, capture_output=True)
    if r.returncode:
        sys.exit(f"{yontem} {yol}: " + r.stderr.decode("utf-8", "replace") + r.stdout.decode("utf-8", "replace"))
    return json.loads(r.stdout or b"{}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    depo, ilk = sys.argv[1], "--ilk" in sys.argv
    surum = (KOK / "surum.txt").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", surum):
        sys.exit("surum.txt 1.2.3 biçiminde olmalı")
    kok = f"repos/{depo}"
    ust = api("GET", f"{kok}/git/ref/heads/main")["object"]["sha"]
    agac = []
    for d in sorted(KOK.rglob("*")):
        g = d.relative_to(KOK)
        if d.is_file() and not ATLA & set(g.parts):
            b = api("POST", f"{kok}/git/blobs", {"content": base64.b64encode(d.read_bytes()).decode(), "encoding": "base64"})
            agac.append({"path": g.as_posix(), "mode": "100644", "type": "blob", "sha": b["sha"]})
    t = api("POST", f"{kok}/git/trees", {"tree": agac})
    c = api("POST", f"{kok}/git/commits", {"message": f"Sürüm {surum}", "tree": t["sha"], "parents": [ust]})
    if ilk:
        api("PATCH", f"{kok}/git/refs/heads/main", {"sha": c["sha"]})
        print(f"https://github.com/{depo}")
        return
    dal = f"surum-{surum}"
    api("POST", f"{kok}/git/refs", {"ref": f"refs/heads/{dal}", "sha": c["sha"]})
    notlar = (KOK / "notlar" / f"v{surum}.md").read_text(encoding="utf-8")
    p = api("POST", f"{kok}/pulls", {"title": f"Sürüm {surum}", "head": dal, "base": "main",
                                     "body": notlar + "\nMerge edilince yayımlanır.\n"})
    print(p["html_url"])


main()
