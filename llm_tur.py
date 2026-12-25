"""Kuralların bulduğu etkinliklere Google Gemini ile tür ve temiz başlık ekler.

Tarih, saat, yer ve "etkinlik mi" kararı kurallarda (ayristir.py) kalır; Gemini bunlara dokunamaz.
Sonuçlar veri/llm_tur.json'da saklanır, böylece her etkinlik yalnızca bir kez sorulur (gecede genelde 1 istek).
GEMINI_API_KEY yoksa ya da Gemini o gece çalışmazsa sessizce atlanır; etkinlikler yine takvime girer.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parent
ONBELLEK = KOK / "veri" / "llm_tur.json"
TR = timezone(timedelta(hours=3))
TABAN = "https://generativelanguage.googleapis.com/v1beta"
MODELLER = [m for m in os.environ.get(
    "LLM_MODELLER", "gemini-3.5-flash-lite,gemini-3.8-flash,gemini-4-hydrogen").split(",") if m]
PAKET = 8            # bir istekte en fazla kaç gönderi
MAKS_ISTEK = int(os.environ.get("LLM_MAKS_ISTEK", "15"))  # bir çalıştırmada en fazla istek (ilk doldurmada ~70 etkinlik ≈ 9 istek)
ARA = 5              # istekler arası saniye

# Tür, renk ve tanım tek yerde: site filtreleri ve takvim renkleri buradan gelir.
# Sıra = sitedeki filtre listesinin sırası. SURUM değişince bütün etkinlikler yeniden sınıflandırılır.
SURUM = 2
TUR_BILGI = [
    ("Atölye & Eğitim", "#2563eb", "katılımcının kendisinin bir şey yaptığı ya da öğrendiği: eğitim, workshop, bootcamp, okuma/boyama atölyesi"),
    ("Söyleşi & Seminer", "#0d9488", "katılımcının birini dinlediği: konuk konuşmacı, kariyer sohbeti, panel, sunum, konferans"),
    ("Film Gösterimi", "#7c3aed", "film ya da dizi gösterimi, film gecesi"),
    ("Konser & Sahne", "#c026d3", "izleyici olarak izlenen gösteri: konser, tiyatro, dans gösterisi, sergi, performans"),
    ("Parti", "#e11d48", "parti, yılbaşı partisi, kostüm partisi, mezuniyet partisi; genelde müzikli, biletli ya da mekânda"),
    ("Eğlence Gecesi", "#ea580c", "herkesin katıldığı oyunlu sosyal etkinlik: quiz, karaoke, game night, dans gecesi, kutlama programı"),
    ("Kermes & Stant", "#ca8a04", "kermes, tanıtım standı, yılbaşı marketi, satış"),
    ("Yarışma", "#65a30d", "hackathon, turnuva, şarkı/fotoğraf/proje yarışması"),
    ("Spor", "#15803d", "maç, antrenman, spor etkinliği"),
    ("Gezi", "#0ea5e9", "şehir içi ya da dışı gezi, gözlem gezisi, ziyaret"),
    ("Sosyal Sorumluluk", "#92400e", "bağış kampanyası, farkındalık etkinliği, gönüllülük"),
    ("Toplantı", "#475569", "topluluk içi toplantı: tanışma, hazırlık toplantısı, genel kurul, yıl sonu toplantısı"),
    ("Başvuru & İlan", "#6b7280", "katılınan bir etkinlik değil: yönetim kurulu alımı, burs, staj, yüksek lisans/doktora ilanı, sponsor çağrısı"),
    ("Diğer", "#9ca3af", "hiçbirine açıkça uymayan"),
]
TURLER = [t for t, _, _ in TUR_BILGI]
TUR_RENK = {t: r for t, r, _ in TUR_BILGI}

SISTEM = """Üniversite öğrenci topluluklarının Instagram duyurularındaki etkinliklere tür ve kısa başlık veriyorsun.
Her gönderide etkinliklerin kimliği (id) ve tarihi zaten belirlenmiş; sen yalnızca her id için tür ve başlık seç.
Tarih, saat ya da yer değiştirme; yeni etkinlik ekleme; verilen her id için tam bir cevap döndür.

tur alanı AŞAĞIDAKİ TÜR ADLARINDAN BİRİ olmalı (yalnızca ":" işaretinden önceki ad, kelimesi kelimesine):
{turler}
Ayrım kuralları: dinleniyorsa Söyleşi, uygulanıyorsa Atölye. İzleniyorsa Konser & Sahne, katılınıyorsa Eğlence Gecesi.
Adında "parti" geçen ya da parti olarak duyurulan etkinlik Parti'dir.

baslik: Türkçe, en fazla 60 karakter, etkinliğin ne olduğunu söylesin. Türkçe karakterleri (ç, ğ, ı, İ, ö, ş, ü) koru.
Emoji, hashtag, tarih ve saat yazma. Topluluk adını başlığa ekleme. İngilizce özel adları (film, konuşmacı) olduğu gibi bırak.

Yalnızca şu JSON'u döndür: {{"sonuclar": [{{"id": "...", "tur": "...", "baslik": "..."}}]}}"""


def json_bul(x):
    """Cevabın içinde {"sonuclar": ...} taşıyan ilk metni bulur (API biçimi değişse de çalışsın diye)."""
    if isinstance(x, str):
        t = x.strip()
        if t.startswith("```"):
            t = t.split("\n", 1)[-1].rsplit("```", 1)[0]
        if t.startswith("{") and "sonuclar" in t:
            try:
                return json.loads(t)
            except json.JSONDecodeError:
                return None
        return None
    for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else []):
        r = json_bul(v)
        if r is not None:
            return r
    return None


def post(adres, govde, anahtar, ek=None):
    istek = urllib.request.Request(adres, data=json.dumps(govde).encode(), method="POST", headers={
        "x-goog-api-key": anahtar, "Content-Type": "application/json", **(ek or {})})
    with urllib.request.urlopen(istek, timeout=120) as y:
        return y.read().decode("utf-8", errors="replace")


def sor(model, metin, anahtar):
    """Önce yeni Interactions API, desteklenmezse klasik generateContent. {"sonuclar": [...]} döndürür."""
    sistem = SISTEM.format(turler="\n".join(f"- {t}: {tanim}" for t, _, tanim in TUR_BILGI))
    denemeler = [
        (f"{TABAN}/interactions", {"model": model, "system_instruction": sistem, "input": metin,
                                  "response_format": {"type": "text", "mime_type": "application/json"}},
         {"Api-Revision": "2026-05-20"}),
        (f"{TABAN}/models/{model}:generateContent", {
            "systemInstruction": {"parts": [{"text": sistem}]},
            "contents": [{"role": "user", "parts": [{"text": metin}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}, None),
    ]
    son = None
    for adres, govde, ek in denemeler:
        try:
            bulunan = json_bul(json.loads(post(adres, govde, anahtar, ek)))
        except urllib.error.HTTPError as h:
            if h.code in (400, 404):
                son = h
                continue
            raise
        if bulunan is None:
            raise ValueError("cevapta sonuç yok")
        return bulunan
    raise son or ValueError("hiçbir adres çalışmadı")


def tur_duzelt(t):
    """Modelin yazdığı türü listedeki karşılığına çevirir ("Kermes" → "Kermes, Stant & Market")."""
    t = (t or "").strip()
    if t in TURLER:
        return t
    kucuk = t.lower()
    for tam in TURLER:
        parcalar = [p.strip().lower() for p in tam.replace("&", ",").split(",")]
        if kucuk and (kucuk in tam.lower() or any(p and p in kucuk for p in parcalar)):
            return tam
    return "Diğer"


def baslik_duzelt(b):
    b = " ".join((b or "").split()).strip(" -–·|\"'")
    return b[:70] if len(b) >= 3 else None


DUZ = str.maketrans("çğıöşüâîû", "cgiosuaiu")
KELIME = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşüÂâÎîÛû]+")
# Açıklamalarda az geçse de başlıklarda sık kullanılan sözcükler
SIK = """eğitim eğitimi atölye atölyesi söyleşi söyleşisi gösterim gösterimi etkinlik etkinliği tanıtım tanıtımı
hazırlık toplantı toplantısı çizim ağaç ağacı süsleme yıl yılı yılbaşı program programı araştırma farkındalık
girişimcilik maç maçı gün günü önce sonra yarışma yarışması çekim çekimi başvuru başvurusu gezi gezisi""".split()


def _kucuk(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def _duz(s):
    return _kucuk(s).translate(DUZ)


def sozluk_kur(metinler):
    """{Türkçe harfsiz yazım: Counter(gerçek yazımlar)}: toplulukların kendi açıklamalarından."""
    sozluk = defaultdict(Counter)
    for m in metinler:
        for k in KELIME.findall(m or ""):
            if not k.isupper():  # TAMAMI BÜYÜK yazımlarda I/İ güvenilir değil
                sozluk[_duz(k)][_kucuk(k)] += 1
    for k in SIK:
        sozluk[_duz(k)][k] += 100
    return sozluk


def baslik_onar(baslik, sozluk):
    """Modelin düşürdüğü Türkçe harfleri geri koyar ("Egitimi" → "Eğitimi").
    Onarılan başlıkta hiçbir açıklamada geçmeyen bir sözcük kalırsa yazım hatası sayılır ve None döner:
    o zaman kuralların bulduğu başlık kullanılır."""
    if not baslik:
        return None
    onarim, bilinmeyen = 0, 0

    def degistir(m):
        nonlocal onarim, bilinmeyen
        k = m.group(0)
        if k == "IYTE":
            return "İYTE"
        if any(h in "çğıöşüÇĞİÖŞÜ" for h in k) or k.isupper():
            return k
        adaylar = sozluk.get(_duz(k))
        if not adaylar:
            bilinmeyen += 1
            return k
        yeni = adaylar.most_common(1)[0][0]
        if not any(h in "çğıöşü" for h in yeni.replace("ı", "ı" if "i" in k else "")):
            return k
        onarim += 1
        return ("İ" if yeni[0] == "i" else yeni[0].upper()) + yeni[1:] if k[0].isupper() else yeni

    sonuc = KELIME.sub(degistir, baslik)
    return None if onarim and bilinmeyen else sonuc


def istem_metni(gonderiler):
    """gonderiler: [(gonderi, [etkinlik, ...])]"""
    from takvim_olustur import telefon_gizle
    parca = []
    for g, es in gonderiler:
        gun = datetime.fromtimestamp(g["zaman"], TR).strftime("%Y-%m-%d")
        ids = "\n".join(f"- id: {e['id']} | tarih: {e['tarih']}" + (f" {e['saat']}" if e.get("saat") else "")
                        + (" | son başvuru" if e.get("tur") == "son-tarih" else "") for e in es)
        parca.append(f"### gönderi ({gun}, {g.get('hesap_adi') or g['hesap']})\netkinlikler:\n{ids}\n"
                     f"açıklama:\n{telefon_gizle((g.get('aciklama') or '')[:1500])}")
    return "\n\n".join(parca)


def zenginlestir(etkinlikler, gonderiler, anahtar=None, bekle=time.sleep, sor_=None):
    """Önbellekte olmayan etkinlikleri Gemini'ye sorar, önbelleği günceller.
    Döndürür: (yeni_sayisi, mesaj). Hiçbir durumda hata fırlatmaz."""
    anahtar = anahtar if anahtar is not None else os.environ.get("GEMINI_API_KEY", "")
    sor_ = sor_ or sor
    onbellek = json.loads(ONBELLEK.read_text("utf-8")) if ONBELLEK.exists() else {}
    # Eski tür listesinden kalanlar yeniden sorulur, ama yenisi gelene kadar dosyada kalır
    guncel = lambda i: onbellek.get(i, {}).get("surum") == SURUM
    eksik = [e for e in etkinlikler if not guncel(e["id"])]
    if not eksik:
        return 0, "tür: yeni etkinlik yok"
    if not anahtar:
        return 0, f"tür: GEMINI_API_KEY yok, {len(eksik)} etkinlik türsüz kaldı"
    kodlu = {}
    for e in eksik:
        kod = e["id"][:-11]
        if kod in gonderiler:
            kodlu.setdefault(kod, []).append(e)
    sira = [(gonderiler[k], es) for k, es in kodlu.items()]
    yeni, model_sira, istek, hatalar = 0, 0, 0, []
    for i in range(0, len(sira), PAKET):
        if istek >= MAKS_ISTEK:
            hatalar.append("gecelik istek sınırı")
            break
        paket = sira[i:i + PAKET]
        istenen = {e["id"] for _, es in paket for e in es}
        for deneme in range(6):
            if model_sira >= len(MODELLER):
                break
            model = MODELLER[model_sira]
            istek += 1
            try:
                cevap = sor_(model, istem_metni(paket), anahtar)
                for s in cevap.get("sonuclar", []):
                    if s.get("id") in istenen and not guncel(s["id"]):
                        onbellek[s["id"]] = {"tur": tur_duzelt(s.get("tur")), "baslik": baslik_duzelt(s.get("baslik")),
                                             "model": model, "surum": SURUM}
                        yeni += 1
                break
            except urllib.error.HTTPError as h:
                hatalar.append(f"HTTP {h.code} ({model})")
                if h.code in (429, 401, 403, 404):
                    model_sira += 1          # sınır ya da erişim sorunu: sıradaki model
                elif h.code >= 500:          # yoğunluk genelde geçicidir: önce bekleyip aynı modeli yeniden dene
                    bekle(30 * (deneme + 1))
                    if deneme % 2 == 1:
                        model_sira += 1      # iki deneme olmadıysa sıradaki modele geç
                else:
                    model_sira += 1
            except Exception as h:            # ağ, zaman aşımı, bozuk cevap: takvimi asla durdurma
                hatalar.append(f"{type(h).__name__} ({model})")
                model_sira += 1 if deneme >= 1 else 0
                bekle(10)
        if model_sira >= len(MODELLER):
            hatalar.append("tüm modeller denendi")
            break
        bekle(ARA)
    ONBELLEK.write_text(json.dumps(dict(sorted(onbellek.items())), ensure_ascii=False, indent=1), "utf-8")
    kalan = len([e for e in etkinlikler if not guncel(e["id"])])
    mesaj = f"tür: {yeni} etkinliğe Gemini ile tür verildi" + (f", {kalan} etkinlik sonraki geceye kaldı" if kalan else "")
    if hatalar:
        mesaj += f" (sorunlar: {', '.join(dict.fromkeys(hatalar))})"
    return yeni, mesaj
