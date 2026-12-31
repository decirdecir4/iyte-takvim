"""Sistemdeki üniversiteler. Yeni üniversite eklemek için:

 1. Aşağıdaki listeye bir satır ekle.
 2. veri/<slug>/topluluklar.tsv dosyasını oluştur (hesap, ad, son_gonderi; sekmeyle ayrılmış).
 3. İsteğe bağlı: logolar/<slug>.svg (yoksa kısaltması görünür).
 Sayfası ilk taramasından sonra topluluktakvimi.com/<slug> adresinde kendiliğinden açılır. Yeni üniversiteler
 listedeki sırayla, günde en fazla 150 hesap olacak kadar katılır (cek_diger.py: YENI_HESAP).

rozet: logo yokken küçük kutuda görünen kısaltma (yoksa kisa).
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
    {"slug": "odtu", "kisa": "ODTÜ", "ad": "Orta Doğu Teknik Üniversitesi", "sehir": "Ankara", "ara": "metu middle east technical university",
     "renk": {"ana": ("#b91c1c", "#d26e6e"), "acik": ("#ce6060", "#e09a9a"), "koyu": ("#941616", "#ac5a5a")}, "ornek": "#b91c1c"},
    {"slug": "bogazici", "kisa": "Boğaziçi", "rozet": "BOUN", "ad": "Boğaziçi Üniversitesi", "sehir": "İstanbul", "ara": "boun bü bogazici university",
     "renk": {"ana": ("#1d6fb8", "#5392c9"), "acik": ("#619acd", "#87b3d9"), "koyu": ("#175993", "#4478a5")}, "ornek": "#1d6fb8"},
    {"slug": "ytu", "kisa": "YTÜ", "ad": "Yıldız Teknik Üniversitesi", "sehir": "İstanbul", "ara": "yildiz technical university",
     "renk": {"ana": ("#96700f", "#a98a3a"), "acik": ("#b69b57", "#c3ad75"), "koyu": ("#785a0c", "#8b7130")}, "ornek": "#96700f"},
    {"slug": "itu", "kisa": "İTÜ", "ad": "İstanbul Teknik Üniversitesi", "sehir": "İstanbul", "ara": "istanbul technical university",
     "renk": {"ana": ("#164e73", "#6f91a8"), "acik": ("#5c839d", "#9ab2c2"), "koyu": ("#123e5c", "#5b778a")}, "ornek": "#164e73"},
    {"slug": "khas", "kisa": "Kadir Has", "rozet": "KHAS", "ad": "Kadir Has Üniversitesi", "sehir": "İstanbul", "ara": "khas kadir has university",
     "renk": {"ana": ("#0e7490", "#4895ab"), "acik": ("#569eb1", "#7fb5c4"), "koyu": ("#0b5d73", "#3b7a8c")}, "ornek": "#0e7490"},
    {"slug": "abu", "kisa": "ABÜ", "ad": "Ankara Bilim Üniversitesi", "sehir": "Ankara", "ara": "ankara science university",
     "renk": {"ana": ("#7c3aed", "#a375f2"), "acik": ("#a375f2", "#bf9ef6"), "koyu": ("#632ebe", "#8660c6")}, "ornek": "#7c3aed"},
    {"slug": "mef", "kisa": "MEF", "ad": "MEF Üniversitesi", "sehir": "İstanbul", "ara": "mef university",
     "renk": {"ana": ("#be1e6b", "#d46a9d"), "acik": ("#d26297", "#e197ba"), "koyu": ("#981856", "#ae5781")}, "ornek": "#be1e6b"},
    {"slug": "ozyegin", "kisa": "Özyeğin", "rozet": "ÖZÜ", "ad": "Özyeğin Üniversitesi", "sehir": "İstanbul", "ara": "özü ozu ozyegin university",
     "renk": {"ana": ("#8e1a4f", "#bd7a99"), "acik": ("#b05f84", "#d1a2b8"), "koyu": ("#72153f", "#9b647d")}, "ornek": "#8e1a4f"},
    {"slug": "yeditepe", "kisa": "Yeditepe", "rozet": "YÜ", "ad": "Yeditepe Üniversitesi", "sehir": "İstanbul", "ara": "yeditepe university",
     "renk": {"ana": ("#15803d", "#489c68"), "acik": ("#5ba677", "#7fba95"), "koyu": ("#116631", "#3b8055")}, "ornek": "#15803d"},
    {"slug": "sabanci", "kisa": "Sabancı", "rozet": "SÜ", "ad": "Sabancı Üniversitesi", "sehir": "İstanbul", "ara": "su sabanci university",
     "renk": {"ana": ("#4f46e5", "#847eed"), "acik": ("#847eed", "#a9a5f2"), "koyu": ("#3f38b7", "#6c67c2")}, "ornek": "#4f46e5"},
    {"slug": "gtu", "kisa": "GTÜ", "ad": "Gebze Teknik Üniversitesi", "sehir": "Kocaeli", "ara": "gebze technical university",
     "renk": {"ana": ("#0f766e", "#4d9a94"), "acik": ("#579f9a", "#82b8b4"), "koyu": ("#0c5e58", "#3f7e79")}, "ornek": "#0f766e"},
    {"slug": "bilkent", "kisa": "Bilkent", "rozet": "BİL", "ad": "Bilkent Üniversitesi", "sehir": "Ankara", "ara": "ihsan doğramacı bilkent university",
     "renk": {"ana": ("#2563eb", "#789ef3"), "acik": ("#6692f1", "#a0bbf7"), "koyu": ("#1e4fbc", "#6282c7")}, "ornek": "#2563eb"},
    {"slug": "koc", "kisa": "Koç", "rozet": "KÜ", "ad": "Koç Üniversitesi", "sehir": "İstanbul", "ara": "ku koc university",
     "renk": {"ana": ("#9f1239", "#c36c84"), "acik": ("#bc5974", "#d598a9"), "koyu": ("#7f0e2e", "#a0596c")}, "ornek": "#9f1239"},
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
