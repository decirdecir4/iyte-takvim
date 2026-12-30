"""İYTE dışındaki üniversitelerin gönderilerini Instagram'ın resmî API'siyle okur (ücretsiz, Apify kullanılmaz).

    python3 cek_diger.py        # INSTAGRAM_TOKEN gerekir; GEMINI_API_KEY varsa türler de doldurulur

 - Günde iki tarama: günün ilk taraması (normalde gece) sırası gelen hesapların yaklaşık yarısını, sonraki kalanların hepsini okur.
   Bir üniversite bölünmez. Gündüz için üç yedek saat vardır (TARAMA=ogle); okunacak hesap kalmadıysa Instagram'a sorulmaz.
 - Son 2 haftada paylaşım yapanlar her gün, son 3 ayda yapanlar 3 günde bir, sessizler ve okunamayanlar haftada bir sorulur.
 - Meta saatte yaklaşık 200 isteğe izin verir. Sınıra yaklaşınca beklenir, süre dolarsa kalanlar sonraki taramada okunur.
   API her hesabın en yeni 12 gönderisini verdiği için atlanan bir gün kayıp yaratmaz.
 - Meta erişimi engellerse (hesap onayı, geçersiz anahtar) ilk cevapta durulur; o günün öğlen taraması da yapılmaz.
 - Yeni üniversiteler listedeki sırayla, günde en fazla YENI_HESAP hesap olacak kadar katılır; sayfaları o tarama bitince açılır.
 - Yalnızca işletme/içerik üreticisi hesapları okunabilir; kişisel hesaplar durum.json'da "okunamayan" olarak durur.
Veri: veri/<slug>/gonderiler.json, durum.json, son_tarama.json; engel olursa veri/engel.json
"""
import os
import sys
import time
import zlib
from datetime import date, datetime, timedelta

import cek_instagram as ci
from guncelle import AKTIF_SURE, KOK, TR, oku, yaz
from universiteler import UNIVERSITELER, adlar, bilinen_son_gonderi, dizin, takip

ILK_PENCERE = timedelta(days=30)   # bundan eski gönderiler alınmaz
HATA = KOK / "diger_hata.txt"      # depoya girmez (.gitignore)
ENGEL = KOK / "veri" / "engel.json"  # son Meta engeli; aynı günün öğlen taraması buna bakar
YENI_HESAP = 150                    # hesap birden yüklenmesin diye bir günde ilk kez taranacak hesap sayısı
SIK_SURE = timedelta(days=14)       # son 2 haftada paylaşım yapan hesap her gün sorulur
SEYREK_GUN, SESSIZ_GUN = 3, 7       # ötekiler kaç günde bir sorulur
SURE = 4 * 3600                    # bir taramanın toplam süre sınırı (saniye)


class Engel(RuntimeError):
    """Meta erişimi kapattı: bu gece başka istek gönderilmez."""


def son_engel(simdi, ogle=False):
    """Meta engeli biraz önce (öğlen taraması için: bugün) görüldüyse mesajı, yoksa None"""
    karsilastirma = (oku(KOK / "veri" / "karsilastirma.json", []) or [{}])[-1]  # aynı gece İYTE karşılaştırması
    for kayit in (karsilastirma, oku(ENGEL, {})):
        if kayit.get("engel"):
            zaman = datetime.fromisoformat(kayit["zaman"])
            if simdi - zaman < timedelta(hours=1) or ogle and zaman.date() == simdi.date():
                return kayit["engel"]


def durum_oku(slug):
    """durum.json; hesap başına son sorulma günü yoksa (eski kayıt) son taramalardan çıkarılır"""
    durum = oku(dizin(slug) / "durum.json", {})
    durum["son_gonderi"] = {**bilinen_son_gonderi(slug), **durum.get("son_gonderi", {})}
    if "son_sorulan" not in durum:
        gun, tam = durum.get("son_tarama", "")[:10], durum.pop("son_tam_tarama", "")[:10]
        sinir, atla = _gun_once(gun, AKTIF_SURE), set(durum.get("okunamayan", [])) | set(durum.pop("yetismeyen", []))
        sorulan = {h: gun if durum["son_gonderi"].get(h, "") >= sinir and h not in atla else tam for h in takip(slug)} if gun else {}
        durum["son_sorulan"] = {h: g for h, g in sorulan.items() if g}
    return durum


def _gun_once(gun, sure):
    return (date.fromisoformat(gun) - sure).isoformat() if gun else ""


def aralik(hesap, durum, bugun):
    """Bu hesap kaç günde bir sorulur?"""
    son = durum["son_gonderi"].get(hesap, "")
    if hesap in durum.get("okunamayan", []) or son < _gun_once(bugun, AKTIF_SURE):
        return SESSIZ_GUN
    return 1 if son >= _gun_once(bugun, SIK_SURE) else SEYREK_GUN


def siradaki_hesaplar(hesaplar, durum, simdi):
    """Bugün sorulması gerekip henüz sorulmamış hesaplar, en uzun süredir bekleyen önce"""
    bugun, sorulan = simdi.strftime("%Y-%m-%d"), durum["son_sorulan"]

    def sirasi_mi(h):
        if h not in sorulan:
            return True
        gecen = (date.fromisoformat(bugun) - date.fromisoformat(sorulan[h])).days
        n = aralik(h, durum, bugun)
        # Seyrek sorulanlar aynı güne yığılmasın: her hesabın sabit bir günü vardır (kaçarsa n gün dolunca yine sorulur)
        return gecen >= n or gecen >= 1 and (date.fromisoformat(bugun).toordinal() + zlib.crc32(h.encode())) % n == 0
    return sorted((h for h in hesaplar if sirasi_mi(h)), key=lambda h: sorulan.get(h, ""))


def plan(uniler, simdi):
    """[(slug, sorulacak hesaplar)]: en uzun süredir bekleyen üniversite önce, yeniler sonda. Günün ilk taraması toplamın yarısında durur."""
    bugun, eski, yeni, yeni_sayi = simdi.strftime("%Y-%m-%d"), [], [], 0
    bekleyen = []
    for u in uniler:
        durum = durum_oku(u["slug"])
        if durum.get("son_tarama"):
            eski.append((durum["son_tarama"], u["slug"], siradaki_hesaplar(takip(u["slug"]), durum, simdi)))
            if durum.get("ilk_tarama") == bugun:
                yeni_sayi += len(takip(u["slug"]))
        else:
            bekleyen.append((u["slug"], takip(u["slug"])))
    for slug, hesaplar in bekleyen:
        if yeni_sayi and yeni_sayi + len(hesaplar) > YENI_HESAP:
            break
        yeni_sayi += len(hesaplar)
        yeni.append((slug, hesaplar))
    hepsi = [(slug, hs) for _, slug, hs in sorted(eski, key=lambda x: x[0]) if hs] + yeni
    if any(son[:10] == bugun for son, _, _ in eski):  # bugün bir tarama yapılmış: kalanların hepsi
        return hepsi
    toplam, secilen, sayi = sum(len(hs) for _, hs in hepsi), [], 0
    for slug, hs in hepsi:
        if sayi >= toplam / 2:
            break
        secilen.append((slug, hs))
        sayi += len(hs)
    return secilen


def isle(slug, sorulacak, simdi, topla):
    """Bir üniversitenin verilen hesaplarını tarar ve kaydeder. topla: hesap listesi → ci.topla çıktısı (testte sahtesi verilir)."""
    d = dizin(slug)
    durum, bugun = durum_oku(slug), simdi.strftime("%Y-%m-%d")
    hesaplar, ad = takip(slug), adlar(slug)
    yeni_api, okunamayan, sorunlu, bilgi = topla(sorulacak)
    if not bilgi["okunan"] and bilgi.get("engel"):
        raise Engel(f"{slug}: {bilgi['engel']}")
    # Küçük grupta yalnızca okunamayan ya da tek tük sorunlu hesap olabilir; bu, tarama hatası değildir
    if not bilgi["okunan"] and (bilgi["yarida_kaldi"] or len(sorunlu) >= 5):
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
    sorulan = set(sorulacak) - set(yetismeyen) - set(sorunlu)  # geçici hata verenler sonraki taramada yeniden sorulur
    durum["okunamayan"] = sorted((set(durum.get("okunamayan", [])) - sorulan) & set(hesaplar) | set(okunamayan))
    durum["son_sorulan"] = {h: bugun if h in sorulan else g for h in hesaplar if (g := durum["son_sorulan"].get(h, "")) or h in sorulan}
    durum.setdefault("ilk_tarama", durum["son_tarama"][:10] if durum.get("son_tarama") else bugun)
    durum["son_tarama"] = simdi.isoformat(timespec="seconds")
    durum["son_gonderi"] = dict(sorted(durum["son_gonderi"].items()))
    yaz(d / "gonderiler.json", havuz)
    yaz(d / "durum.json", durum)
    onceki = oku(d / "son_tarama.json", {})
    if onceki.get("tarih") != bugun:  # aynı gün ikinci kez okunduysa sayılar toplanır
        onceki = {"profil": 0, "kodlar": []}
    yaz(d / "son_tarama.json", {"tarih": bugun, "profil": onceki["profil"] + bilgi["okunan"], "kodlar": onceki["kodlar"] + yeni})
    print(f"{slug}: {len(sorulacak)} hesap soruldu, {bilgi['okunan']} okundu, {len(okunamayan)} okunamıyor, "
          f"{len(sorunlu)} sorunlu, {len(yetismeyen)} sonraki taramaya kaldı; {len(yeni)} yeni gönderi", flush=True)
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
    ogle = os.environ.get("TARAMA", "").strip() == "ogle"
    simdi = datetime.now(TR)
    engel = son_engel(simdi, ogle)
    if engel:
        mesaj = f"Meta erişimi engelledi, tarama yapılmadı: {engel}"
        print(mesaj, flush=True)
        if not ogle:  # gece zaten haber verildi, öğlen ikinci kez hata sayılmaz
            hatalar.append(mesaj)
    uniler = [u for u in UNIVERSITELER if u["slug"] != "iyte"]
    # Elle denemede o üniversitenin bütün hesapları okunur
    is_listesi = [] if engel else [(tek, takip(tek))] if tek else plan(uniler, simdi)
    print("Bu tarama:", ", ".join(f"{slug} {len(hs)}" for slug, hs in is_listesi) or "sırası gelen hesap yok", flush=True)
    for slug, hs in is_listesi:
        if time.time() + ci.BEKLEME >= bitis:
            print(f"{slug}: süre doldu, sonraki taramada önce bu okunacak", flush=True)
            continue
        try:
            isle(slug, hs, datetime.now(TR), lambda hs: ci.topla(hs, token, bitis=bitis))
        except Engel as h:
            yaz(ENGEL, {"zaman": datetime.now(TR).isoformat(timespec="seconds"), "engel": str(h)})
            hatalar.append(f"Meta erişimi engelledi, tarama durduruldu: {h}")
            print(hatalar[-1], flush=True)
            break
        except RuntimeError as h:
            hatalar.append(str(h))
            print(h, flush=True)
    import guncelle
    guncelle.site_kur()
    # Başarılı olanlar kaydedildi ve yayımlanacak; bu dosya varsa iş akışı en sonda kırmızı olur ki GitHub haber versin
    HATA.write_text("\n".join(hatalar), encoding="utf-8") if hatalar else HATA.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
