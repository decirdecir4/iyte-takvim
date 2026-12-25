"""Aynı etkinliğe ait gönderileri tek etkinlikte toplar.

Topluluklar bir etkinlik için günlerce hatırlatma paylaşıyor; hatırlatmalarda saat ya da yer çoğu zaman yazmıyor.
Aynı gün için iki gönderi şu durumlarda aynı etkinlik sayılır:
  1. Aynı topluluk, aynı saat.
  2. Aynı topluluk, en az birinde saat yok ve ayırt edici bir ortak sözcük ("ChEristmas") ya da aynı tür var.
     Yerler çelişiyorsa ortak sözcük şarttır.
  3. Farklı topluluk: saat ve yer aynı, başlıklarda ayırt edici ortak sözcük var (ortak etkinlik).
Saatleri farklı olanlar hiç birleştirilmez: aynı günkü iki film ya da iki oturum gerçekten iki etkinliktir.
"""
import re

DUZ = str.maketrans("çğıöşüâîû", "cgiosuaiu")
KELIME = re.compile(r"[^\W_]+")
# Hemen her duyuruda geçen, iki etkinliği ayırt etmeyen sözcükler (ilk 5 harfleri)
GENEL = {w[:5] for w in """etkinlik etkinligi topluluk toplulugu kulup kulubu iyte iztech dokuz eylul ekonomi izmir yilbasi yeni gece gecesi parti partisi night event
 bekliyoruz bekleriz hepinizi herkesi herkes sizleri sizlerle davetlisiniz bulusuyoruz birlikte beraber bugun yarin aksam haftaya saat gunu tarih
 pazartesi sali carsamba persembe cuma cumartesi pazar ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik
 basvuru basvurular basvurulari kayit kayitlar son devam ediyor basladi basliyor hazir hazirlik icin olan olarak ile var bizim bizimle
 ogrenci universite universitesi muhendisligi muhendislik bolumu bolum the and with for you our join today tomorrow program programi
 kadar daha cok guzel keyifli ruhu ruhunu yilin ilk ucretsiz odullu odul oduller bilet biletler biletli""".split()}
TURSUZ = {None, "Diğer", "Başvuru & İlan"}  # bu türlerin aynı olması tek başına kanıt değildir


def duz(s):
    return (s or "").replace("I", "ı").replace("İ", "i").lower().translate(DUZ)


def kokler(metin, hesap="", en_az=3):
    """Ayırt edici sözcüklerin ilk 5 harfi (Türkçe ekler düşsün diye: kermesimiz ~ kermesi)."""
    h = duz(hesap)
    return {k[:5] for k in KELIME.findall(duz(metin))
            if len(k) >= en_az and not k.isdigit() and k[:5] not in GENEL and k not in h and h.split(".")[0] not in k}


def _hesap_metni(e):
    return " ".join([e["hesap"], e.get("hesap_adi") or "", *e.get("kisa", [])])


def ortak_sozcuk(a, b, sadece_baslik=False):
    ha, hb = _hesap_metni(a), _hesap_metni(b)
    ba = kokler(a["baslik"] + " " + a.get("kural_baslik", ""), ha)
    bb = kokler(b["baslik"] + " " + b.get("kural_baslik", ""), hb)
    ortak = ba & bb
    if not sadece_baslik:  # birinin başlığındaki sözcük ötekinin açıklamasında geçiyorsa da sayılır
        uzun = lambda s: {k for k in s if len(k) == 5}
        ortak |= uzun(ba) & kokler(b["aciklama"], hb, 5) | uzun(bb) & kokler(a["aciklama"], ha, 5)
    return ortak


def yer_uyumu(a, b):
    """1: aynı yer, 0: bilinmiyor, -1: çelişiyor ("Rite" ile "Rite Cafe" aynıdır)."""
    ka, kb = (set(KELIME.findall(duz(e.get("yer")))) for e in (a, b))
    if not ka or not kb:
        return 0
    return 1 if ka <= kb or kb <= ka else -1


def puan(a, b):
    """Aynı topluluğun aynı günkü iki kaydı ne kadar aynı etkinliğe benziyor? 0: farklı."""
    ortak = len(ortak_sozcuk(a, b))
    ayni_tur = a.get("etkinlik_turu") == b.get("etkinlik_turu") and a.get("etkinlik_turu") not in TURSUZ
    yer = yer_uyumu(a, b)
    if not ortak and (not ayni_tur or yer < 0):
        return 0
    return 2 * ortak + ayni_tur + (yer > 0)


def _toparla(grup):
    """Gruptan tek kayıt üretir: en dolu (saat, yer), eşitse en yeni gönderi ana kayıttır; eksikler ötekilerden tamamlanır."""
    sira = sorted(grup, key=lambda e: (bool(e.get("saat")), bool(e.get("yer")), e["gonderi_tarihi"], e["id"]), reverse=True)
    ana = dict(sira[0])
    for e in sira[1:]:
        ana["yer"] = ana.get("yer") or e.get("yer")
        if e.get("saat") == ana.get("saat"):
            ana["bitis"] = ana.get("bitis") or e.get("bitis")
        if not ana.get("etkinlik_turu") and e.get("etkinlik_turu"):
            ana["etkinlik_turu"], ana["baslik"] = e["etkinlik_turu"], e["baslik"]
    if len(sira) > 1:
        ana["eklenme"] = min(e["eklenme"] for e in sira if e.get("eklenme")) if any(e.get("eklenme") for e in sira) else None
        ana["gonderiler"] = [{k: e.get(k) for k in ("hesap_adi", "baglanti", "gonderi_tarihi", "aciklama")}
                             for e in sorted(sira, key=lambda e: e["gonderi_tarihi"], reverse=True)]
        adlar = {}
        for e in sira:
            adlar.setdefault(e["hesap"], e)
        if len(adlar) > 1:
            ana["hesaplar"] = list(adlar)
            ana["hesap_adi"] = " & ".join(dict.fromkeys(e.get("hesap_adi") or h for h, e in adlar.items()))
            ana["kisa"] = [k for e in adlar.values() for k in e.get("kisa", [])]
    return ana


def birlestir(etkinlikler):
    kovalar = {}
    for e in etkinlikler:
        kovalar.setdefault((e["hesap"], e["tarih"], e["tur"]), []).append(e)
    gruplar = []
    for kova in kovalar.values():
        yerel = {}
        for e in kova:
            if e.get("saat"):
                yerel.setdefault(e["saat"], []).append(e)
        yerel = list(yerel.values())
        for e in (e for e in kova if not e.get("saat")):
            puanlar = [max(puan(e, x) for x in g) for g in yerel]
            en = max(puanlar, default=0)
            if en:
                yerel[puanlar.index(en)].append(e)
            else:
                yerel.append([e])
        gruplar += yerel
    # Farklı toplulukların ortak etkinliği
    sonuc = []
    for g in gruplar:
        for h in sonuc:
            if any(a["hesap"] != b["hesap"] and a["tarih"] == b["tarih"] and a["tur"] == b["tur"] and a.get("saat")
                   and a["saat"] == b.get("saat") and yer_uyumu(a, b) > 0 and ortak_sozcuk(a, b, True) for a in g for b in h):
                h += g
                break
        else:
            sonuc.append(list(g))
    return sorted((_toparla(g) for g in sonuc), key=lambda e: (e["tarih"], e.get("saat") or "99"))
