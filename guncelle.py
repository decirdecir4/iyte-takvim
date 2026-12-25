#!/usr/bin/env python3
"""Sistemin tamamı tek komut: yeni gönderileri çek → etkinlikleri kuralla ayıkla → siteyi oluştur.

Hiçbir yapay zekâ modeli kullanılmaz. Her gece GitHub Actions bunu çalıştırır.

    python3 guncelle.py                      # APIFY_TOKEN ile gerçek tarama
    python3 guncelle.py --ornek dosya.json   # Apify yerine kayıtlı bir Apify çıktısıyla dene (ücretsiz)
    python3 guncelle.py --cekme              # çekmeden, eldeki veriyle bütün siteyi yeniden oluştur

Adımlar:
 1. veri/durum.json'daki son tarama zamanını oku (ilk seferde eldeki en yeni gönderiden bulunur).
 2. Apify'dan yalnızca o andan (3 saat payla) sonraki gönderileri iste.  →  "D yöntemi"
    Son 3 ayda paylaşım yapmamış topluluklara her gece değil, haftada bir bakılır.
 3. Daha önce görülmemiş gönderileri veri/gonderiler.json'a ekle (aynı kodlu gönderi tekrar eklenmez).
 4. ayristir.py: açıklamalardan tarih/saat/yer çıkar; etkinlik olmayanlar kenarda kalır.
 5. takvim_olustur.py: ana sayfayı ve her üniversitenin sayfasını site/ içine yaz.
Bu dosya yalnızca İYTE'yi tarar; öteki üniversiteleri cek_diger.py okur.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

KOK = Path(__file__).resolve().parent
VERI = KOK / "veri"
TR = timezone(timedelta(hours=3))
PAY = timedelta(hours=3)  # geç görünen gönderiler için küçük güvenlik payı
# Apify, yeni gönderisi olmasa da taranan her profil için ücret alır (~0,0017 $).
# Bu yüzden son 3 ayda paylaşım yapmamış topluluklara her gece değil, haftada bir bakılır.
AKTIF_SURE = timedelta(days=90)
# Sessiz topluluklar her pazar gecesi (pazartesi 00.17 çalıştırması) taranır.
# GitHub'ın zamanlayıcısı gecikebildiği için pazartesi öğlen 12.00'ye kadar başlayan çalıştırma da pazar gecesi sayılır.
# O gece bir sebeple atlanırsa 8 gün dolunca ilk gece telafi edilir.
TELAFI_SURE = timedelta(days=8)
PAZAR_PAYI = timedelta(hours=12)
# Haftalık listeden günlüğe çıkmak için art arda kaç pazar gecesi yeni gönderi görülmeli
GEREKEN_SERI = 3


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


def haftalik_mi(simdi, son_tam):
    """Bu çalıştırmada sessiz topluluklara da bakılsın mı? (pazar gecesi ya da telafi)"""
    pazar_gecesi = (simdi - PAZAR_PAYI).weekday() == 6
    return (pazar_gecesi and simdi - son_tam >= timedelta(days=1)) or simdi - son_tam >= TELAFI_SURE


def seviyeleri_yukle(takip, son_gonderi, sinir):
    """veri/seviye.json: {"gunluk": [...], "haftalik": {topluluk: seri}}.
    Günlük listedeki topluluk 3 aydır paylaşım yapmadıysa haftalığa düşer.
    Haftalıktaki topluluk ise yalnızca seri_guncelle ile (art arda 3 hafta) günlüğe çıkar."""
    kayit = oku(VERI / "seviye.json", None)
    gunluk, haftalik = (set(kayit["gunluk"]), dict(kayit["haftalik"])) if kayit else (set(), {})
    dusenler = []
    for h in takip:
        if h not in gunluk and h not in haftalik:  # yeni eklenen ya da ilk kurulum
            if son_gonderi.get(h, "") >= sinir:
                gunluk.add(h)
            else:
                haftalik[h] = 0
        elif h in gunluk and son_gonderi.get(h, "") < sinir:
            gunluk.discard(h)
            haftalik[h] = 0
            dusenler.append(h)
    takip = set(takip)
    return {"gunluk": sorted(gunluk & takip),
            "haftalik": {h: n for h, n in sorted(haftalik.items()) if h in takip}}, dusenler


def seri_guncelle(seviye, icerikli):
    """Haftalık tarama sonrası: o hafta gönderi gelen topluluğun serisi 1 artar, gelmeyeninki sıfırlanır.
    Seri GEREKEN_SERI'ye ulaşınca topluluk günlüğe çıkar. Çıkanların listesini döndürür."""
    cikanlar = []
    for h in list(seviye["haftalik"]):
        seri = seviye["haftalik"][h] + 1 if h in icerikli else 0
        if seri >= GEREKEN_SERI:
            del seviye["haftalik"][h]
            seviye["gunluk"].append(h)
            cikanlar.append(h)
        else:
            seviye["haftalik"][h] = seri
    seviye["gunluk"].sort()
    return cikanlar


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


def site_kur():
    """Eldeki veriyle bütün üniversitelerin etkinliklerini ayıklar, türleri doldurur ve siteyi yazar."""
    import ayristir
    import llm_tur
    import takvim_olustur
    from universiteler import dizin
    etk, havuz = [], {}
    for u in takvim_olustur.hazir_universiteler():
        d = dizin(u["slug"])
        ayristir.main(d)
        etk += oku(d / "etkinlikler.json", {})["etkinlikler"]
        havuz.update(oku(d / "gonderiler.json", {})["gonderiler"])
    # Gemini: yeni etkinliklere tür ve temiz başlık (çalışmazsa takvim yine oluşur).
    # Gecelik istek hakkı yetmezse önce yaklaşan etkinlikler dolsun diye onlar başa alınır.
    bugun = datetime.now(TR).strftime("%Y-%m-%d")
    etk.sort(key=lambda e: (e["tarih"] < bugun, e["tarih"]))
    print(llm_tur.zenginlestir(etk, havuz)[1], flush=True)
    takvim_olustur.main()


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
        seviye, dusenler = seviyeleri_yukle(takip, son_gonderi, sinir)
        aktif, sessiz = seviye["gunluk"], list(seviye["haftalik"])
        if dusenler:
            print(f"3 aydır paylaşım yok, haftalığa düştü: {', '.join(dusenler)}")
        haftalik = haftalik_mi(simdi, son_tam)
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
        icerikli = set()  # bu taramada yeni gönderisi gelen topluluklar
        for oge in ogeler:
            g = donustur(oge, set(takip), adlar)
            if not g:
                continue
            kaynak = kullanici_adi(oge.get("inputUrl"))
            if g["zaman"] >= (son_tam - PAY).timestamp():
                icerikli.update({kaynak, g["hesap"]} & set(takip))
            if g["kod"] not in gonderiler:
                gonderiler[g["kod"]] = g
                yeni_kodlar.append(g["kod"])
            elif gonderiler[g["kod"]]["aciklama"] != g["aciklama"] and g["aciklama"]:
                gonderiler[g["kod"]]["aciklama"] = g["aciklama"]  # açıklama düzenlenmişse güncelle
                degisen += 1
        havuz["hesaplar"] = {h: adlar.get(h, {}).get("ad", h) for h in takip}
        yaz(VERI / "gonderiler.json", havuz)
        yaz(VERI / "son_gonderi.json", dict(sorted(son_gonderi_gunleri(gonderiler).items())))
        if haftalik:
            for h in seri_guncelle(seviye, icerikli):
                print(f"{h}: {GEREKEN_SERI} hafta üst üste paylaşım yaptı, artık her gece taranacak")
            seriler = {h: n for h, n in seviye["haftalik"].items() if n}
            if seriler:
                print("Günlüğe çıkma yolunda: " + ", ".join(f"{h} {n}/{GEREKEN_SERI}" for h, n in seriler.items()))
        yaz(VERI / "seviye.json", seviye)
        yaz(VERI / "son_tarama.json", {"tarih": simdi.strftime("%Y-%m-%d"), "profil": taranan, "kodlar": yeni_kodlar})
        print(f"{len(yeni_kodlar)} yeni gönderi eklendi, {degisen} açıklama güncellendi. Toplam {len(gonderiler)} gönderi.")

    site_kur()

    if "--cekme" not in arg:
        durum["son_tarama"] = simdi.isoformat(timespec="seconds")
        if haftalik:
            durum["son_tam_tarama"] = durum["son_tarama"]
        yaz(VERI / "durum.json", durum)


if __name__ == "__main__":
    sys.path.insert(0, str(KOK))
    main()
