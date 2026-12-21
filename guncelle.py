#!/usr/bin/env python3
"""Sistemin tamamı tek komut: yeni gönderileri çek → etkinlikleri kuralla ayıkla → siteyi oluştur.

Hiçbir yapay zekâ modeli kullanılmaz. Her gece GitHub Actions bunu çalıştırır.

    python3 guncelle.py                      # APIFY_TOKEN ile gerçek tarama
    python3 guncelle.py --ornek dosya.json   # Apify yerine kayıtlı bir Apify çıktısıyla dene (ücretsiz)
    python3 guncelle.py --cekme              # çekmeden, eldeki veriyle siteyi yeniden oluştur

Adımlar:
 1. veri/durum.json'daki son tarama zamanını oku (ilk seferde eldeki en yeni gönderiden bulunur).
 2. Apify'dan yalnızca o andan (3 saat payla) sonraki gönderileri iste.  →  "D yöntemi"
 3. Daha önce görülmemiş gönderileri veri/gonderiler.json'a ekle (aynı kodlu gönderi tekrar eklenmez).
 4. ayristir.py: açıklamalardan tarih/saat/yer çıkar; etkinlik olmayanlar kenarda kalır.
 5. takvim_olustur.py: site/index.html ve site/etkinlikler.ics'i yaz.
"""
import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

KOK = Path(__file__).resolve().parent
VERI = KOK / "veri"
SITE = KOK / "site"
TR = timezone(timedelta(hours=3))
PAY = timedelta(hours=3)  # geç görünen gönderiler için küçük güvenlik payı (fazlası tekrar ücretlendirilir)


def oku(yol, varsayilan):
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else varsayilan


def yaz(yol, veri):
    yol.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")


def kullanici_adi(url):
    parca = [p for p in urlparse(url or "").path.split("/") if p]
    return parca[0].lower() if parca else ""


def donustur(oge, takip, adlar):
    """Apify kaydını bizim gönderi biçimimize çevirir; uygun değilse None."""
    kod = oge.get("shortCode")
    if not kod or oge.get("error"):
        return None
    sahip = (oge.get("ownerUsername") or "").lower()
    kaynak = kullanici_adi(oge.get("inputUrl"))
    # Ortak (collab) gönderide sahibi takip ediliyorsa ona, değilse sorgulanan profile yaz
    hesap = sahip if sahip in takip else kaynak if kaynak in takip else sahip
    try:
        zaman = int(datetime.fromisoformat(oge["timestamp"].replace("Z", "+00:00")).timestamp())
    except (KeyError, ValueError):
        return None
    return {
        "hesap": hesap,
        "hesap_adi": adlar.get(hesap, {}).get("ad", hesap),
        "kod": kod,
        "zaman": zaman,
        "aciklama": oge.get("caption") or "",
        "baglanti": oge.get("url") or f"https://www.instagram.com/p/{kod}/",
    }


def main():
    from topluluk_adlari import adlar as adlari_yukle
    arg = sys.argv[1:]
    takip = [h.strip().lower() for h in (KOK / "topluluklar.txt").read_text(encoding="utf-8").split() if h.strip()]
    adlar = adlari_yukle()
    havuz = oku(VERI / "gonderiler.json", {"gonderiler": {}, "hesaplar": {}})
    gonderiler = havuz["gonderiler"]
    durum = oku(VERI / "durum.json", {})
    simdi = datetime.now(TR)

    yeni_kodlar = []
    if "--cekme" not in arg:
        if durum.get("son_tarama"):
            son = datetime.fromisoformat(durum["son_tarama"])
        elif gonderiler:
            son = datetime.fromtimestamp(max(g["zaman"] for g in gonderiler.values()), TR)
        else:
            son = simdi - timedelta(days=21)  # hiç veri yoksa son 3 hafta
        # Tam zaman damgası (UTC) verilir; yalnızca tarih verilirse Apify o günün tamamını
        # tekrar döndürür ve zaten bilinen gönderiler için de ücret alınır.
        esik = (son - PAY).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        if "--ornek" in arg:
            ogeler = json.loads(Path(arg[arg.index("--ornek") + 1]).read_text(encoding="utf-8"))
            print(f"Örnek dosyadan {len(ogeler)} kayıt okundu (Apify çağrılmadı).")
        else:
            from cek_apify import yeni_gonderiler
            print(f"{len(takip)} profil, {esik} tarihinden yeni gönderiler isteniyor…", flush=True)
            ogeler = yeni_gonderiler(takip, esik)

        degisen = 0
        for oge in ogeler:
            g = donustur(oge, set(takip), adlar)
            if not g:
                continue
            if g["kod"] not in gonderiler:
                gonderiler[g["kod"]] = g
                yeni_kodlar.append(g["kod"])
            elif gonderiler[g["kod"]]["aciklama"] != g["aciklama"] and g["aciklama"]:
                gonderiler[g["kod"]]["aciklama"] = g["aciklama"]  # açıklama düzenlenmişse güncelle
                degisen += 1
        havuz["hesaplar"] = {h: adlar.get(h, {}).get("ad", h) for h in takip}
        yaz(VERI / "gonderiler.json", havuz)
        yaz(VERI / "son_tarama.json", {"tarih": simdi.strftime("%Y-%m-%d"), "profil": len(takip), "kodlar": yeni_kodlar})
        print(f"{len(yeni_kodlar)} yeni gönderi eklendi, {degisen} açıklama güncellendi. Toplam {len(gonderiler)} gönderi.")

    import ayristir
    import takvim_olustur
    sys.argv = sys.argv[:1]  # alt betikler kendi argümanlarını okumasın
    ayristir.main()
    takvim_olustur.main()

    SITE.mkdir(exist_ok=True)
    shutil.copyfile(KOK / "takvim.html", SITE / "index.html")
    shutil.copyfile(KOK / "etkinlikler.ics", SITE / "etkinlikler.ics")
    (SITE / ".nojekyll").write_text("")

    if "--cekme" not in arg:
        durum["son_tarama"] = simdi.isoformat(timespec="seconds")
        yaz(VERI / "durum.json", durum)
    print(f"Site hazır: {SITE / 'index.html'}")


if __name__ == "__main__":
    sys.path.insert(0, str(KOK))
    main()
