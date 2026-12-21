"""Deneme: gönderi açıklamalarını GitHub Models'taki bir LLM'e okutup kurallarla karşılaştırmak için.

Google Gemini API'nin ücretsiz sürümünü kullanır. GitHub Actions'ta "LLM denemesi" iş akışıyla çalışır
(GEMINI_API_KEY gizli değeri gerekir). Telefon numaraları gönderilmeden önce gizlenir.
Takvimi değiştirmez; sonucu llm_sonuc.json olarak kaydeder.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from takvim_olustur import telefon_gizle  # noqa: E402

KOK = Path(__file__).resolve().parent
TR = timezone(timedelta(hours=3))
TABAN = "https://generativelanguage.googleapis.com/v1beta"
MODELLER = [m for m in os.environ.get("LLM_MODELLER", "gemini-3.5-flash-lite,gemini-3.8-flash,gemini-4-hydrogen,gemini-2.5-flash-lite").split(",") if m]
PAKET = 6          # bir istekte kaç gönderi
ARA = 6            # istekler arası saniye (dakikada 15 istek sınırının altında kalmak için)

TURLER = [
    "Söyleşi & Seminer", "Eğitim & Atölye", "Film Gösterimi", "Oyun, Quiz & Eğlence Gecesi",
    "Kermes, Stant & Market", "Sosyal Sorumluluk & Farkındalık", "Spor & Maç", "Yarışma & Hackathon",
    "Gezi & Ziyaret", "Buluşma & Toplantı", "Başvuru & Fırsat", "Diğer",
]

SISTEM = f"""Sen İYTE öğrenci topluluklarının Instagram gönderi açıklamalarından etkinlik bilgisi çıkaran bir asistansın.
Her gönderi için yalnızca açıklamada AÇIKÇA yazanı kullan; tahmin etme, uydurma.

Kurallar:
- Etkinlik: belirli bir günde katılınabilecek bir şey (söyleşi, atölye, gösterim, parti, maç, gezi, kermes...)
  ya da son başvuru/kayıt tarihi olan bir duyuru (o zaman son_tarih=true).
- Geçmiş bir etkinliği anlatan gönderiler ("gerçekleştirdik", "teşekkürler", fotoğraf paylaşımı) etkinlik DEĞİLDİR.
- Tarih yoksa etkinlik değildir. "yarın", "bu cuma" gibi göreli ifadeleri gönderi tarihine göre çöz.
- Yıl yazmıyorsa gönderi tarihinden sonraki en yakın o günü al.
- Bir gönderide birden fazla tarih/etkinlik olabilir; her birini ayrı yaz.
- saat ve bitis "HH:MM" biçiminde, yoksa null. yer yoksa null.
- baslik: kısa, Türkçe, en fazla 70 karakter; emoji ve hashtag yok.
- tur şu listeden biri olmalı: {", ".join(TURLER)}.

Yalnızca şu biçimde JSON döndür:
{{"sonuclar": [{{"kod": "...", "etkinlik_mi": true/false, "neden": "kısa gerekçe",
  "etkinlikler": [{{"baslik": "...", "tarih": "YYYY-MM-DD", "saat": "HH:MM" veya null, "bitis": "HH:MM" veya null,
  "yer": "..." veya null, "tur": "...", "son_tarih": true/false}}]}}]}}"""


def json_bul(x):
    """Cevabın içinde {"sonuclar": ...} taşıyan ilk metni bulur (API biçimi değişse de çalışsın diye)."""
    if isinstance(x, str):
        t = x.strip()
        if t.startswith("```"):
            t = t.split("\n", 1)[1].rsplit("```", 1)[0]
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
    with urllib.request.urlopen(istek, timeout=180) as y:
        return y.read().decode("utf-8", errors="replace")


def iste(model, gonderiler, anahtar):
    metin = "\n\n".join(
        f"### kod: {g['kod']}\ntopluluk: {g.get('hesap_adi') or g['hesap']}\n"
        f"gönderi tarihi: {datetime.fromtimestamp(g['zaman'], TR).strftime('%Y-%m-%d (%A)')}\n"
        f"açıklama:\n{telefon_gizle((g.get('aciklama') or '')[:1500])}"
        for g in gonderiler)
    # Önce belgelerdeki yeni Interactions API, olmazsa klasik generateContent
    denemeler = [
        (f"{TABAN}/interactions", {"model": model, "system_instruction": SISTEM, "input": metin,
                                  "response_format": {"type": "text", "mime_type": "application/json"}},
         {"Api-Revision": "2026-05-20"}),
        (f"{TABAN}/models/{model}:generateContent", {
            "systemInstruction": {"parts": [{"text": SISTEM}]},
            "contents": [{"role": "user", "parts": [{"text": metin}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}, None),
    ]
    son_hata = None
    for adres, govde, ek in denemeler:
        try:
            ham = post(adres, govde, anahtar, ek)
        except urllib.error.HTTPError as h:
            if h.code in (400, 404):  # bu biçim/adres desteklenmiyor: sıradakini dene
                son_hata = f"HTTP {h.code} {adres.rsplit('/', 1)[-1]}: {h.read().decode(errors='replace')[:300]}"
                print(son_hata, flush=True)
                continue
            raise
        cevap = json.loads(ham)
        bulunan = json_bul(cevap)
        if bulunan is None:
            raise ValueError(f"cevapta sonuç yok; ham cevap: {ham[:400]!r}")
        u = cevap.get("usageMetadata") or cevap.get("usage") or {}
        return bulunan.get("sonuclar", []), {
            "prompt_tokens": u.get("promptTokenCount") or u.get("input_tokens") or u.get("total_input_tokens") or 0,
            "completion_tokens": u.get("candidatesTokenCount") or u.get("output_tokens") or u.get("total_output_tokens") or 0}
    raise ValueError(son_hata or "hiçbir adres çalışmadı")


def kaydet(sonuc, kullanim, hatalar):
    (KOK / "llm_sonuc.json").write_text(json.dumps(
        {"sonuclar": sonuc, "kullanim": kullanim, "okunamayan": hatalar, "turler": TURLER},
        ensure_ascii=False, indent=1), "utf-8")


def main():
    token = os.environ.get("GEMINI_API_KEY")
    if not token:
        sys.exit("GEMINI_API_KEY yok: anahtarı GitHub'a gizli değer olarak ekle (BENIOKU'ya bak).")
    gonderiler = sorted(json.loads((KOK / "veri" / "gonderiler.json").read_text("utf-8"))["gonderiler"].values(),
                        key=lambda g: g["zaman"])
    sonuc, kullanim, hatalar = {}, {"istek": 0, "girdi": 0, "cikti": 0}, []
    model_sira = 0
    art_arda_hata = [0]
    for i in range(0, len(gonderiler), PAKET):
        paket = gonderiler[i:i + PAKET]
        for deneme in range(4):
            model = MODELLER[model_sira]
            try:
                cikti, u = iste(model, paket, token)
                for s in cikti:
                    s["model"] = model
                    sonuc[s.get("kod")] = s
                kullanim["istek"] += 1
                kullanim["girdi"] += u.get("prompt_tokens", 0)
                kullanim["cikti"] += u.get("completion_tokens", 0)
                print(f"{i + len(paket)}/{len(gonderiler)} gönderi ({model})", flush=True)
                art_arda_hata[0] = 0
                kaydet(sonuc, kullanim, hatalar)
                break
            except urllib.error.HTTPError as h:
                govde = h.read().decode(errors="replace")[:300]
                print(f"HTTP {h.code} ({model}): {govde}", flush=True)
                if h.code == 429 and model_sira + 1 < len(MODELLER) and ("day" in govde.lower() or "quota" in govde.lower()):
                    model_sira += 1          # günlük sınır doldu: sıradaki modele geç
                elif h.code in (401, 403, 404) and model_sira + 1 < len(MODELLER):
                    model_sira += 1
                else:
                    time.sleep(30 * (deneme + 1))
            except (urllib.error.URLError, ValueError, TimeoutError) as h:
                print(f"Hata ({model}): {h}", flush=True)
                if "HTTP 404" in str(h) and model_sira + 1 < len(MODELLER):
                    model_sira += 1          # model bulunamadı: sıradakini dene
                    continue
                art_arda_hata[0] += 1
                if art_arda_hata[0] >= 6:
                    sys.exit("Üst üste 6 hata: deneme durduruldu.")
                time.sleep(10)
        else:
            hatalar.append([g["kod"] for g in paket])
        time.sleep(ARA)
    kaydet(sonuc, kullanim, hatalar)
    print(f"Bitti: {len(sonuc)}/{len(gonderiler)} gönderi okundu, {kullanim}")


if __name__ == "__main__":
    main()
