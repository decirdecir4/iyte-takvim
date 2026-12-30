import re, sys, json
from datetime import datetime, timezone, timedelta
from pathlib import Path; sys.path.insert(0, str(Path(__file__).parent))
from ayristir import ayristir
TR = timezone(timedelta(hours=3))
post = datetime(2026, 12, 15, 12, tzinfo=TR).timestamp()  # Salı
cases = [
 ("Kış Konseri 🎶\n📅 25 Aralık Perşembe\n⏰ 19.30\n📍 Kültür Merkezi\nHerkesi bekliyoruz!", ("2026-12-25","19:30","Kültür Merkezi")),
 ("Python Workshop\nTarih: 05.01.2027\nSaat: 14:00-17:00\nYer: Bilgisayar Müh. B1", ("2027-01-05","14:00","Bilgisayar Müh. B1")),
 ("Join us on January 10th at 18:00 for our Hackathon kickoff!\nLocation: IZTECH Library", ("2027-01-10","18:00","IZTECH Library")),
 ("Film gösterimimiz yarın saat 20.00'de Sinema Salonunda!", ("2026-12-16","20:00","Sinema Salonu")),
 ("Bu Cuma satranç turnuvası var ♟️ saat 15:00", ("2026-12-18","15:00",None)),
 ("Yeni dönem kayıtlarımız başladı! Son başvuru 2 Ocak'ta.", ("2027-01-02",None,None)),
 ("Dün harika bir etkinlik oldu, katılan herkese teşekkürler! 📸", None),
 ("Atatürk'ü 10 Kasım 1938'de kaybettik. Saygıyla anıyoruz.", None),
 ("10 markanın katıldığı tanıtım günleri", None),
 ("📅 27/12 🕒 13.00 Yılbaşı kermesi, Mühendislik Fakültesi önü", ("2026-12-27","13:00",None)),
 ("Film gecesi\nCars 2 - 23 Aralık 19.00", ("2026-12-23","19:00",None)),
 ("İstanbul gezisi\n22 Aralık'ta etkinlik\n10:00-15:00\n📍 Kadıköy (21 Aralık gece 01:00 çıkış)", ("2026-12-22","10:00","Kadıköy (21 Aralık gece 01:00 çıkış)")),
 ("Kermesimiz 20 Aralık'ta kütüphane bahçesinde! Akşama kadar orada olacağız", ("2026-12-20",None,None)),
 ("Seçmelerimiz 3-4 Ocak tarihlerinde, saat 18.00'de Amfi 2'de!", ("2027-01-03","18:00",None)),
]
ok=0
for i,(cap,exp) in enumerate(cases):
    r = ayristir({"kod":f"T{i}","hesap":"deneme","hesap_adi":"Deneme","zaman":post,"aciklama":cap,"baglanti":""})
    got = (r[0]["tarih"], r[0]["saat"], r[0]["yer"]) if r else None
    good = got==exp and (not r or "Akşama kadar" not in cap or r[0]["tur"] == "etkinlik")
    ok+=good
    print("✓" if good else "✗", got, "" if good else f"beklenen {exp}", "| n=",len(r), "|", r[0]["baslik"] if r else "", r[0]["tur"] if r else "")
# "23 Aralık 19.00" içindeki "Aralık 19" ayrıca 19 Aralık sayılmamalı
r = ayristir({"kod":"TX","hesap":"deneme","hesap_adi":"Deneme","zaman":post,"aciklama":"Film gecesi\nCars 2 - 23 Aralık 19.00","baglanti":""})
tek = len(r)==1; ok+=tek
print("✓" if tek else "✗", "Aralık 19.00 tek etkinlik:", [x["tarih"] for x in r])
toplam = len(cases) + 1

# Telefon numaraları sitede gizlenir, saat/tarih/sayılar korunur
from takvim_olustur import telefon_gizle
for metin, beklenen in [("Bilgi: 0532 123 45 67", "Bilgi: [telefon gizlendi]"), ("+90 532 123 4567", "[telefon gizlendi]"),
                        ("Saat 18.00-20.00, 12 Aralık 2026", "Saat 18.00-20.00, 12 Aralık 2026")]:
    iyi = telefon_gizle(metin) == beklenen; ok += iyi; toplam += 1
    print("✓" if iyi else "✗", "telefon:", repr(telefon_gizle(metin)))

# Apify kaydı → gönderi dönüşümü (ortak gönderi sahibine yazılır)
from guncelle import donustur
oge = {"shortCode": "ABC", "caption": "📅 24 Aralık ⏰ 20.00", "timestamp": "2026-12-20T15:42:51.000Z",
       "ownerUsername": "iztechmun", "inputUrl": "https://www.instagram.com/iytemunazara/", "url": "https://www.instagram.com/p/ABC/"}
g = donustur(oge, {"iztechmun", "iytemunazara"}, {})
iyi = g and g["hesap"] == "iztechmun" and g["kod"] == "ABC" and g["zaman"] == 1797781371; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "apify dönüşümü:", g and (g["hesap"], g["zaman"]))
iyi = donustur({"error": "not_found", "inputUrl": "x"}, set(), {}) is None; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "hatalı Apify kaydı atlanır")

# Haftalıktan günlüğe çıkış: art arda 3 hafta paylaşım şart, bir hafta boş geçerse seri sıfırlanır
from guncelle import seri_guncelle
sv = {"gunluk": [], "haftalik": {"a": 0, "b": 0}}
haftalar = [{"a", "b"}, {"a", "b"}, {"a"}, {"a", "b"}]  # b 3. hafta paylaşmıyor
cikis = [seri_guncelle(sv, h) for h in haftalar]
iyi = cikis == [[], [], ["a"], []] and sv == {"gunluk": ["a"], "haftalik": {"b": 1}}; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "3 hafta seri kuralı:", cikis, sv)

# Gemini tür/başlık katmanı: tür düzeltme, önbellek, anahtarsız ve hatalı durumlar takvimi durdurmaz
import llm_tur, tempfile, urllib.error, io
iyi = (llm_tur.tur_duzelt("Kermes") == "Kermes & Stant" and llm_tur.tur_duzelt("Quiz & Eğlence Gecesi") == "Eğlence Gecesi"
       and llm_tur.tur_duzelt("Kostüm Partisi") == "Parti" and llm_tur.tur_duzelt("Film Gösterimi") == "Film Gösterimi"
       and llm_tur.tur_duzelt("uzay gemisi") == "Diğer" and len(set(llm_tur.TUR_RENK.values())) == len(llm_tur.TURLER)); ok += iyi; toplam += 1
print("✓" if iyi else "✗", "tür düzeltme")
llm_tur.ONBELLEK = Path(tempfile.mkdtemp()) / "llm_tur.json"
gon = {"ABC": {"kod": "ABC", "hesap": "h", "zaman": 1797781371, "aciklama": "Film gecesi 24 Aralık 20.00 · 0532 123 45 67"}}
etk_ = [{"id": "ABC-2026-12-24", "tarih": "2026-12-24", "saat": "20:00", "tur": "etkinlik"}]
giden = []
def sahte(model, metin, anahtar):
    giden.append(metin)
    return {"sonuclar": [{"id": "ABC-2026-12-24", "tur": "Film", "baslik": "  Yılbaşı Film Gecesi "}, {"id": "uydurma", "tur": "Diğer", "baslik": "x"}]}
n1, _ = llm_tur.zenginlestir(etk_, gon, anahtar="x", bekle=lambda s: None, sor_=sahte)
n2, m2 = llm_tur.zenginlestir(etk_, gon, anahtar="x", bekle=lambda s: None, sor_=sahte)  # önbellekten
kayit = json.loads(llm_tur.ONBELLEK.read_text())
iyi = (n1 == 1 and n2 == 0 and len(giden) == 1 and "0532" not in giden[0] and "uydurma" not in kayit
       and kayit["ABC-2026-12-24"]["tur"] == "Film Gösterimi" and kayit["ABC-2026-12-24"]["baslik"] == "Yılbaşı Film Gecesi"); ok += iyi; toplam += 1
print("✓" if iyi else "✗", "Gemini önbelleği, telefon gizleme, uydurma id reddi:", kayit)
llm_tur.ONBELLEK = Path(tempfile.mkdtemp()) / "llm_tur.json"
def bozuk(model, metin, anahtar):
    raise urllib.error.HTTPError("u", 503, "yoğun", {}, io.BytesIO(b""))
n3, m3 = llm_tur.zenginlestir(etk_, gon, anahtar="x", bekle=lambda s: None, sor_=bozuk)
n4, m4 = llm_tur.zenginlestir(etk_, gon, anahtar="", bekle=lambda s: None, sor_=bozuk)
iyi = n3 == 0 and "sonraki geceye" in m3 and n4 == 0 and "GEMINI_API_KEY yok" in m4; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "Gemini çalışmazsa sessizce atlanır:", m3, "|", m4)

# Gemini'nin Türkçe harfleri düşürdüğü başlıklar onarılır, yazım hatalı olan reddedilir
sz = llm_tur.sozluk_kur(["Girişimcilik ve tanıtım standı, Game Night, SolidWorks ile film"])
bk = {"SolidWorks Egitimi": "SolidWorks Eğitimi", "Cars 1 Gosterimi": None, "Game Night": "Game Night", "Film Gösterimi": "Film Gösterimi",
      "Tanitim Stadi": None, "IYTE Film Gosterimi": "İYTE Film Gösterimi"}  # "Cars" bu küçük sözlükte yok
cikan = {b: llm_tur.baslik_onar(b, sz) for b in bk}
iyi = cikan == bk; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "başlık onarımı:", cikan)

# Haftalık tarama: pazar gecesi çalıştırması pazartesi 12.00'ye kadar gecikse de sayılır
from guncelle import haftalik_mi, TR as TR_
z = lambda t: datetime.fromisoformat(t).replace(tzinfo=TR_)
once_ = z("2026-12-21T18:01")
bekl = {"2026-12-23T00:17": False, "2026-12-27T05:30": False, "2026-12-28T00:17": True, "2026-12-28T05:33": True,
        "2026-12-28T11:30": True, "2026-12-28T12:30": False, "2026-12-29T18:30": True}  # sonuncusu 8 gün telafisi
cikan = {t: haftalik_mi(z(t), once_) for t in bekl}
iyi = cikan == bekl and not haftalik_mi(z("2026-12-28T11:30"), z("2026-12-28T00:17")); ok += iyi; toplam += 1  # aynı gece iki kez olmaz
print("✓" if iyi else "✗", "pazar gecesi sınırı:", cikan)

# Aynı etkinliğin hatırlatma gönderileri toplanır, gerçekten ayrı etkinlikler ayrı kalır
from tekrar import birlestir
def ek(kod, baslik, saat=None, yer=None, tur="Parti", hesap="iytedeneme", aciklama="", gonderi="2026-12-20", tarih="2026-12-24", cins="etkinlik"):
    return {"id": f"{kod}-{tarih}", "baslik": baslik, "saat": saat, "bitis": None, "yer": yer, "etkinlik_turu": tur, "hesap": hesap,
            "hesap_adi": hesap, "aciklama": aciklama or baslik, "gonderi_tarihi": gonderi, "tarih": tarih, "tur": cins, "eklenme": gonderi, "baglanti": kod}
durumlar = [
 ("üç hatırlatma tek etkinlik", 1, [ek("A", "ChEristmas programı", "15:00", "Kimya Binası", "Eğlence Gecesi"), ek("B", "ChEristmas etkinliği", gonderi="2026-12-21"), ek("C", "Bugün ChEristmas var!", gonderi="2026-12-24")]),
 ("aynı tür ve yer", 1, [ek("A", "A Night of New Energy", "20:00", "Bani Pub"), ek("B", "Ödüllü turnuvalar", None, "Bani Pub")]),
 ("saatleri farklı iki film", 2, [ek("A", "Cars 1", "17:00", tur="Film Gösterimi"), ek("B", "Cars 2", "19:00", tur="Film Gösterimi")]),
 ("aynı gün stant ve film", 2, [ek("A", "Kitap standı", tur="Kermes & Stant"), ek("B", "Tenzing gösterimi", "19:00", tur="Film Gösterimi")]),
 ("sadece genel sözcük ortak", 2, [ek("A", "Yılbaşı etkinliği", tur="Kermes & Stant"), ek("B", "Yılbaşı gecesi", "20:00")]),
 ("farklı günler", 2, [ek("A", "Cars", "19:00"), ek("B", "Cars", "19:00", tarih="2026-12-25")]),
 ("başvuru ile etkinlik ayrı", 2, [ek("A", "Roboleague"), ek("B", "Roboleague", cins="son-tarih")]),
 ("iki topluluğun ortak etkinliği", 1, [ek("A", "Game Night", "20:00", "D-7"), ek("B", "Game Night", "20:00", "D-7", hesap="baska")]),
 ("başka topluluk, başka yer", 2, [ek("A", "Game Night", "20:00", "D-7"), ek("B", "Game Night", "20:00", "Rite", hesap="baska")]),
]
for ad_, n_, l_ in durumlar:
    c = birlestir(l_); iyi = len(c) == n_ and len(birlestir(l_[::-1])) == n_; ok += iyi; toplam += 1
    print("✓" if iyi else "✗", "tekrar:", ad_, len(c))
c = birlestir(durumlar[0][2])[0]
iyi = c["id"].startswith("A") and c["saat"] == "15:00" and c["eklenme"] == "2026-12-20" and len(c["gonderiler"]) == 3; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "toplanan kayıt saatli gönderiyi esas alır, yeni sayılmaz")

# Aynı metinle birçok topluluğun duyurduğu program: üniversite içinde ve ana sayfada tek etkinlik
M_ = "Büyük hayaller cesur adımlar! Deneme Geleceğin Liderleri Programı başvuruları açıldı, üç yıllık rotasyonlu gelişim yolculuğuna adım atmak istersen son başvuru 14 Şubat, bağlantı profilde seni bekliyor hemen incele"
from tekrar import universiteler_arasi
ay_ = lambda kod, h, metin=M_, **k: {**ek(kod, "Liderlik Programı", hesap=h, aciklama=metin, cins="son-tarih", tur="Başvuru & İlan", **k)}
c = birlestir([ay_("A", "bir"), ay_("B", "iki", "Selam! " + M_), ay_("C", "uc"), ay_("D", "dort", "Liderlik programımıza başvurular açıldı, kulüp odamıza gel tanışalım ve birlikte planlayalım hepinizi heyecanla ve sevgiyle bekliyoruz arkadaşlar, görüşmek üzere")])
iyi = sorted(len(e.get("hesaplar", [1])) for e in c) == [1, 3] and any(e["hesap_adi"].endswith("& 2 topluluk daha") and len(e["gonderiler"]) == 3 for e in c); ok += iyi; toplam += 1
print("✓" if iyi else "✗", "aynı metinli duyurular birleşir, yalnızca başlığı benzeyen ayrı kalır:", [e["hesap_adi"] for e in c])
iyi = len(birlestir([ay_("A", "bir", saat="18:00"), ay_("B", "iki", saat="20:00")])) == 2 and len(birlestir([ay_("A", "bir", yer="Ankara"), ay_("B", "iki", yer="İzmir")])) == 2; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "aynı metin ama farklı saat ya da yer ayrı kalır")
c = universiteler_arasi([{**e, "uniler": [u]} for e, u in [(birlestir([ay_("A", "bir"), ay_("B", "iki")])[0], "iyte"), (ay_("C", "uc"), "deu")]])
iyi = len(c) == 1 and sorted(c[0]["uniler"]) == ["deu", "iyte"] and sorted(c[0]["hesaplar"]) == ["bir", "iki", "uc"] and len(c[0]["gonderiler"]) == 3 and len(c[0]["hesap_adlari"]) == 3; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "üniversiteler arası birleşme: üniversite, topluluk ve gönderiler korunur")

# Resmî Instagram API'si: kayıt çevirme ve Apify ile karşılaştırma
import cek_instagram as ci
g = ci.gonderi_cevir("iytex", {"permalink": "https://www.instagram.com/reel/AbC_-1/", "timestamp": "2026-12-24T16:30:36+0000", "caption": "Film"})
iyi = g and (g["kod"], g["zaman"]) == ("AbC_-1", 1798129836) and ci.gonderi_cevir("x", {"permalink": "https://www.instagram.com/p/A/"}) is None; ok += bool(iyi); toplam += 1
print("✓" if iyi else "✗", "resmî API dönüşümü:", g and (g["kod"], g["zaman"]))
simdi_ = z("2026-12-25T12:00"); t_ = lambda s: z(s).timestamp()
gg = lambda k, h, s, a="x", sahip=None: {"kod": k, "hesap": h, "zaman": t_(s), "aciklama": a, "baglanti": f"https://www.instagram.com/{sahip or h}/p/{k}/"}
api_ = [gg("1", "a", "2026-12-24T10:00", "Gel ali ile"), gg("2", "a", "2026-12-25T10:00"), gg("3", "a", "2026-12-23T10:00"), gg("9", "a", "2026-12-01T10:00")]
hav_ = [gg("1", "a", "2026-12-24T10:00", "Gel @ali ile"), gg("4", "kisisel", "2026-12-24T10:00"), gg("5", "a", "2026-12-24T10:00", sahip="yabanci"), gg("6", "a", "2026-12-24T10:00")]
k = ci.karsilastir({x["kod"]: x for x in api_}, {x["kod"]: x for x in hav_}, {"kisisel"}, {"a", "kisisel"}, t_("2026-12-25T04:00"), simdi_)
iyi = k == {"ikisinde_de": 1, "aciklamasi_farkli": [], "apify_kacirmis": ["a 3"], "apify_taramasindan_sonra": 1,
            "api_goremedi": {"hesap_okunamiyor": ["kisisel 4"], "ortak_gonderi": ["a 5"], "aciklanamayan": ["a 6"]}}; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "resmî API karşılaştırması:", k)

# Öteki üniversiteler: saatlik sınırda bekleyip kaldığı yerden sürer, süre biterse kalanı bildirir
import time
cagri, uyku = [], []
def sahte_iste(yol, sorgu, token):
    h = sorgu["fields"].split("(")[1].split(")")[0]; cagri.append(h)
    if h == "b" and cagri.count("b") == 1: raise ci.InstagramHatasi(4, "sınır")
    if h == "c": raise ci.InstagramHatasi(110, "yok")
    return {"business_discovery": {"media": {"data": [{"permalink": f"https://www.instagram.com/p/K{h}/", "timestamp": "2026-12-24T10:00:00+0000", "caption": "26 Aralık 18.00 film gecesi"}]}}}, 95 if h == "a" else 10
ci._iste, gercek_iste = sahte_iste, ci._iste
g_, okn, srn, blg = ci.topla(["a", "b", "c", "d"], "x", bitis=time.time() + 9999, uyu=uyku.append)
iyi = cagri == ["a", "b", "b", "c", "d"] and sorted(g_) == ["Ka", "Kb", "Kd"] and okn == ["c"] and not blg.get("kalan") and uyku.count(ci.BEKLEME) == 2; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "sınırda bekler, kaldığı yerden sürer:", cagri)
cagri.clear(); *_, blg = ci.topla(["a", "b"], "x", bitis=time.time() + 60, uyu=uyku.append)
iyi = blg["kalan"] == ["b"] and blg["okunan"] == 1; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "süre yetmezse kalanı bildirir:", blg)
ci._iste = gercek_iste

# Öteki üniversitelerin taranması: sık/seyrek/sessiz ayrımı, gece-öğlen bölüşümü, günlük yeni hesap sınırı
import cek_diger as cd
from datetime import timedelta
gecici = Path(tempfile.mkdtemp())
listeler = {"x": ["a", "b", "c", "d"]}
cd.dizin, cd.takip = (lambda s: gecici / s), (lambda s: listeler[s])
cd.adlar = lambda s: {h: {"ad": h.upper(), "kisa": []} for h in listeler[s]}
bilinen_ = {"a": "2026-12-20", "b": "2026-12-20", "c": "2025-01-01", "d": "2026-11-20"}  # sık, okunamayan, sessiz, seyrek
cd.bilinen_son_gonderi = lambda s: bilinen_ if s == "x" else {h: "2026-12-24" for h in listeler[s]}
def sahte_topla(hs):
    return ({"K1": gg("K1", "a", "2026-12-24T10:00"), "K2": gg("K2", "a", "2026-10-01T10:00")}, [h for h in hs if h == "b"], {}, {"okunan": len(hs), "yarida_kaldi": None})
(gecici / "x").mkdir(); sorulan_ = {}
for i_ in range(15):
    s_ = z("2026-12-25T02:00") + timedelta(days=i_)
    for ogle_ in (False, True):
        for slug_, hs_ in cd.plan([{"slug": "x"}], s_):
            cd.isle(slug_, hs_, s_, sahte_topla)
            for h in hs_: sorulan_.setdefault(h, []).append(i_)
ara_ = {h: {b_ - a_ for a_, b_ in zip(g[1:], g[2:])} for h, g in sorulan_.items()}  # ilk aralık sabit güne oturana kadar kısa olabilir
kayit = json.loads((gecici / "x" / "gonderiler.json").read_text(encoding="utf-8"))
iyi = all(g[0] == 0 for g in sorulan_.values()) and sorulan_["a"][:14] == list(range(14)) and ara_["b"] == ara_["c"] == {7} and ara_["d"] == {3} \
    and list(kayit["gonderiler"]) == ["K1"] and kayit["gonderiler"]["K1"]["hesap_adi"] == "A"; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "sık her gün, seyrek 3 günde, sessiz ve okunamayan haftada bir:", sorulan_)
# Eski durum.json (hesap başına gün yok): son taramalardan çıkarılır, kimse boşuna yeniden sorulmaz
(gecici / "x" / "durum.json").write_text(json.dumps({"son_tarama": "2026-12-29T07:00:00+03:00", "son_tam_tarama": "2026-12-27T13:00:00+03:00", "okunamayan": ["b"], "yetismeyen": ["d"]}), encoding="utf-8")
cik_ = cd.durum_oku("x")["son_sorulan"]
iyi = cik_ == {"a": "2026-12-29", "b": "2026-12-27", "c": "2026-12-27", "d": "2026-12-27"}; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "eski tarama kaydı çevrilir:", cik_)
s_ = z("2026-12-30T04:00")
for ad_, n_, t_z in (("a1", 40, "2026-12-29T05:00:00+03:00"), ("a2", 30, "2026-12-29T04:00:00+03:00"), ("a3", 30, "2026-12-29T06:00:00+03:00"), ("y1", 100, None), ("y2", 50, None), ("y3", 20, None)):
    listeler[ad_] = [f"{ad_}.{i}" for i in range(n_)]; (gecici / ad_).mkdir()
    if t_z: (gecici / ad_ / "durum.json").write_text(json.dumps({"son_tarama": t_z, "son_tam_tarama": t_z}), encoding="utf-8")
un_ = [{"slug": k} for k in ("a1", "a2", "a3", "y1", "y2", "y3")]
bos_topla = lambda hs: ({}, [], {}, {"okunan": len(hs), "yarida_kaldi": None})
turlar_ = []
for saat_ in (0, 9, 10, 24, 33):
    p_ = cd.plan(un_, s_ + timedelta(hours=saat_)); turlar_.append([(k, len(hs)) for k, hs in p_])
    for k, hs in p_: cd.isle(k, hs, s_ + timedelta(hours=saat_), bos_topla)
iyi = turlar_[:3] == [[("a2", 30), ("a1", 40), ("a3", 30), ("y1", 100)], [("y2", 50)], []] and sorted(turlar_[3] + turlar_[4]) == [("a1", 40), ("a2", 30), ("a3", 30), ("y1", 100), ("y2", 50), ("y3", 20)]; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "ilk tarama yarısı, ikincisi kalanı, üçüncüsü boş; günde en çok 150 yeni hesap:", turlar_)
cd.isle("a1", ["a1.0", "a1.1"], s_, lambda hs: ({}, ["a1.0"], {"a1.1": "geçici"}, {"okunan": 0, "yarida_kaldi": None}))
d_ = cd.durum_oku("a1"); iyi = d_["okunamayan"] == ["a1.0"] and d_["son_sorulan"]["a1.0"] == "2026-12-30"; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "yalnızca okunamayan hesap çıkan küçük grup hata sayılmaz")
akis_ = (Path(__file__).parent / ".github" / "workflows" / "gunluk.yml").read_text(encoding="utf-8")
iyi = akis_.count('cron: "17 21 * * *"') == 1 and akis_.count("- cron:") == 4 and akis_.count("github.event_name != 'schedule' || github.event.schedule == '17 21 * * *'") == 1 \
    and akis_.count("github.event_name == 'schedule' && github.event.schedule != '17 21 * * *'") == 2; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "gündüz saatleri iş akışında tutarlı (Apify gündüz çalışmaz)")

# Ana sayfa: üniversiteler birleşir, topluluk adında üniversite yazar
import takvim_olustur as to, universiteler as un
y_ = lambda slug, kod: {"site": {"slug": slug, "kisa": un.BY_SLUG[slug]["kisa"]}, "olusturulma": "2026-12-25", "bugun": "2026-12-25", "hesaplar": {kod: {"ad": "IEEE", "kisa": []}},
                        "etkinlikler": [{**ek(kod, "Film", hesap=kod), "hesap_adi": "IEEE"}], "tarama": {"tarih": "2026-12-25", "profil": 2, "yeni_gonderi": 1, "kenara": []}}
b_ = to.hepsini_birlestir([y_("iyte", "A"), y_("deu", "B")])
iyi = [e["hesap_adi"] for e in b_["etkinlikler"]] == ["IEEE · İYTE", "IEEE · DEÜ"] and b_["tarama"]["profil"] == 4 and [e["uniler"] for e in b_["etkinlikler"]] == [["iyte"], ["deu"]] and len(b_["hesaplar"]) == 2; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "ana sayfa birleşimi")
hs_ = [h for u in un.UNIVERSITELER for h in un.takip(u["slug"])]
iyi = len(hs_) == len(set(hs_)) and all(re.fullmatch(r"[a-z0-9._]+", h) for h in hs_) and all(h in un.adlar(u["slug"]) for u in un.UNIVERSITELER[1:] for h in un.takip(u["slug"])); ok += iyi; toplam += 1
print("✓" if iyi else "✗", "topluluk listeleri tutarlı:", len(hs_), "hesap")

# Öteki üniversitelerin gerçek gönderilerinden çıkan durumlar
import ayristir as ay
def oku(metin, gun="2026-12-20T12:00"):
    g_ = {"kod": "T", "hesap": "t", "zaman": datetime.fromisoformat(gun + ":00+03:00").timestamp(), "aciklama": metin}
    return [(e["tarih"][5:], e["saat"], e["yer"], e["tur"]) for e in ay.ayristir(g_)]
for ad_, metin_, bek_ in [
    ("addaki sayı gün değil", "ChemTalks'27 18 Aralık'ta Kimya Mühendisliği Konferans Salonunda!!!", [("12-18", None, "Kimya Mühendisliği Konferans Salonu", "etkinlik")]),
    ("iki günlük etkinlik", "24-25 Aralık\n💻 Online\nWebinar", [("12-24", None, "Online", "etkinlik"), ("12-25", None, "Online", "etkinlik")]),
    ("saat 14'te + cümle içi yer", "26 Aralık FRP etkinliği\nEtkinliğimiz Temet Nosce Kafe'de gerçekleşecek olup saat 14'te başlayacaktır.", [("12-26", "14:00", "Temet Nosce Kafe", "etkinlik")]),
    ("aynı satırın saati", "Teknik gezi\n📅 29 Aralık Salı | 14.00 – 16.00\n⏳ Son Başvuru: 24 Aralık Perşembe | 21.00", [("12-24", "21:00", None, "son-tarih"), ("12-29", "14:00", None, "etkinlik")]),
    ("gece yarısını geçen etkinlik", "Oyun gecesi\n📅 25 Aralık Cuma, 20.00 – 26 Aralık Cumartesi, 08.00\n📍 BAMBU", [("12-25", "20:00", "BAMBU", "etkinlik")]),
    ("yılın son günleri son tarih değil", "25 Aralık Cuma saat 20:00’de yemek, yılın son günlerine yakışır\n📍 Mekan: Varuna", [("12-25", "20:00", "Varuna", "etkinlik")]),
    ("yer satırında tarih", "Workshop\n📍 27 Aralık Pazar\nsaat 15.00", [("12-27", "15:00", None, "etkinlik")]),
    ("tek satırda hepsi", "Süsleme\n📍 D315 | 🗓️ 27 Aralık | 🕔 17:00", [("12-27", "17:00", "D315", "etkinlik")]),
    ("İngilizce öğleden sonra", "Workshop\n29 December Tuesday\n⏰ 7:30 PM\n📍 AB1 Room 105", [("12-29", "19:30", "AB1 Room 105", "etkinlik")]),
    ("İngilizce 8pm", "Concert on 30th of December, 8pm\nVenue: Garden", [("12-30", "20:00", "Garden", "etkinlik")]),
    ("öğlen aralığı", "Brunch event December 30 11-1 pm", [("12-30", "11:00", None, "etkinlik")]),
    ("noktayla biten saat + son tarih", "Deadline: January 3, 23:59. Apply now!", [("01-03", "23:59", None, "son-tarih")]),
    ("İngilizce geçmiş anlatım", "We had so much fun at our December 19 movie night, thank you for joining!", []),
    ("derslik", "24 Aralık 2026 Perşembe günü saat 13:05’te C-604’te gerçekleşecek oturum", [("12-24", "13:05", "C-604", "etkinlik")]),
]:
    cik_ = oku(metin_); iyi = cik_ == bek_; ok += iyi; toplam += 1
    print("✓" if iyi else "✗", ad_, "" if iyi else cik_)

# İzin uyarısı: iki hafta kala açılır, tekrar açılmaz, 7/3/1/0 günde hatırlatır, yenilenince kapanır
import izin_uyarisi as iu
from datetime import date
B_ = date(2027, 3, 25)
def ist_(veri=None, kod=None):
    def f(*a):
        if kod: raise ci.InstagramHatasi(kod, "x")
        return {"data": veri}, 0
    return f
for ad_, cik_, bek_ in [
    ("15 gün kala sessiz", iu.karar(date(2027, 3, 10), B_, True, False)[0], None),
    ("14 gün kala uyarır", iu.karar(date(2027, 3, 11), B_, True, False)[0], "ac"),
    ("aynı uyarı yinelenmez", iu.karar(date(2027, 3, 12), B_, True, True)[0], None),
    ("hatırlatır", [iu.karar(date(2027, 3, g), B_, True, True)[0] for g in (18, 22, 24, 25)], ["hatirlat"] * 4),
    ("yenilenince kapatır", iu.karar(date(2027, 3, 20), date(2027, 6, 18), True, True)[0], "kapat"),
    ("geçersiz anahtarda hemen uyarır", iu.karar(date(2027, 1, 1), B_, False, False)[0], "ac"),
    ("tarih Meta'dan", iu.bitis_bul("t", ist_({"is_valid": True, "expires_at": 0, "data_access_expires_at": 1805981662})), (B_, True, True)),
    ("Meta'ya ulaşılamazsa yedek tarih", iu.bitis_bul("t", ist_(kod=2)), (iu.YEDEK_BITIS, True, False)),
    ("anahtar geçersiz", iu.bitis_bul("t", ist_(kod=190))[1], False),
]:
    iyi = cik_ == bek_; ok += iyi; toplam += 1
    print("✓" if iyi else "✗", "izin:", ad_, "" if iyi else cik_)
cagri_ = []
iu.uygula("ac", "m", None, "s", lambda *a: cagri_.append(a)); iu.uygula("kapat", "m", 5, "s", lambda *a: cagri_.append(a)); iu.uygula(None, "m", 5, "s", lambda *a: cagri_.append(a))
iyi = [c[0] for c in cagri_] == ["issues", "issues/5/comments", "issues/5"] and cagri_[0][1]["assignees"] == ["s"]; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "izin: GitHub istekleri")

# Meta engeli: ilk cevapta durulur, öteki üniversiteler sorulmaz; uyarı "geçerli" demez
for ad_, cik_, bek_ in [
    ("engel", iu.erisim("t", ist_(kod=200))[0], "engel"), ("geçersiz", iu.erisim("t", ist_(kod=190))[0], "gecersiz"),
    ("bilinmeyen hata", iu.erisim("t", ist_(kod=2))[0], "bilinmiyor"), ("saatlik sınır engel değil", iu.erisim("t", ist_(kod=4))[0], "bilinmiyor"),
    ("erişim açık", iu.erisim("t", ist_({}))[0], "acik")]:
    iyi = cik_ == bek_; ok += iyi; toplam += 1
    print("✓" if iyi else "✗", "erişim:", ad_, "" if iyi else cik_)
import guncelle as gu
istekler = []
def engelli_iste(yol, sorgu, token):
    istekler.append(sorgu); raise ci.InstagramHatasi(200, "API access blocked.")
def engel_gecesi(karsilastirma, tarama="gece", temiz=True):
    istekler.clear(); os.environ["TARAMA"] = tarama
    if temiz: cd.ENGEL.unlink(missing_ok=True)
    (gecici / "veri" / "karsilastirma.json").write_text(json.dumps([karsilastirma]), encoding="utf-8")
    cd.main()
    return len(istekler), cd.HATA.read_text(encoding="utf-8").count("Meta erişimi engelledi") if cd.HATA.exists() else 0
import os
eski_ortam = {k: os.environ.get(k) for k in ("INSTAGRAM_TOKEN", "TARAMA", "UNIVERSITE")}
(gecici / "veri").mkdir()
for u_ in un.UNIVERSITELER: listeler[u_["slug"]] = ["a"]; (gecici / u_["slug"]).mkdir(exist_ok=True)
ci._iste, gu.site_kur, cd.HATA, cd.KOK, cd.ENGEL = engelli_iste, (lambda: None), gecici / "hata.txt", gecici, gecici / "veri" / "engel.json"
os.environ["INSTAGRAM_TOKEN"] = "x"; os.environ.pop("UNIVERSITE", None)
bu_an = datetime.now(TR_); k_ = lambda t: {"zaman": t.isoformat(timespec="minutes"), "engel": "[200] x"}
cik_ = [engel_gecesi({"zaman": bu_an.isoformat(timespec="minutes")}), engel_gecesi({}, "ogle", temiz=False), engel_gecesi(k_(bu_an))]
os.environ["UNIVERSITE"] = "ege"; engel_gecesi({}); tek_ = [s["fields"].split("(")[1].split(")")[0] for s in istekler]
ci._iste = gercek_iste
for k, v in eski_ortam.items(): os.environ.pop(k, None) if v is None else os.environ.update({k: v})
iyi = cik_ == [(1, 1), (0, 0), (0, 1)] and tek_ == ["a"]; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "engelde tek istekle durur, öğlen hiç sormaz:", cik_)
cd.ENGEL.unlink(missing_ok=True); (gecici / "veri" / "karsilastirma.json").write_text(json.dumps([k_(z("2026-12-30T04:10"))]), encoding="utf-8")
cik_ = [bool(cd.son_engel(z(t), o)) for t, o in (("2026-12-30T13:00", True), ("2026-12-30T13:00", False), ("2026-12-31T04:00", False), ("2026-12-31T13:00", True))]
iyi = cik_ == [True, False, False, False]; ok += iyi; toplam += 1
print("✓" if iyi else "✗", "engel yalnızca o günü kapatır:", cik_)

print(f"{ok}/{toplam}")
sys.exit(0 if ok == toplam else 1)