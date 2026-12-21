#!/usr/bin/env python3
"""Sistemin tamamı tek komut: yeni gönderileri çek → etkinlikleri kuralla ayıkla → siteyi oluştur.

Hiçbir yapay zekâ modeli kullanılmaz. Her gece GitHub Actions bunu çalıştırır.

    python3 guncelle.py                      # APIFY_TOKEN ile gerçek tarama
    python3 guncelle.py --ornek dosya.json   # Apify yerine kayıtlı bir Apify çıktısıyla dene (ücretsiz)
    python3 guncelle.py --cekme              # çekmeden, eldeki veriyle siteyi yeniden oluştur

Adımlar:
 1. veri/durum.json'daki son tarama zamanını oku (ilk seferde eldeki en yeni gönderiden bulunur).
 2. Apify'dan yalnızca o andan (3 saat payla) sonraki gönderileri iste.  →  "D yöntemi"
    Son 3 ayda paylaşım yapmamış topluluklara her gece değil, haftada bir bakılır.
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
PAY = timedelta(hours=3)  # geç görünen gönderiler için küçük güvenlik payı
# Apify, yeni gönderisi olmasa da taranan her profil için ücret alır (~0,0017 $).
# Bu yüzden son 3 ayda paylaşım yapmamış topluluklara her gece değil, haftada bir bakılır.
AKTIF_SURE = timedelta(days=90)
# Sessiz topluluklar her pazar gecesi (pazartesi 00.00 çalıştırması) taranır.
# GitHub'ın zamanlayıcısı gecikebildiği için pazartesi sabah 06.00'ya kadar başlayan çalıştırma da pazar gecesi sayılır.
# O gece bir sebeple atlanırsa 8 gün dolunca ilk gece telafi edilir.
TELAFI_SURE = timedelta(days=8)


def oku(yol, varsayilan):
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else varsayilan


def yaz(yol, veri):
    yol.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")


def kullanici_adi(url):
    parca = [p for p in urlparse(url or "").path.split("/") if p]
    return parca[0].lower() if parca else ""


def son_gonderi_gunleri(gonderiler):
    """{topluluk: 'YYYY-MM-DD'}: kayıtlı son gönderi günleri + eldeki gönderilerden en yenisi."""
    son = oku(VERI / "son_gonderi.json", {})
    for g in gonderiler.values():
        gun = datetime.fromtimestamp(g["zaman"], TR).strftime("%Y-%m-%d")
        if gun > son.get(g["hesap"], ""):
            son[g["hesap"]] = gun
    return son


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
    taranan = 0
    if "--cekme" not in arg:
        def baslangic(anahtar, varsayilan):
            return datetime.fromisoformat(durum[anahtar]) if durum.get(anahtar) else varsayilan
        en_yeni = datetime.fromtimestamp(max(g["zaman"] for g in gonderiler.values()), TR) if gonderiler else simdi - timedelta(days=21)
        son = baslangic("son_tarama", en_yeni)
        son_tam = baslangic("son_tam_tarama", son)
        damga = lambda t: (t - PAY).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # Aktif: son 3 ayda en az bir gönderisi olan topluluk. Diğerleri sessiz.
        # veri/son_gonderi.json her topluluğun bilinen son gönderi gününü tutar (her taramada güncellenir).
        son_gonderi = son_gonderi_gunleri(gonderiler)
        sinir = (simdi - AKTIF_SURE).strftime("%Y-%m-%d")
        aktif = [h for h in takip if son_gonderi.get(h, "") >= sinir]
        sessiz = [h for h in takip if h not in aktif]
        pazar_gecesi = (simdi - timedelta(hours=6)).weekday() == 6
        haftalik = (pazar_gecesi and simdi - son_tam >= timedelta(days=1)) or simdi - son_tam >= TELAFI_SURE
        gun = simdi.date()
        sonraki_pazar = gun + timedelta(days=(6 - gun.weekday()) % 7 or 7)
        # (profiller, şu andan yeni) çiftleri: her gece aktifler, haftada bir sessizler de
        gruplar = [(aktif, damga(son))] + ([(sessiz, damga(son_tam))] if haftalik and sessiz else [])
        print(f"{len(aktif)} aktif topluluk" + (f" + {len(sessiz)} sessiz topluluk (haftalık tarama)" if haftalik else
              f" taranıyor; {len(sessiz)} sessiz topluluğa {sonraki_pazar.strftime('%d.%m')} pazar gecesi bakılacak"), flush=True)

        if "--ornek" in arg:
            ogeler = json.loads(Path(arg[arg.index("--ornek") + 1]).read_text(encoding="utf-8"))
            print(f"Örnek dosyadan {len(ogeler)} kayıt okundu (Apify çağrılmadı).")
        else:
            from cek_apify import yeni_gonderiler
            ogeler = []
            for profiller, esik in gruplar:
                if profiller:
                    print(f"  {len(profiller)} profil, {esik} sonrası isteniyor…", flush=True)
                    ogeler += yeni_gonderiler(profiller, esik)
        taranan = sum(len(p) for p, _ in gruplar)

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
        yaz(VERI / "son_gonderi.json", dict(sorted(son_gonderi_gunleri(gonderiler).items())))
        yaz(VERI / "son_tarama.json", {"tarih": simdi.strftime("%Y-%m-%d"), "profil": taranan, "kodlar": yeni_kodlar})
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
        if haftalik:
            durum["son_tam_tarama"] = durum["son_tarama"]
        yaz(VERI / "durum.json", durum)
    print(f"Site hazır: {SITE / 'index.html'}")


if __name__ == "__main__":
    sys.path.insert(0, str(KOK))
    main()
