"""Apify "Instagram Post Scraper" ile yalnızca belirli bir tarihten yeni gönderileri çeker.

Yalnızca Python standart kütüphanesi kullanılır. Anahtar (token) koda yazılmaz,
APIFY_TOKEN ortam değişkeninden okunur (GitHub'da: Settings → Secrets → APIFY_TOKEN).

Ücret, dönen gönderi sayısına göre işler (ücretsiz planda ~2,70 $ / 1000 gönderi).
Tarih filtresi sayesinde her gün yalnızca yeni gönderiler döner; ayrıca bir koşunun
harcayabileceği tutar MAKS_UCRET_USD ile sınırlanır.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

AKTOR = "apify~instagram-post-scraper"
API = "https://api.apify.com/v2"
MAKS_UCRET_USD = float(os.environ.get("APIFY_MAKS_UCRET_USD", "0.50"))  # tek koşu için üst sınır
PROFIL_BASI = int(os.environ.get("APIFY_PROFIL_BASI", "8"))  # bir profilden en çok kaç yeni gönderi
BEKLEME_SN = 40 * 60  # koşu en fazla bu kadar beklenir


class ApifyHatasi(RuntimeError):
    pass


def _istek(yontem, yol, token, govde=None, sorgu=None):
    url = f"{API}{yol}" + (f"?{urllib.parse.urlencode(sorgu)}" if sorgu else "")
    veri = json.dumps(govde).encode() if govde is not None else None
    req = urllib.request.Request(url, data=veri, method=yontem, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    for deneme in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as h:
            if h.code in (401, 403):
                raise ApifyHatasi("Apify anahtarı geçersiz ya da yetkisiz (APIFY_TOKEN'ı kontrol et).") from h
            if h.code == 402:
                raise ApifyHatasi("Apify kredisi bitti; bu ayki ücretsiz hak dolmuş olabilir.") from h
            if deneme == 3:
                raise ApifyHatasi(f"Apify isteği başarısız: HTTP {h.code} {h.read()[:300]!r}") from h
        except urllib.error.URLError as h:
            if deneme == 3:
                raise ApifyHatasi(f"Apify'a ulaşılamadı: {h.reason}") from h
        time.sleep(5 * (deneme + 1))


def yeni_gonderiler(kullanicilar, su_tarihten_yeni, token=None):
    """kullanicilar: ['ieeeiyte', ...]; su_tarihten_yeni: 'YYYY-MM-DDTHH:MM:SSZ' (UTC zaman damgası).
    Apify'ın ham gönderi kayıtlarını (dict listesi) döndürür."""
    token = token or os.environ.get("APIFY_TOKEN")
    if not token:
        raise ApifyHatasi("APIFY_TOKEN ortam değişkeni yok.")
    girdi = {
        "username": [f"https://www.instagram.com/{k}/" for k in kullanicilar],
        "resultsLimit": PROFIL_BASI,
        "onlyPostsNewerThan": su_tarihten_yeni,
        "skipPinnedPosts": True,
        "dataDetailLevel": "basicData",
    }
    kosu = _istek("POST", f"/acts/{AKTOR}/runs", token, girdi,
                  {"maxTotalChargeUsd": f"{MAKS_UCRET_USD:.2f}", "waitForFinish": 60})["data"]
    bas = time.time()
    while kosu["status"] in ("READY", "RUNNING"):
        if time.time() - bas > BEKLEME_SN:
            raise ApifyHatasi(f"Apify koşusu {BEKLEME_SN // 60} dakikada bitmedi (koşu: {kosu['id']}).")
        kosu = _istek("GET", f"/actor-runs/{kosu['id']}", token, sorgu={"waitForFinish": 60})["data"]
    if kosu["status"] != "SUCCEEDED":
        raise ApifyHatasi(f"Apify koşusu '{kosu['status']}' ile bitti (koşu: {kosu['id']}).")
    ogeler, ofset = [], 0
    while True:
        parca = _istek("GET", f"/datasets/{kosu['defaultDatasetId']}/items", token,
                       sorgu={"clean": "true", "offset": ofset, "limit": 1000})
        ogeler += parca
        if len(parca) < 1000:
            break
        ofset += 1000
    ucret = kosu.get("usageTotalUsd")
    print(f"Apify: {len(ogeler)} kayıt döndü" + (f", maliyet ≈ {ucret:.3f} $" if ucret is not None else ""), flush=True)
    return ogeler
