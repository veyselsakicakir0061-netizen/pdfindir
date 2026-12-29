# PDFindir

Windows için PDF ve belge indirme, okuma ve araştırma uygulaması.

**Kurulum:** Releases sayfasından `PDFindir.exe` dosyasını indirip bir klasöre koyun. Exe'nin yanında başka dosya oluşmaz; indirilenler, OCR'li PDF'ler ve kayıtlar `Belgeler\PDF Uygulaması` klasöründe durur. Yeni sürümler uygulamanın içinden yüklenir.

**Geliştirme:** `python -m pip install -r requirements.txt`, ardından `python main.py`. Testler: `python testler/test_motor.py`. `surum.txt` değişikliği `main` dalına birleşince GitHub Actions exe'yi derleyip yayımlar.
