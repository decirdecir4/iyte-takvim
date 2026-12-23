#!/usr/bin/env python3
"""
veri/etkinlikler.json → takvim.html (tek dosya, çevrimdışı açılır) + etkinlikler.ics

.ics dosyasını Google Takvim / Apple Takvim / Outlook'a içe aktarabilirsin.
"""
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

KOK = Path(__file__).resolve().parent

KATEGORILER = [
    ("Teknik & Bilim", "#3a7be6", """iyte_inovasyon iytehaydos ieeeiyte iztech.yabito bescoiztech iyte_yazilim
        iyteyapi iyte_tasarim iztechastronomy gdgoncampusiztech iyteches iztech_chem iztechracing iytesat
        iytehavk iztechquantum iztechphysicsociety iztechneuro iytembt iztech.cybersec iytenerjitoplulugu
        iztechmath iytewib iztechops iztech_rise iytebiltet iztechnextgen ecomotion_iyte iyte_blockchain
        iztechfoodengsociety iztechnova hsdiyte ihatech_iyte makerssocietyiztech iztechuzaerospace
        iytekalite iztechtudat iyte.esut iztechcaracals""".split()),
    ("Sanat & Kültür", "#f0843a", """iytemuzik iytesinema radiohightech iyteoyunculari iyte_hdt tedxiyte_
        iyteturkjaponkulturu iyte__kat iytebkfk iyteanthropo iyte.gastronomi iytedusunce iytepolifoni
        iyte.edebiyattoplulugu iztechhandcraft iyte_mimarliktoplulugu iyte.tango iyteinsanvemedeniyet
        iytekorekultur iytemuzikbilim tarih_toplulugu_iyte iyte_sehirciliktoplulugu""".split()),
    ("Spor & Doğa", "#2a9d5c", """iyteddst iyte_ddt iyteyelken iytevoleybol iztech_bike iyte.kosutoplulugu
        cengaver.rover iytesatranc iytefutbol iyte_taekwondo iyte_espor iyte_kickboks iyte_tenis iyteyuzme
        avciiyte iyteatletizm iztechesports vortech.ultimate iyteokculuk iytewindsurf iytedat""".split()),
    ("Sosyal, Kariyer & Diğer", "#a15ae6", []),
]


# Açıklamalardaki telefon numaraları sitede yayımlanmaz
TELEFON = re.compile(r"(?<!\d)(?:\+?90[\s.-]*)?\(?0?\s*5\d{2}\)?[\s.-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}(?!\d)")


def telefon_gizle(metin):
    return TELEFON.sub("[telefon gizlendi]", metin or "")


from llm_tur import TUR_RENK, SURUM, baslik_onar, sozluk_kur  # noqa: E402


def kategori(hesap):
    for ad, renk, hesaplar in KATEGORILER[:-1]:
        if hesap in hesaplar:
            return ad
    return KATEGORILER[-1][0]


def ics_kacis(s):
    return (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics_yaz(etkinlikler, yol):
    satirlar = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//iyte-takvim//TR", "CALSCALE:GREGORIAN",
                "X-WR-CALNAME:İYTE Topluluk Etkinlikleri", "X-WR-TIMEZONE:Europe/Istanbul"]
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


def main():
    veri = json.loads((KOK / "veri" / "etkinlikler.json").read_text(encoding="utf-8"))
    etkinlikler = veri["etkinlikler"]
    # Her etkinliğin ilk görüldüğü gün: "Bugün eklenenler" sekmesi buna bakar
    bugun = (veri.get("olusturulma") or "")[:10]
    ilk_yol = KOK / "veri" / "ilk_gorulme.json"
    ilk = json.loads(ilk_yol.read_text(encoding="utf-8")) if ilk_yol.exists() else {}
    from topluluk_adlari import adlar
    ad = adlar()
    tur_yol = KOK / "veri" / "llm_tur.json"
    turler = json.loads(tur_yol.read_text(encoding="utf-8")) if tur_yol.exists() else {}
    g_yol = KOK / "veri" / "gonderiler.json"
    tum = json.loads(g_yol.read_text(encoding="utf-8"))["gonderiler"].values() if g_yol.exists() else []
    sozluk = sozluk_kur(g.get("aciklama") for g in tum)
    for e in etkinlikler:
        e["kategori"] = kategori(e["hesap"])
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
        e["eklenme"] = ilk.get(e["id"]) or ilk.get(anahtar) or bugun
        ilk.setdefault(e["id"], e["eklenme"])
        ilk.setdefault(anahtar, e["eklenme"])
    # Aynı etkinliğin hatırlatma gönderileri tek etkinlikte toplanır
    from tekrar import birlestir
    ham_sayi = len(etkinlikler)
    # id'ler birleşmeden önce toplanır: hatırlatma gönderileri "etkinlik değil" diye kenara konmuş sayılmasın
    etkinlikli_kodlar = {e["id"][:-11] for e in etkinlikler}
    etkinlikler = birlestir(etkinlikler)
    for e in etkinlikler:
        e.pop("kural_baslik", None)
        for g in e.get("gonderiler", []):
            g["aciklama"] = g["aciklama"][:500]
    if ham_sayi > len(etkinlikler):
        print(f"{ham_sayi - len(etkinlikler)} tekrar duyuru aynı etkinliğe eklendi")
    ilk_yol.write_text(json.dumps(ilk, ensure_ascii=False, indent=0), encoding="utf-8")

    # Son taramanın özeti: kaç profil, kaç yeni gönderi, hangileri etkinlik değildi (kenara konanlar)
    tarama = None
    t_yol = KOK / "veri" / "son_tarama.json"
    if t_yol.exists():
        t = json.loads(t_yol.read_text(encoding="utf-8"))
        gonderiler = json.loads((KOK / "veri" / "gonderiler.json").read_text(encoding="utf-8"))["gonderiler"]
        kenara = [{"hesap": gonderiler[k]["hesap"], "hesap_adi": ad.get(gonderiler[k]["hesap"], {}).get("ad", gonderiler[k]["hesap_adi"]),
                   "metin": telefon_gizle(gonderiler[k]["aciklama"].split("\n")[0])[:90], "baglanti": gonderiler[k]["baglanti"]}
                  for k in t["kodlar"] if k in gonderiler and k not in etkinlikli_kodlar]
        tarama = {"tarih": t["tarih"], "profil": t["profil"], "yeni_gonderi": len(t["kodlar"]), "kenara": kenara}
    yuk = {
        "olusturulma": veri.get("olusturulma"),
        "kategoriler": {ad: renk for ad, renk, _ in KATEGORILER},
        "turler": TUR_RENK,  # etkinlik türü → renk (filtre sırası da bu)
        "hesaplar": {h: ad.get(h, {"ad": a, "kisa": []}) for h, a in veri.get("hesaplar", {}).items()},
        "etkinlikler": etkinlikler,
        "bugun": bugun,
        "tarama": tarama,
    }
    json_metin = json.dumps(yuk, ensure_ascii=False).replace("</", "<\\/")
    sablon = (KOK / "sablon.html").read_text(encoding="utf-8")
    (KOK / "takvim.html").write_text(sablon.replace("/*__VERI__*/null", json_metin), encoding="utf-8")
    ics_yaz(etkinlikler, KOK / "etkinlikler.ics")
    print(f"{len(etkinlikler)} etkinlik → takvim.html ve etkinlikler.ics")


if __name__ == "__main__":
    main()
