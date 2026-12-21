#!/usr/bin/env python3
"""
İYTE toplulukların Instagram hesaplarından son gönderileri çeker.

Her hesap için Instagram'ın herkese açık web profil uç noktasından son ~12
gönderi (açıklama, tarih, bağlantı) alınır ve veri/gonderiler.json dosyasında
biriktirilir. Daha önce çekilen gönderiler silinmez; yeni gelenler eklenir.

Kullanım:
    python3 cek.py                 # tüm topluluklar
    python3 cek.py ieeeiyte iytesinema   # sadece belirtilenler

Instagram oturumsuz isteklere sık sık 401/429 döner. Bu durumda kendi
tarayıcındaki Instagram oturumunun "sessionid" çerezini ortam değişkeni
olarak verebilirsin (bu çerez sadece senin bilgisayarında kalır):
    export IG_SESSIONID='...'
"""
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

KOK = Path(__file__).resolve().parent
LISTE = KOK / "topluluklar.txt"
CIKTI = KOK / "veri" / "gonderiler.json"

URL = "https://www.instagram.com/api/v1/users/web_profile_info/?username={}"
BASLIKLAR = {
    "x-ig-app-id": "936619743392459",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}


def profil_cek(kullanici):
    basliklar = dict(BASLIKLAR)
    sid = os.environ.get("IG_SESSIONID")
    if sid:
        basliklar["Cookie"] = f"sessionid={sid}"
    istek = urllib.request.Request(URL.format(kullanici), headers=basliklar)
    with urllib.request.urlopen(istek, timeout=30) as yanit:
        return json.loads(yanit.read().decode("utf-8"))


def gonderileri_ayikla(kullanici, veri):
    user = (veri.get("data") or {}).get("user") or {}
    ad = user.get("full_name") or kullanici
    kenarlar = (user.get("edge_owner_to_timeline_media") or {}).get("edges", [])
    sonuc = []
    for k in kenarlar:
        n = k.get("node", {})
        aciklama_kenar = (n.get("edge_media_to_caption") or {}).get("edges", [])
        aciklama = aciklama_kenar[0]["node"]["text"] if aciklama_kenar else ""
        sonuc.append({
            "hesap": kullanici,
            "hesap_adi": ad,
            "kod": n.get("shortcode"),
            "zaman": n.get("taken_at_timestamp"),
            "aciklama": aciklama,
            "gorsel": n.get("thumbnail_src") or n.get("display_url"),
            "baglanti": f"https://www.instagram.com/p/{n.get('shortcode')}/",
        })
    return ad, sonuc


def main():
    hesaplar = sys.argv[1:] or [
        s.strip().lstrip("@") for s in LISTE.read_text(encoding="utf-8").splitlines() if s.strip()
    ]
    CIKTI.parent.mkdir(parents=True, exist_ok=True)
    mevcut = json.loads(CIKTI.read_text(encoding="utf-8")) if CIKTI.exists() else {"gonderiler": {}, "hesaplar": {}}

    basarisiz = []
    for i, h in enumerate(hesaplar, 1):
        for deneme in range(3):
            try:
                ad, gonderiler = gonderileri_ayikla(h, profil_cek(h))
                mevcut["hesaplar"][h] = ad
                for g in gonderiler:
                    mevcut["gonderiler"][g["kod"]] = g
                print(f"[{i}/{len(hesaplar)}] @{h}: {len(gonderiler)} gönderi")
                break
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    print(f"[{i}/{len(hesaplar)}] @{h}: hesap bulunamadı")
                    break
                bekle = 60 * (deneme + 1)
                print(f"[{i}/{len(hesaplar)}] @{h}: HTTP {e.code}, {bekle} sn bekleniyor…")
                time.sleep(bekle)
            except Exception as e:  # ağ hatası vb.
                print(f"[{i}/{len(hesaplar)}] @{h}: hata ({e})")
                time.sleep(10)
        else:
            basarisiz.append(h)
        # Her çekimden sonra kaydet: yarıda kesilirse emek kaybolmaz
        CIKTI.write_text(json.dumps(mevcut, ensure_ascii=False, indent=1), encoding="utf-8")
        time.sleep(random.uniform(4, 8))

    print(f"\nToplam {len(mevcut['gonderiler'])} gönderi → {CIKTI.relative_to(KOK)}")
    if basarisiz:
        print("Çekilemeyenler (sonra tekrar dene):", " ".join(basarisiz))


if __name__ == "__main__":
    main()
