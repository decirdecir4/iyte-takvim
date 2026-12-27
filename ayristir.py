#!/usr/bin/env python3
"""
Gönderi açıklamalarından etkinlik tarihi, saati, yeri ve başlığını çıkarır.

Girdi : veri/gonderiler.json   (cek.py üretir)
Çıktı : veri/etkinlikler.json

Tanınan biçimler (Türkçe ve İngilizce):
  "25 Aralık", "25 Aralık 2026", "25 Aralık'ta", "December 25", "25 Dec"
  "25.12.2026", "25/12", "25.12" (yanında 📅 / tarih: / gün adı varsa)
  "bugün", "yarın", "bu akşam", "Çarşamba günü" (gönderi tarihine göre)
  Saat: "saat 18.00", "18:30", "⏰ 19.00-21.00"
  Yer : "📍 Mühendislik Amfisi", "Yer: …", "Konum: …", "Location: …"
"""
import json
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parent
TR = timezone(timedelta(hours=3))

AYLAR = {
    "ocak": 1, "şubat": 2, "subat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "mayis": 5,
    "haziran": 6, "temmuz": 7, "ağustos": 8, "agustos": 8, "eylül": 9, "eylul": 9,
    "ekim": 10, "kasım": 11, "kasim": 11, "aralık": 12, "aralik": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}
GUNLER = {
    "pazartesi": 0, "salı": 1, "sali": 1, "çarşamba": 2, "carsamba": 2, "perşembe": 3,
    "persembe": 3, "cuma": 4, "cumartesi": 5, "pazar": 6,
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4,
    "saturday": 5, "sunday": 6,
}
ETKINLIK_KELIMELERI = [
    "etkinlik", "seminer", "atölye", "atolye", "workshop", "söyleşi", "soylesi", "konser",
    "gösterim", "gosterim", "turnuva", "toplantı", "toplanti", "event", "talk", "sahne",
    "festival", "eğitim", "egitim", "yarışma", "yarisma", "bilet", "amfi", "salon",
    "konferans", "panel", "zirve", "summit", "bootcamp", "hackathon", "ideathon", "gezi",
    "tanışma", "tanisma", "kayıt", "kayit", "başvuru", "basvuru", "maç", "mac ", "oyun",
    "prova", "kamp", "buluşma", "bulusma", "meetup", "webinar", "canlı yayın", "online",
    "katılım", "katilim", "davet", "bekliyoruz", "seçmeler", "secmeler", "audition",
    "kermes", "parti", "party", "market", "stant", "film", "gecesi", "night",
    "tournament", "competition", "conference", "screening", "concert", "registration",
]
KISA_INGILIZCE = {"jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec"}
# Geçmişe dönük anlatım: "gerçekleştirdik", "kareler", "teşekkür ederiz" ...
GECMIS = re.compile(r"ger[çc]ekle[şs]tirdik|tamamlad[ıi]k|a[ğg][ıi]rlad[ıi]k|d[üu]zenledik|kat[ıi]ld[ıi]k|izledik|"
                    r"ya[şs]ad[ıi]k|imza att[ıi]k|nas[ıi]l ge[çc]ti|kareler|geride kald[ıi]|geriye kalanlar|"
                    r"te[şs]ekk[üu]r ederiz|te[şs]ekk[üu]rler|kutlu olsun|"
                    r"thank(?:s| you)[^.!\n]{0,30} for (?:joining|coming|attending|being|your participation)|"
                    r"\bwe had (?:so|such|a)\b|\brecap\b|throwback|came together|\bwe hosted\b", re.I)
SON_TARIH = re.compile(r"kadar|son\s+ba[sş]vuru|son\s+kay[ıi]t|deadline|son\s+g[üu]n(?!ler)|\buntil\b|\bdue\b|last\s+day|apply\s+by", re.I)
# "akşama kadar orada olacağız" gibi gün içi süre ifadeleri son tarih değildir
GUN_ICI_KADAR = re.compile(r"(?:ak[sş]am|sabah|gece|[öo][gğ]len|ak[sş]amüstü)\w*\s+kadar|saat\s*\d{1,2}[:.]?\d{0,2}\s*'?\w*\s+kadar", re.I)

AY_DESEN = "|".join(sorted(AYLAR, key=len, reverse=True))
GUN_DESEN = "|".join(sorted(GUNLER, key=len, reverse=True))
EK = r"(?:['’]?\w{0,4})"  # Aralık'ta, aralıkta, 25'inde

# Baştaki sayı "Summit’26, 16 Aralık"taki yıl ya da "20.00 – 26 Aralık"taki dakika olamaz
R_GUN_AY = re.compile(rf"(?<!\w['’])(?<!\d[.:])\b(\d{{1,2}}){EK}\s*(?:(?:-|–|—|,|/|ve|and|&)\s*(\d{{1,2}}){EK}\s*)?(?:of\s+)?({AY_DESEN}){EK}\b(?:\s+(\d{{4}}))?", re.I)
R_AY_GUN = re.compile(rf"\b({AY_DESEN})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?![.:]\d)(?:,?\s+(\d{{4}}))?", re.I)
R_SAYISAL = re.compile(r"(?<![\d:.])(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?(?![\d:])")
R_SAAT = re.compile(r"(?:saat\s*|⏰|🕐|🕑|🕒|🕓|🕔|🕕|🕖|🕗|🕘|🕙|🕚|🕛|time:?\s*)?(?<![\d./])([01]?\d|2[0-3])[:.]([0-5]\d)(?!\d|[./]\d)(?:\s*[-–]\s*([01]?\d|2[0-3])[:.]([0-5]\d))?", re.I)
R_SAAT_BASI = re.compile(r"\bsaat\s*:?\s*([01]?\d|2[0-3])\s*['’]\s*[dt][ea]\b", re.I)  # "saat 14'te"
R_OGLEDEN_SONRA = re.compile(r"\s*([ap])\.?m\b", re.I)  # "7:30 PM"
R_SAAT_AMPM = re.compile(r"(?<![\d.:/])(1[0-2]|0?[1-9])(?:\s*[-–]\s*(1[0-2]|0?[1-9]))?\s*([ap])\.?m\b", re.I)  # "8pm", "7-9 PM"
R_SAAT_IPUCU = re.compile(r"saat|time|[⏰🕐-🕧]", re.I)
# "25 Aralık Cuma, 20.00 – 26 Aralık Cumartesi, 08.00": gece yarısını geçen tek etkinlik
R_GECE_ASAN = re.compile(rf"(?:{GUN_DESEN}|[\s,|'’]|g[üu]n[üu]|saat|\d{{4}})*\d{{1,2}}[.:]\d{{2}}\s*[-–—]\s*$", re.I)
R_GORELI = re.compile(rf"\b(bug[üu]n|bu\s+ak[sş]am|yar[ıi]n|today|tonight|tomorrow|(?:bu|[öo]n[üu]m[üu]zdeki|this|next)?\s*({GUN_DESEN})(?:\s+g[üu]n[üu])?)\b", re.I)
R_YER = re.compile(r"(?:📍|🏛️?|🏫|yer\s*:|konum\s*:|mek[aâ]n\s*:|location\s*:|venue\s*:|where\s*:)\s*(.+)", re.I)
R_YER_ETIKET = re.compile(r"^(?:yer|konum|mek[aâ]n|location|venue|where)\s*:\s*", re.I)
# Yer satırında yer yerine tarih/saat ya da cümle yazılmışsa o satır yer değildir
R_YER_DEGIL = re.compile(rf"^\W*\d{{1,2}}(?:\s*[-–/&]\s*\d{{1,2}})?\s+(?:{AY_DESEN})(?:\W|\d|{GUN_DESEN}|{AY_DESEN}|saat)*$|^\W*(?:saat\W*)?\d{{1,2}}[.:/]\d{{2}}|tarihi?\s*:|^etkinli[ğg]imiz", re.I)
R_CEVRIMICI = re.compile(r"[çc]evrim\s?i[çc]i|\bonline\b|💻\s*(?:zoom|teams|google meet)", re.I)
# Cümle içindeki yer: "Temet Nosce Kafe'de", "Kimya Mühendisliği Konferans Salonunda", "C-604'te"
_BUYUK = r"(?:[A-ZÇĞİÖŞÜ][\w.&-]*|\d+\.)"
_YER_ADI = r"(?:Kafe|Cafe|Café|Coffee|Pub|Salonu|Amfisi|Fakültesi|Merkezi|Müzesi|Kütüphanesi?|Laboratuvarı|Tiyatrosu|Sahnesi|Kampüsü|Stadı|Stadyumu)"
R_YER_CUMLE = re.compile(rf"((?:{_BUYUK}(?:[ -]|\s*,\s*)){{1,8}}{_YER_ADI}(?:\s+{_BUYUK}){{0,2}})\s*['’]?n?[dt][ea]\b")
R_YER_ODA = re.compile(r"\b([A-Z]{1,2}[-.]?\d{3})\s*['’](?:n?[dt][ea])\b")


def kucuk(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def baslik_bul(aciklama, hesap_adi):
    for satir in aciklama.splitlines():
        temiz = re.sub(r"#\w+|@\S+", "", satir)
        temiz = "".join(c for c in temiz if unicodedata.category(c)[0] in "LNPZ" or c in "&'-")
        temiz = re.sub(r"\s+", " ", temiz).strip(" -–—:|.!")
        # Satır başındaki tarih/saat parçalarını at ("27/12 13.00 Kermes" → "Kermes")
        temiz = re.sub(r"^(?:[\s:|-]*\d{1,2}[./:]\d{1,2}(?:[./]\d{2,4})?)+[\s:|-]*", "", temiz)
        if len(temiz) >= 4:
            return temiz[:90] + ("…" if len(temiz) > 90 else "")
    return f"{hesap_adi} etkinliği"


def yil_tahmin(ay, gun, gonderi):
    """Yıl yazılmamışsa: etkinlik genelde gönderiden sonradır."""
    for yil in (gonderi.year, gonderi.year + 1):
        try:
            d = date(yil, ay, gun)
        except ValueError:
            return None
        if d >= gonderi - timedelta(days=30):
            return d
    return None


def gecerli(yil, ay, gun):
    try:
        return date(yil, ay, gun)
    except ValueError:
        return None


def tarihleri_bul(metin, gonderi):
    """(tarih, metindeki konum) listesi döndürür."""
    km = kucuk(metin)
    bulunan, onceki_son = [], 0

    for m in R_GUN_AY.finditer(km):
        # "10 marka", "1 maymun" gibi: İngilizce kısaltma + harf eki ise ay değildir
        if m.group(3) in KISA_INGILIZCE and km[m.end(3):m.end(3) + 1].isalpha():
            continue
        ay = AYLAR[m.group(3)]
        gunler = [int(m.group(1))] + ([int(m.group(2))] if m.group(2) else [])
        if bulunan and R_GECE_ASAN.fullmatch(km[onceki_son:m.start()]) and len(gunler) == 1 \
                and yil_tahmin(ay, gunler[0], gonderi) == bulunan[-1][0] + timedelta(days=1):
            continue
        onceki_son = m.end()
        for g in gunler:
            d = gecerli(int(m.group(4)), ay, g) if m.group(4) else yil_tahmin(ay, g, gonderi)
            if d:
                bulunan.append((d, m.start()))

    for m in R_AY_GUN.finditer(km):
        ay, g = AYLAR[m.group(1)], int(m.group(2))
        d = gecerli(int(m.group(3)), ay, g) if m.group(3) else yil_tahmin(ay, g, gonderi)
        if d:
            bulunan.append((d, m.start()))

    for m in R_SAYISAL.finditer(km):
        g, ay, yil = int(m.group(1)), int(m.group(2)), m.group(3)
        if not (1 <= ay <= 12 and 1 <= g <= 31):
            continue
        # Yılsız "25.12" saatle karışabilir: sadece tarih ipucu varsa kabul et
        satir = km[km.rfind("\n", 0, m.start()) + 1: km.find("\n", m.end()) if km.find("\n", m.end()) != -1 else None]
        ipucu = yil or "/" in m.group(0) or re.search(rf"📅|🗓|tarih|date|{GUN_DESEN}", satir)
        if not ipucu:
            continue
        if yil:
            yil = int(yil) + (2000 if len(yil) == 2 else 0)
            d = gecerli(yil, ay, g)
        else:
            d = yil_tahmin(ay, g, gonderi)
        if d:
            bulunan.append((d, m.start()))

    if not bulunan:  # göreli ifadeler, sadece mutlak tarih yoksa
        for m in R_GORELI.finditer(km):
            ifade = m.group(1).strip()
            if re.match(r"bug[üu]n|bu\s+ak|today|tonight", ifade):
                d = gonderi
            elif re.match(r"yar[ıi]n|tomorrow", ifade):
                d = gonderi + timedelta(days=1)
            else:
                hedef = GUNLER[m.group(2)]
                fark = (hedef - gonderi.weekday()) % 7
                if ifade.startswith(("önümüzdeki", "onumuzdeki", "next")):
                    fark += 7 if fark == 0 else 0
                d = gonderi + timedelta(days=fark)
            bulunan.append((d, m.start()))
            break

    # Parantez içindeki tarih ("(21 Aralık gece 01:00 çıkış)") yan bilgidir:
    # dışarıda başka bir tarih varsa onu ayrı etkinlik sayma.
    def parantezde(konum):
        return km.rfind("(", 0, konum) > km.rfind(")", 0, konum)
    disarida = [b for b in bulunan if not parantezde(b[1])]
    if disarida and len(disarida) < len(bulunan):
        bulunan = disarida
    return bulunan


def _24(saat, ap):
    """12'lik saati 24'lüğe çevirir. ap: "a", "p" ya da None (zaten 24'lük)"""
    s = int(saat)
    return s if not ap or s > 12 else s % 12 + (12 if ap.lower() == "p" else 0)


def saat_bul(metin, konum=None):
    """Tarihle aynı satırdaki saat önce gelir; yoksa ⏰/"saat" ipuçlu ya da aralık olan en yakın saat."""
    bas = metin.rfind("\n", 0, konum) + 1 if konum is not None else -1
    son = metin.find("\n", konum) if konum is not None else -1
    son = len(metin) if son == -1 else son
    adaylar = []
    for m in [*R_SAAT.finditer(metin), *R_SAAT_BASI.finditer(metin)]:
        tam = m.re is R_SAAT_BASI
        ek = None if tam else R_OGLEDEN_SONRA.match(metin, m.end())
        ap = ek and ek.group(1)
        baslangic = f"{_24(m.group(1), ap):02d}:{'00' if tam else m.group(2)}"
        bitis = f"{_24(m.group(3), ap):02d}:{m.group(4)}" if not tam and m.group(3) else None
        if bitis and ap and bitis < baslangic:  # "11:00-1:30 PM" öğleden önce başlar
            baslangic = f"{_24(m.group(1), 'a'):02d}:{m.group(2)}"
        ipucu = bool(R_SAAT_IPUCU.search(metin[max(0, m.start() - 3):m.start(1)]))
        ayni_satir = konum is not None and bas <= m.start() < son
        uzaklik = abs(m.start() - konum) if konum is not None else 0
        adaylar.append((not ayni_satir, not (ipucu or bitis), not ipucu, uzaklik, baslangic, bitis))
    for m in R_SAAT_AMPM.finditer(metin):
        ap = m.group(3)
        baslangic, bitis = f"{_24(m.group(1), ap):02d}:00", f"{_24(m.group(2), ap):02d}:00" if m.group(2) else None
        if bitis and bitis < baslangic:
            baslangic = f"{_24(m.group(1), 'a'):02d}:00"
        ayni_satir = konum is not None and bas <= m.start() < son
        adaylar.append((not ayni_satir, False, False, abs(m.start() - konum) if konum is not None else 0, baslangic, bitis))
    if not adaylar:
        return None, None
    en = min(adaylar, key=lambda x: x[:4])
    return en[4], en[5]


def yer_bul(metin):
    for m in R_YER.finditer(metin):
        yer = re.sub(r"#\w+|\*", "", m.group(1))
        yer = " | ".join(p for p in yer.split(" | ") if not R_YER_DEGIL.search(p)).strip(" -–:|")
        yer = R_YER_ETIKET.sub("", yer).strip()
        if yer and not R_YER_DEGIL.search(yer):
            return "Online" if re.match(R_CEVRIMICI, yer) and len(yer) < 12 else yer[:80]
    m = R_YER_CUMLE.search(metin) or R_YER_ODA.search(metin)
    if m:
        return re.sub(r"^(?:\w+[iıuü]m[iıuü]z\w*\s+)+", "", m.group(1)).strip()[:80]
    # "online başvuru/kayıt" yer bildirmez: satır çevrim içi oluşu söylüyorsa kabul et
    for satir in metin.splitlines():
        if R_CEVRIMICI.search(satir) and (satir.lstrip().startswith(("💻", "🌐", "📍")) or
                                          re.search(r"(?:[çc]evrim\s?i[çc]i|online)\s+(?:olarak|ve\s+[üu]cretsiz|d[üu]zenlen|ger[çc]ekle[şs])", satir, re.I)):
            return "Online"
    return None


def etkinlik_mi(metin, tarih_var, saat, yer):
    km = kucuk(metin)
    puan = sum(1 for k in ETKINLIK_KELIMELERI if k in km)
    return tarih_var and (saat or yer or puan > 0)


def ayristir(gonderi_kaydi):
    aciklama = gonderi_kaydi.get("aciklama") or ""
    if not aciklama.strip() or not gonderi_kaydi.get("zaman"):
        return []
    gonderi_dt = datetime.fromtimestamp(gonderi_kaydi["zaman"], TR)
    gonderi = gonderi_dt.date()
    tarihler = tarihleri_bul(aciklama, gonderi)
    # Mantıklı aralık: gönderiden en fazla 2 gün önce, 150 gün sonra
    tarihler = [(d, k) for d, k in tarihler if gonderi - timedelta(days=2) <= d <= gonderi + timedelta(days=150)]
    if not tarihler:
        return []
    # Gönderiden önceki/aynı günkü tarihler geçmiş anlatımdaysa etkinlik değildir
    if GECMIS.search(aciklama):
        mutlak = R_GUN_AY.search(kucuk(aciklama)) or R_AY_GUN.search(kucuk(aciklama)) or R_SAYISAL.search(aciklama)
        tarihler = [(d, k) for d, k in tarihler if d > gonderi] if mutlak else []
        if not tarihler:
            return []
    yer = yer_bul(aciklama)
    ilk_saat, _ = saat_bul(aciklama)
    if not etkinlik_mi(aciklama, True, ilk_saat, yer):
        return []

    baslik = baslik_bul(aciklama, gonderi_kaydi.get("hesap_adi", ""))
    goruldu, sonuc = set(), []
    for d, konum in sorted(tarihler):
        if d in goruldu:
            continue
        goruldu.add(d)
        saat, bitis = saat_bul(aciklama, konum)
        bas = aciklama.rfind("\n", 0, konum) + 1
        son = aciklama.find("\n", konum)
        cevre = kucuk(aciklama[bas: son if son != -1 else None])  # tarihin bulunduğu satır
        sonuc.append({
            "id": f"{gonderi_kaydi['kod']}-{d.isoformat()}",
            "baslik": baslik,
            "tarih": d.isoformat(),
            "saat": saat,
            "bitis": bitis,
            "yer": yer,
            "tur": "son-tarih" if SON_TARIH.search(GUN_ICI_KADAR.sub("", cevre)) else "etkinlik",
            "hesap": gonderi_kaydi["hesap"],
            "hesap_adi": gonderi_kaydi.get("hesap_adi") or gonderi_kaydi["hesap"],
            "baglanti": gonderi_kaydi.get("baglanti"),
            "gonderi_tarihi": gonderi.isoformat(),
            "aciklama": aciklama[:1500],
        })
    return sonuc


def main(dizin=KOK / "veri"):
    """dizin: üniversitenin veri klasörü (İYTE: veri/, ötekiler: veri/<kısa ad>/)."""
    girdi, cikti = dizin / "gonderiler.json", dizin / "etkinlikler.json"
    veri = json.loads(girdi.read_text(encoding="utf-8"))
    etkinlikler = []
    for g in veri["gonderiler"].values():
        etkinlikler.extend(ayristir(g))
    # Tekrar duyurular burada değil, türler belli olduktan sonra birleştirilir (tekrar.py)
    sonuc = sorted(etkinlikler, key=lambda e: (e["tarih"], e["saat"] or "99"))
    cikti.write_text(json.dumps({
        "olusturulma": datetime.now(TR).isoformat(timespec="minutes"),
        "hesaplar": veri.get("hesaplar", {}),
        "etkinlikler": sonuc,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(veri['gonderiler'])} gönderiden {len(sonuc)} etkinlik çıkarıldı → {cikti.relative_to(KOK)}")


if __name__ == "__main__":
    main()
