"""İYTE dışındaki üniversitelerin gönderilerini Instagram'ın resmî API'siyle okur (ücretsiz, Apify kullanılmaz).

    python3 cek_diger.py        # INSTAGRAM_TOKEN gerekir; GEMINI_API_KEY varsa türler de doldurulur

 - Son 3 ayda paylaşım yapanlar her gece; sessizler ve okunamayanlar yalnızca pazar gecesi sorulur.
 - Meta saatte yaklaşık 200 isteğe izin verir. Sınıra yaklaşınca beklenir, süre dolarsa kalanlar ertesi gece okunur.
   API her hesabın en yeni 12 gönderisini verdiği için atlanan bir gece kayıp yaratmaz.
 - Meta erişimi engellerse (hesap onayı, geçersiz anahtar) ilk cevapta durulur, kalan üniversiteler sorulmaz.
 - Listeye eklenen yeni üniversiteler gecede en fazla YENI_UNI kadar katılır; sayfaları o tarama bitince açılır.
 - Yalnızca işletme/içerik üreticisi hesapları okunabilir; kişisel hesaplar durum.json'da "okunamayan" olarak durur.
Veri: veri/<slug>/gonderiler.json, durum.json, son_tarama.json
"""
import os
import sys
import time
from datetime import datetime, timedelta

import cek_instagram as ci
from guncelle import AKTIF_SURE, KOK, TR, haftalik_mi, oku, yaz
from universiteler import UNIVERSITELER, adlar, bilinen_son_gonderi, dizin, takip

ILK_PENCERE = timedelta(days=30)   # bundan eski gönderiler alınmaz
HATA = KOK / "diger_hata.txt"      # depoya girmez (.gitignore)
YENI_UNI = 2                        # hesap birden yüklenmesin diye bir gecede ilk kez taranacak üniversite sayısı
SURE = 4 * 3600                    # bütün üniversiteler için toplam bekleme sınırı (saniye)


class Engel(RuntimeError):
    """Meta erişimi kapattı: bu gece başka istek gönderilmez."""


def son_engel(simdi, yol=KOK / "veri" / "karsilastirma.json"):
    """Aynı gece biraz önce çalışan İYTE karşılaştırması engele takıldıysa engelin mesajı, yoksa None"""
    son = (oku(yol, []) or [{}])[-1]
    if son.get("engel") and simdi - datetime.fromisoformat(son["zaman"]) < timedelta(hours=1):
        return son["engel"]


def siradaki_hesaplar(hesaplar, durum, simdi):
    """(bu gece sorulacaklar, haftalık tarama mı)"""
    haftalik = not durum.get("son_tam_tarama") or haftalik_mi(simdi, datetime.fromisoformat(durum["son_tam_tarama"]))
    sinir = (simdi - AKTIF_SURE).strftime("%Y-%m-%d")
    okunamayan, son = set(durum.get("okunamayan", [])), durum["son_gonderi"]
    gunluk = [h for h in hesaplar if son.get(h, "") >= sinir and h not in okunamayan]
    kalan = [h for h in hesaplar if h not in set(gunluk)]
    # Geçen gece süre yetmediği için okunamayanlar öne alınır
    once = {h: i for i, h in enumerate(durum.get("yetismeyen", []))}
    sira = gunluk + kalan if haftalik else gunluk
    return sorted(sira, key=lambda h: once.get(h, len(once))), haftalik


def bu_gece(uniler):
    """Taranmış olanlar en uzun süredir bekleyenden başlar (süre yetmezse hep aynıları kalmasın), sonra sıradaki yeni üniversiteler."""
    son = {u["slug"]: oku(dizin(u["slug"]) / "durum.json", {}).get("son_tarama", "") for u in uniler}
    eski = sorted((u for u in uniler if son[u["slug"]]), key=lambda u: son[u["slug"]])
    return eski + [u for u in uniler if not son[u["slug"]]][:YENI_UNI]


def isle(slug, simdi, topla):
    """Bir üniversiteyi tarar ve kaydeder. topla: hesap listesi → ci.topla çıktısı (testte sahtesi verilir)."""
    d = dizin(slug)
    durum = oku(d / "durum.json", {})
    durum["son_gonderi"] = {**bilinen_son_gonderi(slug), **durum.get("son_gonderi", {})}
    hesaplar, ad = takip(slug), adlar(slug)
    sorulacak, haftalik = siradaki_hesaplar(hesaplar, durum, simdi)
    yeni_api, okunamayan, sorunlu, bilgi = topla(sorulacak)
    if not bilgi["okunan"] and bilgi.get("engel"):
        raise Engel(f"{slug}: {bilgi['engel']}")
    if not bilgi["okunan"]:
        raise RuntimeError(f"{slug}: hiçbir hesap okunamadı ({bilgi['yarida_kaldi'] or list(sorunlu.items())[:2]})")

    havuz = oku(d / "gonderiler.json", {"gonderiler": {}})
    gonderiler, yeni = havuz["gonderiler"], []
    en_eski = (simdi - ILK_PENCERE).timestamp()
    for kod, g in yeni_api.items():
        gun = datetime.fromtimestamp(g["zaman"], TR).strftime("%Y-%m-%d")
        durum["son_gonderi"][g["hesap"]] = max(gun, durum["son_gonderi"].get(g["hesap"], ""))
        if kod in gonderiler:
            if g["aciklama"]:
                gonderiler[kod]["aciklama"] = g["aciklama"]  # açıklama düzenlenmiş olabilir
        elif g["zaman"] >= en_eski:
            gonderiler[kod] = {**g, "hesap_adi": ad.get(g["hesap"], {}).get("ad", g["hesap"])}
            yeni.append(kod)
    havuz["hesaplar"] = {h: ad[h]["ad"] for h in hesaplar}

    yetismeyen = sorulacak[sorulacak.index(bilgi["kalan"][0]):] if bilgi.get("kalan") else []
    sorulan = set(sorulacak) - set(yetismeyen)
    durum["okunamayan"] = sorted((set(durum.get("okunamayan", [])) - sorulan) & set(hesaplar) | set(okunamayan))
    durum["yetismeyen"] = yetismeyen
    durum["son_tarama"] = simdi.isoformat(timespec="seconds")
    if haftalik and not yetismeyen:
        durum["son_tam_tarama"] = durum["son_tarama"]
    durum["son_gonderi"] = dict(sorted(durum["son_gonderi"].items()))
    yaz(d / "gonderiler.json", havuz)
    yaz(d / "durum.json", durum)
    yaz(d / "son_tarama.json", {"tarih": simdi.strftime("%Y-%m-%d"), "profil": bilgi["okunan"], "kodlar": yeni})
    print(f"{slug}: {len(sorulacak)} hesap soruldu, {bilgi['okunan']} okundu, {len(okunamayan)} okunamıyor, "
          f"{len(sorunlu)} sorunlu, {len(yetismeyen)} sonraki geceye kaldı; {len(yeni)} yeni gönderi", flush=True)
    for h, m in sorunlu.items():
        print(f"  {h}: {m}")
    if bilgi.get("engel"):  # okunabilenler yukarıda kaydedildi
        raise Engel(f"{slug}: {bilgi['engel']}")


def main():
    token = os.environ.get("INSTAGRAM_TOKEN", "").strip()
    if not token:
        sys.exit("INSTAGRAM_TOKEN yok.")
    bitis, hatalar = time.time() + SURE, []
    tek = os.environ.get("UNIVERSITE", "").strip()  # elle denemede yalnızca bu üniversite okunur
    if tek and tek not in {u["slug"] for u in UNIVERSITELER[1:]}:
        sys.exit(f"Bilinmeyen üniversite: {tek}")
    engel = son_engel(datetime.now(TR))
    if engel:
        hatalar.append(f"Meta erişimi engelledi, tarama yapılmadı: {engel}")
        print(hatalar[-1], flush=True)
    uniler = [u for u in UNIVERSITELER if u["slug"] != "iyte"]
    for u in [u for u in uniler if u["slug"] == tek] if tek else bu_gece(uniler):
        if engel:
            break
        if time.time() + ci.BEKLEME >= bitis:
            print(f"{u['slug']}: gecelik süre doldu, yarın önce bu okunacak", flush=True)
            continue
        try:
            isle(u["slug"], datetime.now(TR), lambda hs: ci.topla(hs, token, bitis=bitis))
        except Engel as h:
            engel = str(h)
            hatalar.append(f"Meta erişimi engelledi, tarama durduruldu: {engel}")
            print(hatalar[-1], flush=True)
        except RuntimeError as h:
            hatalar.append(str(h))
            print(h, flush=True)
    import guncelle
    guncelle.site_kur()
    # Başarılı olanlar kaydedildi ve yayımlanacak; bu dosya varsa iş akışı en sonda kırmızı olur ki GitHub haber versin
    HATA.write_text("\n".join(hatalar), encoding="utf-8") if hatalar else HATA.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
