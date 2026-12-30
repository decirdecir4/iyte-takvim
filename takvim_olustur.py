#!/usr/bin/env python3
"""
Üniversitelerin etkinlikleri → site/ klasörü:
  site/index.html                 bütün üniversiteler bir arada
  site/<slug>/index.html          tek üniversitenin takvimi (topluluktakvimi.com/iyte gibi)
  site/universiteler/index.html   üniversite arama sayfası
Her takvimin yanında bir etkinlikler.ics durur.

.ics dosyasını Google Takvim / Apple Takvim / Outlook'a içe aktarabilirsin.
"""
import json
import re
import shutil
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

from universiteler import ANA_RENK, BY_SLUG, UNIVERSITELER, adlar, dizin, takip, tema_css

KOK = Path(__file__).resolve().parent
SITE = KOK / "site"
# Türkçe harf, benzediği harfin hemen ardından gelir ("Özyeğin", "Orta Doğu"dan sonra)
TR_SIRA = {ord(k): v + "~" for k, v in zip("ÇĞİÖŞÜçğıöşü", "CGIOSUcghosu")}

# Açıklamalardaki telefon numaraları sitede yayımlanmaz
TELEFON = re.compile(r"(?<!\d)(?:\+?90[\s.-]*)?\(?0?\s*5\d{2}\)?[\s.-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}(?!\d)")


def telefon_gizle(metin):
    return TELEFON.sub("[telefon gizlendi]", metin or "")


from llm_tur import TUR_RENK, SURUM, baslik_onar, sozluk_kur  # noqa: E402
from tekrar import birlestir, kisa_ad, universiteler_arasi


def ics_kacis(s):
    return (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics_yaz(etkinlikler, yol, ad):
    satirlar = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//iyte-takvim//TR", "CALSCALE:GREGORIAN",
                f"X-WR-CALNAME:{ad} Topluluk Etkinlikleri", "X-WR-TIMEZONE:Europe/Istanbul"]
    damga = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    for e in etkinlikler:
        d = datetime.fromisoformat(e["tarih"])
        satirlar += ["BEGIN:VEVENT", f"UID:{e['id']}@iyte-takvim", f"DTSTAMP:{damga}"]
        if e.get("saat"):
            s, dk = map(int, e["saat"].split(":"))
            bas = d.replace(hour=s, minute=dk)
            if e.get("bitis"):
                bs, bdk = map(int, e["bitis"].split(":"))
                bit = d.replace(hour=bs, minute=bdk)
                if bit <= bas:
                    bit += timedelta(days=1)
            else:
                bit = bas + timedelta(hours=2)
            satirlar += [f"DTSTART;TZID=Europe/Istanbul:{bas:%Y%m%dT%H%M%S}",
                         f"DTEND;TZID=Europe/Istanbul:{bit:%Y%m%dT%H%M%S}"]
        else:
            satirlar += [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}"]
        on_ek = "⏳ Son tarih: " if e["tur"] == "son-tarih" else ""
        satirlar += [f"SUMMARY:{ics_kacis(on_ek + e['hesap_adi'] + ' – ' + e['baslik'])}",
                     f"DESCRIPTION:{ics_kacis(e['aciklama'][:800] + chr(10) + chr(10) + (e.get('baglanti') or ''))}",
                     f"URL:{e.get('baglanti') or ''}"]
        if e.get("yer"):
            satirlar.append(f"LOCATION:{ics_kacis(e['yer'])}")
        satirlar.append("END:VEVENT")
    satirlar.append("END:VCALENDAR")
    yol.write_text("\r\n".join(satirlar) + "\r\n", encoding="utf-8")


def hazir_universiteler():
    """En az bir kez taranmış üniversiteler. Yeni eklenenin sayfası ilk taramadan sonra açılır."""
    return [u for u in UNIVERSITELER if (dizin(u["slug"]) / "gonderiler.json").exists()]


def logo_yolu(slug):
    """Sitedeki logo adresi; logolar/<slug>.svg yoksa None (sayfada kısaltma görünür)."""
    return f"/logolar/{slug}.svg" if slug and (KOK / "logolar" / f"{slug}.svg").exists() else None


def yuk_hazirla(u, turler, sozluk):
    """Bir üniversitenin sayfasına gömülecek veri."""
    d = dizin(u["slug"])
    oku = lambda ad, yoksa: json.loads((d / ad).read_text(encoding="utf-8")) if (d / ad).exists() else yoksa
    veri = oku("etkinlikler.json", {"etkinlikler": []})
    etkinlikler = veri["etkinlikler"]
    # Her etkinliğin ilk görüldüğü gün: "Son eklenenler" sekmesi buna bakar
    bugun = (veri.get("olusturulma") or "")[:10]
    ilk = oku("ilk_gorulme.json", {})
    ilk_tarama = not ilk  # üniversitenin ilk taramasında birikmiş bir aylık etkinlik "yeni eklendi" sayılmasın
    ad = adlar(u["slug"])
    for e in etkinlikler:
        t = turler.get(e["id"]) or {}
        if t.get("surum") != SURUM:
            t = {}  # eski tür listesinden kalma: yeniden sınıflandırılana kadar türsüz
        e["etkinlik_turu"] = t.get("tur")  # Gemini'nin verdiği tür (yoksa None)
        e["kural_baslik"] = e["baslik"]
        e["baslik"] = baslik_onar(t.get("baslik"), sozluk) or e["baslik"]
        e["aciklama"] = telefon_gizle(e["aciklama"])
        if e["hesap"] in ad:
            e["hesap_adi"] = ad[e["hesap"]]["ad"]
            e["kisa"] = ad[e["hesap"]]["kisa"]
        anahtar = f'{e["hesap"]}|{e["tarih"]}|{e["saat"] or ""}'
        e["eklenme"] = ilk.get(e["id"]) or ilk.get(anahtar) or (e["gonderi_tarihi"] if ilk_tarama else bugun)
        ilk.setdefault(e["id"], e["eklenme"])
        ilk.setdefault(anahtar, e["eklenme"])
    # id'ler birleşmeden önce toplanır: hatırlatma gönderileri "etkinlik değil" diye kenara konmuş sayılmasın
    etkinlikli_kodlar = {e["id"][:-11] for e in etkinlikler}
    ham_sayi = len(etkinlikler)
    etkinlikler = birlestir(etkinlikler)  # aynı etkinliğin hatırlatma gönderileri tek etkinlikte toplanır
    for e in etkinlikler:
        e.pop("kural_baslik", None)
        for g in e.get("gonderiler", []):
            g["aciklama"] = g["aciklama"][:500]
    (d / "ilk_gorulme.json").write_text(json.dumps(ilk, ensure_ascii=False, indent=0), encoding="utf-8")

    # Son taramanın özeti: kaç profil, kaç yeni gönderi, hangileri etkinlik değildi (kenara konanlar)
    t, tarama = oku("son_tarama.json", None), None
    if t:
        gonderiler = oku("gonderiler.json", {"gonderiler": {}})["gonderiler"]
        kenara = [{"hesap": gonderiler[k]["hesap"], "hesap_adi": ad.get(gonderiler[k]["hesap"], {}).get("ad", gonderiler[k]["hesap_adi"]),
                   "metin": telefon_gizle(gonderiler[k]["aciklama"].split("\n")[0])[:90], "baglanti": gonderiler[k]["baglanti"]}
                  for k in t["kodlar"] if k in gonderiler and k not in etkinlikli_kodlar]
        tarama = {"tarih": t["tarih"], "profil": t["profil"], "yeni_gonderi": len(t["kodlar"]), "kenara": kenara}
    print(f"{u['kisa']}: {len(etkinlikler)} etkinlik" + (f" ({ham_sayi - len(etkinlikler)} tekrar duyuru birleşti)" if ham_sayi > len(etkinlikler) else ""))
    return {
        "site": {"slug": u["slug"], "kisa": u["kisa"], "ad": u["ad"]},
        "olusturulma": veri.get("olusturulma"),
        "turler": TUR_RENK,  # etkinlik türü → renk (filtre sırası da bu)
        "hesaplar": {h: ad.get(h, {"ad": a, "kisa": []}) for h, a in veri.get("hesaplar", {}).items()},
        "etkinlikler": etkinlikler,
        "bugun": bugun,
        "tarama": tarama,
    }


def hepsini_birlestir(yukler):
    """Ana sayfanın verisi: bütün üniversiteler. Topluluk adlarına üniversite eklenir ("IEEE Topluluğu · DEÜ")."""
    hesaplar, etkinlikler, taramalar = {}, {}, []
    for y in yukler:
        kisa = y["site"]["kisa"]
        ekle = lambda ad: f"{ad} · {kisa}"
        for h, v in y["hesaplar"].items():
            hesaplar.setdefault(h, {"ad": ekle(v["ad"]), "kisa": v["kisa"]})
        for e in y["etkinlikler"]:
            # Aynı gönderi iki üniversitede de varsa tek etkinlik olur, ikisinin filtresinde de çıkar
            yeni = {**e, "hesap_adi": ekle(e["hesap_adi"]), "uniler": []}
            if e.get("hesap_adlari"):
                yeni["hesap_adlari"] = [ekle(ad) for ad in e["hesap_adlari"]]
                yeni["hesap_adi"] = kisa_ad(yeni["hesap_adlari"])
            if e.get("gonderiler"):
                yeni["gonderiler"] = [{**g, "hesap_adi": ekle(g["hesap_adi"])} for g in e["gonderiler"]]
            etkinlikler.setdefault(e["id"], yeni)["uniler"].append(y["site"]["slug"])
        if y["tarama"]:
            taramalar.append({**y["tarama"], "kenara": [{**k, "hesap_adi": ekle(k["hesap_adi"])} for k in y["tarama"]["kenara"]]})
    birlesik = universiteler_arasi(etkinlikler.values())  # birçok üniversitenin duyurduğu aynı program yığılmasın
    for e in birlesik:
        for g in e.get("gonderiler", []):
            g["aciklama"] = g["aciklama"][:500]
    son = max((t["tarih"] for t in taramalar), default=None)
    guncel = [t for t in taramalar if t["tarih"] == son]
    return {
        "site": {"slug": "", "kisa": "Üniversite", "ad": "Bütün üniversiteler"},
        "olusturulma": max((y["olusturulma"] or "" for y in yukler), default=None),
        "turler": TUR_RENK,
        "hesaplar": hesaplar,
        "universiteler": sorted(({"slug": u["slug"], "kisa": u["kisa"], "ad": u["ad"], "renk": u["ornek"], "rozet": u.get("rozet"), "logo": logo_yolu(u["slug"])}
                                 for u in (BY_SLUG[y["site"]["slug"]] for y in yukler)), key=lambda u: u["ad"].translate(TR_SIRA)),
        "etkinlikler": birlesik,
        "bugun": max((y["bugun"] for y in yukler), default=None),
        "tarama": {"tarih": son, "profil": sum(t["profil"] for t in guncel), "yeni_gonderi": sum(t["yeni_gonderi"] for t in guncel),
                   "kenara": [k for t in guncel for k in t["kenara"]]} if guncel else None,
    }


def doldur(sablon, degerler):
    for k, v in degerler.items():
        if k not in sablon:
            raise ValueError(f"şablonda {k} yok")
        sablon = sablon.replace(k, v)
    return sablon


def json_gom(veri):
    return json.dumps(veri, ensure_ascii=False).replace("</", "<\\/")


def sayfa_yaz(yuk, renk, klasor):
    s = yuk["site"]
    logo = logo_yolu(s["slug"])
    metin = doldur((KOK / "sablon.html").read_text(encoding="utf-8"), {
        "__BASLIK__": escape(f"{s['kisa']} Topluluk Etkinlik Takvimi"),
        "__OZET__": escape(f"{s['ad']} topluluklarının etkinlikleri tek takvimde: konser, atölye, söyleşi, film gösterimi ve daha fazlası. Her gün güncellenir."),
        "__LOGO__": f'<span class="logo"><img src="{logo}" alt="{escape(s["ad"])} logosu"></span>' if logo else "",
        "__KISA__": escape(s["kisa"]),
        "/*__TEMA__*/": tema_css(renk),
        "/*__VERI__*/null": json_gom(yuk),
    })
    klasor.mkdir(parents=True, exist_ok=True)
    (klasor / "index.html").write_text(metin, encoding="utf-8")
    ics_yaz(yuk["etkinlikler"], klasor / "etkinlikler.ics", s["kisa"])


def universiteler_sayfasi(yukler, klasor):
    """Arama sayfası; stil ve arka plan sablon.html'den alınır ki tek yerde dursun."""
    takvim = (KOK / "sablon.html").read_text(encoding="utf-8")
    bugun = max((y["bugun"] or "" for y in yukler), default="")
    liste = [{**{k: BY_SLUG[y["site"]["slug"]][k] for k in ("slug", "kisa", "ad", "sehir", "ara", "ornek")},
              "rozet": BY_SLUG[y["site"]["slug"]].get("rozet"), "logo": logo_yolu(y["site"]["slug"]), "topluluk": len(y["hesaplar"]), "yaklasan": sum(e["tarih"] >= bugun for e in y["etkinlikler"])} for y in yukler]
    # Listeye eklenmiş ama ilk taraması bitmemiş üniversiteler "Yakında" diye görünür, tıklanmaz
    hazir = {x["slug"] for x in liste}
    liste += [{**{k: u[k] for k in ("slug", "kisa", "ad", "sehir", "ara", "ornek")}, "rozet": u.get("rozet"), "logo": logo_yolu(u["slug"]),
               "topluluk": len(takip(u["slug"])), "bekliyor": True} for u in UNIVERSITELER if u["slug"] not in hazir]
    klasor.mkdir(parents=True, exist_ok=True)
    (klasor / "index.html").write_text(doldur((KOK / "sablon_universiteler.html").read_text(encoding="utf-8"), {
        "/*__STIL__*/": re.search(r"<style>(.*?)</style>", takvim, re.S).group(1).replace("/*__TEMA__*/", tema_css(ANA_RENK)),
        "<!--__EBRU__-->": re.search(r'<svg id="ebru".*?</svg>', takvim, re.S).group(0),
        "<!--__SAYAC__-->": re.search(r"<!-- Ziyaret sayacı.*?</script>", takvim, re.S).group(0),
        "/*__LISTE__*/[]": json_gom(liste),
    }), encoding="utf-8")


def main(site=SITE):
    uniler = hazir_universiteler()
    tur_yol = KOK / "veri" / "llm_tur.json"
    turler = json.loads(tur_yol.read_text(encoding="utf-8")) if tur_yol.exists() else {}
    sozluk = sozluk_kur(g.get("aciklama") for u in uniler for g in
                        json.loads((dizin(u["slug"]) / "gonderiler.json").read_text(encoding="utf-8"))["gonderiler"].values())
    yukler = [yuk_hazirla(u, turler, sozluk) for u in uniler]
    for u, y in zip(uniler, yukler):
        sayfa_yaz(y, u["renk"], site / u["slug"])
    sayfa_yaz(hepsini_birlestir(yukler), ANA_RENK, site)
    universiteler_sayfasi(yukler, site / "universiteler")
    (site / "logolar").mkdir(exist_ok=True)
    for f in (KOK / "logolar").glob("*.svg"):
        shutil.copyfile(f, site / "logolar" / f.name)
    (site / ".nojekyll").write_text("")
    print(f"Site hazır: ana sayfa + {', '.join('/' + u['slug'] for u in uniler)} + /universiteler")


if __name__ == "__main__":
    main()
