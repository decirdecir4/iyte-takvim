"""Instagram'ın resmî API'si (Business Discovery) ile toplulukların son gönderilerini okur. Ücretsizdir.

İYTE için DENEME aşamasında: siteyi ve gonderiler.json'u değiştirmez. Her gece Apify'ın bulduklarıyla
karşılaştırır, sonucu veri/karsilastirma.json'a yazar.

    python3 cek_instagram.py        # INSTAGRAM_TOKEN ortam değişkeni gerekir

Sınırlar (Meta'nın kuralları):
 - Yalnızca İşletme ve İçerik Üreticisi hesapları okunur; kişisel hesaplar "bulunamıyor" döner.
 - Ortak (collab) gönderi yalnızca asıl sahibinin hesabında görünür; bu yüzden ORTAK_SAHIPLER de sorulur.
 - Açıklamalarda @ işareti gelmez. Saatte yaklaşık 200 istek hakkı vardır; her hesap 1 istektir.
Öteki üniversiteler (cek_diger.py) doğrudan bu modülle okunur.
Anahtar koda, çıktıya ya da hata mesajına yazılmaz.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parent
VERI = KOK / "veri"
TR = timezone(timedelta(hours=3))
API = "https://graph.facebook.com/v27.0"
IG_NO = "17841461039413684"  # @topluluktakvimi (gizli bilgi değildir)
GONDERI_SAYISI = 12          # hesap başına en yeni kaç gönderi istenir
PENCERE = timedelta(days=7)  # karşılaştırılan süre
DUR_KODLARI = {4, 10, 17, 32, 190, 200, 613}  # sınır doldu / izin yok / anahtar geçersiz
SINIR_KODLARI = {4, 17, 32, 613}              # yalnızca saatlik sınır: beklenince geçer
DOLULUK = 88                 # saatlik hakkın yüzde kaçı dolunca beklenir
ENGEL_KODLARI = DUR_KODLARI - SINIR_KODLARI   # beklemekle geçmez; istek göndermeyi bırakmak gerekir
BEKLEME = 10 * 60            # saniye
ORTAK_SAHIPLER = ["ieeeiyte.ras", "ieeeiyte.wie", "ieeeiyte.ea", "iztechroboleague",
                  "createchiztech", "gsb_iytegencofis", "gradiakoro"]


class InstagramHatasi(RuntimeError):
    def __init__(self, kod, mesaj):
        super().__init__(f"[{kod}] {mesaj}")
        self.kod = kod


def _iste(yol, sorgu, token):
    req = urllib.request.Request(f"{API}/{yol}?{urllib.parse.urlencode(sorgu)}",
                                 headers={"Authorization": f"Bearer {token}"})
    for deneme in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                try:
                    kullanim = max(json.loads(r.headers.get("x-app-usage") or "{}").values(), default=0)
                except (ValueError, TypeError):
                    kullanim = 0
                return json.loads(r.read().decode()), kullanim
        except urllib.error.HTTPError as h:
            try:
                e = json.loads(h.read().decode())["error"]
            except (ValueError, KeyError, TypeError):
                e = {}
            if h.code >= 500 and e.get("code") not in DUR_KODLARI and deneme < 2:
                time.sleep(3 * (deneme + 1))
                continue
            mesaj = str(e.get("message") or f"HTTP {h.code}").replace(token, "***")
            raise InstagramHatasi(e.get("code"), mesaj) from None
        except (urllib.error.URLError, TimeoutError) as h:
            if deneme == 2:
                raise InstagramHatasi(None, f"bağlantı hatası: {type(h).__name__}") from None
            time.sleep(3 * (deneme + 1))


def gonderi_cevir(hesap, m):
    """API kaydını guncelle.py'deki gönderi biçimine çevirir; uygun değilse None."""
    kod = re.search(r"/(?:p|reel|tv)/([^/?]+)", m.get("permalink") or "")
    try:
        zaman = int(datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").timestamp())
    except (KeyError, ValueError):
        return None
    return {"hesap": hesap, "kod": kod.group(1), "zaman": zaman, "aciklama": m.get("caption") or "",
            "baglanti": m["permalink"]} if kod else None


def topla(hesaplar, token, bekle=0.3, bitis=None, uyu=time.sleep):
    """(gönderiler {kod: gönderi}, okunamayan [hesap], sorunlu {hesap: mesaj}, bilgi)

    bitis (time.time() değeri) verilirse saatlik sınır dolduğunda durmaz: hak yenilenene kadar bekler.
    Süre yetmezse okunmayanlar bilgi["kalan"] içinde döner."""
    gonderiler, okunamayan, sorunlu, bilgi = {}, [], {}, {"okunan": 0, "en_yuksek_kullanim": 0, "yarida_kaldi": None}
    sira = list(hesaplar)
    while sira:
        h = sira[0]
        alan = f"business_discovery.username({h}){{username,media.limit({GONDERI_SAYISI}){{caption,timestamp,permalink}}}}"
        try:
            veri, kullanim = _iste(IG_NO, {"fields": alan}, token)
        except InstagramHatasi as e:
            if e.kod in SINIR_KODLARI and bitis and time.time() + BEKLEME < bitis:
                uyu(BEKLEME)
                continue
            if e.kod in DUR_KODLARI:
                bilgi["yarida_kaldi"] = f"{h}: {e}"
                if e.kod in ENGEL_KODLARI:
                    bilgi["engel"] = str(e)
                if bitis:
                    bilgi["kalan"] = sira
                break
            sira.pop(0)
            if e.kod == 110:
                okunamayan.append(h)
            else:
                sorunlu[h] = str(e)
            continue
        sira.pop(0)
        bilgi["okunan"] += 1
        bilgi["en_yuksek_kullanim"] = max(bilgi["en_yuksek_kullanim"], kullanim)
        for m in (veri.get("business_discovery", {}).get("media") or {}).get("data", []):
            g = gonderi_cevir(h, m)
            if g:
                gonderiler[g["kod"]] = g
        if bitis and kullanim >= DOLULUK and sira:  # sınıra çarpmadan önce hakkın bir kısmı yenilensin
            if time.time() + BEKLEME >= bitis:
                bilgi.update(yarida_kaldi="süre yetmedi", kalan=sira)
                break
            uyu(BEKLEME)
        uyu(bekle)
    return gonderiler, okunamayan, sorunlu, bilgi


def _sade(s):
    return re.sub(r"[@\s]+", "", s)


def karsilastir(api, havuz, okunamayan, sorulan, son_tarama, simdi):
    """Son 7 günün gönderilerini karşılaştırır. havuz: Apify'dan biriken gönderiler."""
    bas = (simdi - PENCERE).timestamp()
    a = {k: g for k, g in api.items() if g["zaman"] >= bas}
    b = {k: g for k, g in havuz.items() if g["zaman"] >= bas}
    satir = lambda g: f"{g['hesap']} {g['kod']}"
    eksik = {"hesap_okunamiyor": [], "ortak_gonderi": [], "aciklanamayan": []}
    for k in b.keys() - a.keys():
        g = b[k]
        m = re.search(r"instagram\.com/([^/]+)/(?:p|reel|tv)/", g["baglanti"])
        sahip = m.group(1).lower() if m else g["hesap"]
        neden = ("hesap_okunamiyor" if g["hesap"] in okunamayan or sahip in okunamayan
                 else "ortak_gonderi" if sahip not in sorulan else "aciklanamayan")
        eksik[neden].append(satir(g))
    yalniz_api = a.keys() - b.keys()
    ortak = a.keys() & b.keys()
    return {
        "ikisinde_de": len(ortak),
        "aciklamasi_farkli": sorted(satir(a[k]) for k in ortak if _sade(a[k]["aciklama"]) != _sade(b[k]["aciklama"])),
        "apify_kacirmis": sorted(satir(a[k]) for k in yalniz_api if a[k]["zaman"] < son_tarama),
        "apify_taramasindan_sonra": sum(a[k]["zaman"] >= son_tarama for k in yalniz_api),
        "api_goremedi": {n: sorted(l) for n, l in eksik.items()},
    }


def main():
    token = os.environ.get("INSTAGRAM_TOKEN", "").strip()
    if not token:
        print("INSTAGRAM_TOKEN yok, karşılaştırma atlandı.")
        return
    oku = lambda ad: json.loads((VERI / ad).read_text(encoding="utf-8"))
    simdi = datetime.now(TR)
    takip = list(dict.fromkeys((KOK / "topluluklar.txt").read_text(encoding="utf-8").lower().split()))
    hesaplar = takip + [h for h in ORTAK_SAHIPLER if h not in takip]
    api, okunamayan, sorunlu, bilgi = topla(hesaplar, token)
    kayit = {"zaman": simdi.isoformat(timespec="minutes"), "sorulan": len(hesaplar), **bilgi,
             "okunamayan": okunamayan, "sorunlu": sorunlu}
    if not bilgi["yarida_kaldi"]:  # yarım taramanın karşılaştırması yanıltır
        son = datetime.fromisoformat(oku("durum.json")["son_tarama"]).timestamp()
        kayit["son_7_gun"] = karsilastir(api, oku("gonderiler.json")["gonderiler"], set(okunamayan), set(hesaplar), son, simdi)
    yol = VERI / "karsilastirma.json"
    gecmis = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else []
    yol.write_text(json.dumps((gecmis + [kayit])[-30:], ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(kayit, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.exit(main())
