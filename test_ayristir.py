import sys, json
from datetime import datetime, timezone, timedelta
from pathlib import Path; sys.path.insert(0, str(Path(__file__).parent))
from ayristir import ayristir
TR = timezone(timedelta(hours=3))
post = datetime(2026, 12, 15, 12, tzinfo=TR).timestamp()  # Salı
cases = [
 ("Kış Konseri 🎶\n📅 25 Aralık Perşembe\n⏰ 19.30\n📍 Kültür Merkezi\nHerkesi bekliyoruz!", ("2026-12-25","19:30","Kültür Merkezi")),
 ("Python Workshop\nTarih: 05.01.2027\nSaat: 14:00-17:00\nYer: Bilgisayar Müh. B1", ("2027-01-05","14:00","Bilgisayar Müh. B1")),
 ("Join us on January 10th at 18:00 for our Hackathon kickoff!\nLocation: IZTECH Library", ("2027-01-10","18:00","IZTECH Library")),
 ("Film gösterimimiz yarın saat 20.00'de Sinema Salonunda!", ("2026-12-16","20:00",None)),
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

print(f"{ok}/{toplam}")
sys.exit(0 if ok == toplam else 1)