"""Instagram izninin bitmesine iki hafta kala depo sahibine GitHub üzerinden haber verir. Hiçbir topluluğu taramaz.

Bitiş günü her gün Meta'ya sorulur (tek istek), böylece izin yenilenince yeni tarih kendiliğinden bilinir.
Meta tarihi vermezse YEDEK_BITIS kullanılır. Uyarı bir GitHub kaydıdır (issue): sahibine bildirim gider,
7, 3 ve 1 gün kala ve bitince hatırlatılır, izin yenilenince kendiliğinden kapanır.

    python3 izin_uyarisi.py          # INSTAGRAM_TOKEN; kayıt açmak için GITHUB_TOKEN ve GITHUB_REPOSITORY gerekir
    python3 izin_uyarisi.py --kuru   # yalnızca ne yapacağını yazar

Anahtar çıktıya ya da kayda yazılmaz.
"""
import json
import os
import sys
import urllib.request
from datetime import date, datetime

import cek_instagram as ci

YEDEK_BITIS = date(2027, 3, 25)  # Meta'dan okunamazsa; izin yenilenince değiştir
ESIK = 14
HATIRLAT = (7, 3, 1, 0)
BASLIK = "Instagram izni yenilenmeli"
ADIMLAR = """Yenilenmezse öteki üniversitelerin etkinlikleri güncellenmez; İYTE çalışmaya devam eder.

**Anahtarı bu sayfaya asla yazma, burası herkese açık.**

1. [Graph API Explorer](https://developers.facebook.com/tools/explorer/) sayfasında "Topluluk Takvimi" uygulaması ve **User Token** seçiliyken **Generate Access Token**'a bas, izinleri onayla.
2. Çıkan anahtarı [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/) sayfasında **Debug** ile aç, en alttaki **Extend Access Token** ile uzat ve yeni anahtarı kopyala.
3. Explorer'a dön, yeni anahtarı Access Token kutusuna yapıştır, sorgu kutusuna `1615367648321379?fields=access_token` yazıp **Submit**'e bas.
4. Sonuçtaki `access_token` değerini kopyala. Bu depoda **Settings → Secrets and variables → Actions → INSTAGRAM_TOKEN** kaydını onunla güncelle.

Yenileme bir sonraki günlük kontrolde görülünce bu kayıt kendiliğinden kapanır."""


def bitis_bul(token, iste=ci._iste):
    """(bitiş günü, anahtar geçerli mi, tarih Meta'dan mı)"""
    try:
        veri, _ = iste("debug_token", {"input_token": token}, token)
    except ci.InstagramHatasi as h:
        return YEDEK_BITIS, h.kod != 190, False
    v = veri.get("data") or {}
    if v.get("is_valid") is False:
        return YEDEK_BITIS, False, False
    sureler = [v[k] for k in ("data_access_expires_at", "expires_at") if v.get(k)]  # 0: süresiz
    if not sureler:
        return YEDEK_BITIS, True, False
    return datetime.fromtimestamp(min(sureler), ci.TR).date(), True, True


def karar(bugun, bitis, gecerli, acik):
    """(işlem, mesaj); işlem: None, "ac", "hatirlat", "kapat". acik: açık uyarı kaydı var mı"""
    kalan = (bitis - bugun).days
    gun = f"{bitis:%d.%m.%Y}"
    if not gecerli:
        mesaj = "Instagram anahtarı artık geçerli değil; öteki üniversiteler taranamıyor."
        return (None if acik else "ac"), mesaj
    if kalan > ESIK:
        return ("kapat" if acik else None), f"Instagram izni {gun} tarihine kadar geçerli ({kalan} gün)."
    mesaj = f"Instagram izninin bitmesine {kalan} gün kaldı (son gün: {gun})." if kalan > 0 else f"Instagram izninin süresi doldu (son gün: {gun})."
    if not acik:
        return "ac", mesaj
    return ("hatirlat" if kalan in HATIRLAT else None), mesaj


def github(yol, veri=None, yontem=None):
    istek = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{yol}",
                                   data=json.dumps(veri).encode() if veri is not None else None, method=yontem,
                                   headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(istek, timeout=60) as r:
        return json.loads(r.read().decode() or "null")


def uygula(islem, mesaj, no, sahip, gh=github):
    if islem == "ac":
        gh("issues", {"title": BASLIK, "body": f"@{sahip} {mesaj}\n\n{ADIMLAR}", "assignees": [sahip]})
    elif islem == "hatirlat":
        gh(f"issues/{no}/comments", {"body": f"@{sahip} {mesaj}"})
    elif islem == "kapat":
        gh(f"issues/{no}/comments", {"body": f"İzin yenilenmiş. {mesaj}"})
        gh(f"issues/{no}", {"state": "closed"}, "PATCH")


def main():
    token = os.environ.get("INSTAGRAM_TOKEN", "").strip()
    if not token:
        sys.exit("INSTAGRAM_TOKEN yok.")
    bitis, gecerli, meta = bitis_bul(token)
    aciklar = [k for k in github("issues?state=open&per_page=100") if k["title"] == BASLIK and k["user"]["login"] == "github-actions[bot]"]
    no = aciklar[0]["number"] if aciklar else None
    islem, mesaj = karar(datetime.now(ci.TR).date(), bitis, gecerli, bool(no))
    print(mesaj, "| tarih kaynağı:", "Meta" if meta else "yedek tarih", "| işlem:", islem or "yok")
    if "--kuru" not in sys.argv:
        uygula(islem, mesaj, no, os.environ["GITHUB_REPOSITORY"].split("/")[0])


if __name__ == "__main__":
    main()
