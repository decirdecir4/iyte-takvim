"""Deneme: gönderi açıklamalarını GitHub Models'taki bir LLM'e okutup kurallarla karşılaştırmak için.

Yalnızca GitHub Actions'ta "LLM denemesi" iş akışıyla çalışır (GITHUB_TOKEN, models: read izni).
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

KOK = Path(__file__).resolve().parent
TR = timezone(timedelta(hours=3))
ADRES = "https://models.github.ai/inference/chat/completions"
MODELLER = [m for m in os.environ.get("LLM_MODELLER", "openai/gpt-4.1-mini,openai/gpt-4o-mini").split(",") if m]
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


def iste(model, gonderiler, token):
    metin = "\n\n".join(
        f"### kod: {g['kod']}\ntopluluk: {g.get('hesap_adi') or g['hesap']}\n"
        f"gönderi tarihi: {datetime.fromtimestamp(g['zaman'], TR).strftime('%Y-%m-%d (%A)')}\n"
        f"açıklama:\n{(g.get('aciklama') or '')[:1500]}"
        for g in gonderiler)
    govde = json.dumps({
        "model": model, "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": SISTEM}, {"role": "user", "content": metin}],
    }).encode()
    istek = urllib.request.Request(ADRES, data=govde, method="POST", headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json",
        "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(istek, timeout=120) as y:
        ham = y.read().decode("utf-8", errors="replace")
    try:
        cevap = json.loads(ham)
        icerik = (cevap["choices"][0]["message"]["content"] or "").strip()
        if icerik.startswith("```"):  # ```json ... ``` sarmalı
            icerik = icerik.split("\n", 1)[1].rsplit("```", 1)[0]
        return json.loads(icerik).get("sonuclar", []), cevap.get("usage", {})
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as h:
        raise ValueError(f"çözülemedi: {h}; ham cevap: {ham[:400]!r}")


def kaydet(sonuc, kullanim, hatalar):
    (KOK / "llm_sonuc.json").write_text(json.dumps(
        {"sonuclar": sonuc, "kullanim": kullanim, "okunamayan": hatalar, "turler": TURLER},
        ensure_ascii=False, indent=1), "utf-8")


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN yok: bu betik GitHub Actions'ta çalışır.")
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
                if h.code == 429 and model_sira + 1 < len(MODELLER) and "day" in govde.lower():
                    model_sira += 1          # günlük sınır doldu: sıradaki modele geç
                elif h.code in (401, 403, 404) and model_sira + 1 < len(MODELLER):
                    model_sira += 1
                else:
                    time.sleep(30 * (deneme + 1))
            except (urllib.error.URLError, ValueError, TimeoutError) as h:
                print(f"Hata ({model}): {h}", flush=True)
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
