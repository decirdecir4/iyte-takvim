"""Instagram izninin bitmesine iki hafta kala ya da Meta erişimi engelleyince depo sahibine GitHub üzerinden haber verir.
Hiçbir topluluğu taramaz.

Erişim her gün kendi hesabımızın adı sorularak denenir. Engel varsa ayrı bir kayıt açılır, engel kalkınca kapanır.
Neden okunamadığı anlaşılamazsa iş kırmızı olur; "geçerli" denmez.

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
ENGEL_BASLIK = "Meta erişimi engelledi, hesap onayı gerekebilir"
ENGEL_ADIMLAR = """Bu sürdükçe öteki üniversitelerin etkinlikleri güncellenmez; İYTE çalışmaya devam eder. Hesabı zorlamamak için tarama ilk engelde durur.

1. [Meta geliştirici sayfasını](https://developers.facebook.com/apps/) Topluluk Takvimi hesabıyla aç.
2. "Account confirmation needed" yazıyorsa **Confirm Account**'a basıp adımları tamamla. Başka bir uyarı varsa orada yazanı izle.
3. Başka bir şey yapma: sistem sonraki gece kendiliğinden devam eder, bu kayıt da günlük kontrolde kapanır.

**Şifreni, kodunu ya da anahtarını bu sayfaya asla yazma, burası herkese açık.**"""
ADIMLAR = """Yenilenmezse öteki üniversitelerin etkinlikleri güncellenmez; İYTE çalışmaya devam eder.

**Anahtarı bu sayfaya asla yazma, burası herkese açık.**

1. [Graph API Explorer](https://developers.facebook.com/tools/explorer/) sayfasında "Topluluk Takvimi" uygulaması ve **User Token** seçiliyken **Generate Access Token**'a bas, izinleri onayla.
2. Çıkan anahtarı [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/) sayfasında **Debug** ile aç, en alttaki **Extend Access Token** ile uzat ve yeni anahtarı kopyala.
3. Explorer'a dön, yeni anahtarı Access Token kutusuna yapıştır, sorgu kutusuna `1615367648321379?fields=access_token` yazıp **Submit**'e bas.
4. Sonuçtaki `access_token` değerini kopyala. Bu depoda **Settings → Secrets and variables → Actions → INSTAGRAM_TOKEN** kaydını onunla güncelle.

Yenileme bir sonraki günlük kontrolde görülünce bu kayıt kendiliğinden kapanır."""


def erisim(token, iste=ci._iste):
    """("acik" | "engel" | "gecersiz" | "bilinmiyor", Meta'nın mesajı)"""
    try:
        iste(ci.IG_NO, {"fields": "username"}, token)
        return "acik", ""
    except ci.InstagramHatasi as h:
        if h.kod == 190:
            return "gecersiz", str(h)
        return ("engel" if h.kod in ci.ENGEL_KODLARI or "blocked" in str(h).lower() else "bilinmiyor"), str(h)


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


def uygula(islem, mesaj, no, sahip, gh=github, baslik=BASLIK, adimlar=ADIMLAR):
    if islem == "ac":
        gh("issues", {"title": baslik, "body": f"@{sahip} {mesaj}\n\n{adimlar}", "assignees": [sahip]})
    elif islem == "hatirlat":
        gh(f"issues/{no}/comments", {"body": f"@{sahip} {mesaj}"})
    elif islem == "kapat":
        gh(f"issues/{no}/comments", {"body": f"Sorun çözüldü. {mesaj}"})
        gh(f"issues/{no}", {"state": "closed"}, "PATCH")


def main():
    token = os.environ.get("INSTAGRAM_TOKEN", "").strip()
    if not token:
        sys.exit("INSTAGRAM_TOKEN yok.")
    kuru, sahip = "--kuru" in sys.argv, os.environ["GITHUB_REPOSITORY"].split("/")[0]
    kayitlar = {k["title"]: k["number"] for k in github("issues?state=open&per_page=100") if k["user"]["login"] == "github-actions[bot]"}

    durum, neden = erisim(token)
    if durum == "bilinmiyor":  # sessiz kalma: kırmızı iş GitHub'dan e-posta gönderir
        sys.exit(f"Meta'ya erişim kontrol edilemedi: {neden}")
    no = kayitlar.get(ENGEL_BASLIK)
    if durum == "engel":
        islem, mesaj = (None if no else "ac"), f"Meta, Instagram erişimini engelledi. Cevabı: {neden}"
    else:
        islem, mesaj = ("kapat" if no else None), "Meta engeli yok."
    print(mesaj, "| işlem:", islem or "yok")
    if not kuru:
        uygula(islem, mesaj, no, sahip, baslik=ENGEL_BASLIK, adimlar=ENGEL_ADIMLAR)
    if durum == "engel":
        return  # engel sürerken bitiş günü okunamaz

    bitis, gecerli, meta = bitis_bul(token)
    gecerli = gecerli and durum != "gecersiz"
    no = kayitlar.get(BASLIK)
    islem, mesaj = karar(datetime.now(ci.TR).date(), bitis, gecerli, bool(no))
    print(mesaj, "| tarih kaynağı:", "Meta" if meta else "yedek tarih", "| işlem:", islem or "yok")
    if not kuru:
        uygula(islem, mesaj, no, sahip)


if __name__ == "__main__":
    main()
