"""Sistemdeki üniversiteler. Yeni üniversite eklemek için:

 1. Aşağıdaki listeye bir satır ekle.
 2. veri/<slug>/topluluklar.tsv dosyasını oluştur (hesap, ad, son_gonderi; sekmeyle ayrılmış).
 3. İsteğe bağlı: logolar/<slug>.svg (yoksa kısaltması görünür).
 İlk gece taramasından sonra sayfası topluluktakvimi.com/<slug> adresinde kendiliğinden açılır.

renk: sayfanın teması, (açık tema, koyu tema). ana = yazı/çerçeve/düğme, acik ve koyu = geçişin iki ucu.
İYTE'nin renkleri sablon.html'deki varsayılan renklerdir. Etkinlik türlerinin renkleri temadan bağımsızdır.
"""
import re
from functools import lru_cache
from pathlib import Path

KOK = Path(__file__).resolve().parent
VERI = KOK / "veri"

UNIVERSITELER = [
    {"slug": "iyte", "kisa": "İYTE", "ad": "İzmir Yüksek Teknoloji Enstitüsü", "sehir": "İzmir", "ara": "iztech izmir institute of technology",
     "renk": None, "ornek": "#d7192f"},
    {"slug": "deu", "kisa": "DEÜ", "ad": "Dokuz Eylül Üniversitesi", "sehir": "İzmir", "ara": "9 eylül dokuzeylul",
     "renk": {"ana": ("#0284c7", "#2ba3e0"), "acik": ("#38bdf8", "#6cc9f5"), "koyu": ("#0369a1", "#1b8ac4")}, "ornek": "#0ea5e9"},
    {"slug": "ege", "kisa": "Ege", "ad": "Ege Üniversitesi", "sehir": "İzmir", "ara": "eü egeuni",
     "renk": {"ana": ("#1e3a8a", "#6d8df0"), "acik": ("#3b5fc4", "#93abf7"), "koyu": ("#172554", "#4f6fd8")}, "ornek": "#1e3a8a"},
    {"slug": "ieu", "kisa": "İEÜ", "ad": "İzmir Ekonomi Üniversitesi", "sehir": "İzmir", "ara": "iue izmir university of economics",
     "renk": {"ana": ("#d9590b", "#f07a2a"), "acik": ("#fb8c3c", "#ffa766"), "koyu": ("#b84506", "#dd6412")}, "ornek": "#f97316"},
]
# Bütün üniversitelerin bir arada göründüğü ana sayfa: hiçbir üniversitenin rengi olmayan koyu gri
ANA_RENK = {"ana": ("#3a3f4a", "#8a92a3"), "acik": ("#646b7a", "#a9b0bf"), "koyu": ("#23262e", "#6d7586")}

BY_SLUG = {u["slug"]: u for u in UNIVERSITELER}


def dizin(slug):
    """İYTE'nin verisi ilk günden beri veri/ içinde durur, sonradan eklenenler veri/<slug>/ içinde."""
    return VERI if slug == "iyte" else VERI / slug


def tema_css(renk):
    if not renk:
        return ""
    ld = lambda k: f"light-dark({renk[k][0]},{renk[k][1]})"
    ton = lambda a, k: (f"light-dark(color-mix(in srgb,{renk['ana'][0]} {a}%,#fff),"
                        f"color-mix(in srgb,{renk['ana'][1]} {k}%,#1c1c1c))")
    return (f":root{{--red:{ld('ana')};--red2:{ld('acik')};--red3:{ld('koyu')};"
            f"--today:{ton(7, 20)};--hafta:{ton(4, 9)}}}")


@lru_cache(None)
def _tsv(slug):
    satirlar = (dizin(slug) / "topluluklar.tsv").read_text(encoding="utf-8").splitlines()[1:]
    return [tuple((s.split("\t") + ["", ""])[:3]) for s in satirlar if s.strip()]


def takip(slug):
    if slug == "iyte":
        return list(dict.fromkeys((KOK / "topluluklar.txt").read_text(encoding="utf-8").lower().split()))
    return [h for h, _, _ in _tsv(slug)]


def bilinen_son_gonderi(slug):
    return {h: s for h, _, s in _tsv(slug) if s}


def adlar(slug):
    """{hesap: {"ad": ..., "kisa": [...]}}. Addaki parantezli kısaltma aramada da kullanılır: "… (ADT)"."""
    if slug == "iyte":
        from topluluk_adlari import adlar as iyte_adlari
        return iyte_adlari()
    return {h: {"ad": ad, "kisa": [k for k in re.findall(r"\(([^)]+)\)", ad) if len(k) <= 12]} for h, ad, _ in _tsv(slug)}
