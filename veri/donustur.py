"""[ESKİ ARAÇ] veri/ham.jsonl + veri/kuyruk_tekil.tsv → veri/gonderiler.json (tarayıcıdan okunan açıklamalar için)."""
import json
import sys
from datetime import datetime
from pathlib import Path

D = Path(__file__).resolve().parent
# ESKİ: yalnızca tarayıcıyla toplanan ilk veri içindi. Otomatik sistem (guncelle.py) devreye girdikten
# sonra çalıştırılırsa Apify'dan gelen gönderileri siler; bu yüzden durum.json varsa durur.
if (D / "durum.json").exists() and "--zorla" not in sys.argv:
    sys.exit("donustur.py eski bir araç; otomatik sistem devrede (veri/durum.json var). Gerekirse --zorla ile çalıştır.")
ADLAR = {
 "ieeeiyte": "IEEE İYTE", "iyte_inovasyon": "İYTE İnovasyon", "iytehaydos": "İYTE Hayvan Dostları",
 "iztech.yabito": "İYTE Yaşam Bilimleri (YABİTO)", "iytemuzik": "İYTE Müzik", "iytesinema": "İYTE Sinema",
 "iytegirisim": "İYTE Global Girişim", "radiohightech": "RadioHighTech", "iyteoyunculari": "İYTE Tiyatro",
 "iyte_yazilim": "İYTE Yazılım", "iyteddst": "İYTE Dağcılık ve Doğa Sporları", "iyteyapi": "İYTE Yapı (İYAP)",
 "iyte_tasarim": "İYTE Tasarım", "iztechastronomy": "İYTE Astronomi", "iyte_hdt": "İYTE Halk Dansları",
 "iyte_ddt": "İYTE Dünya Dansları", "gdgoncampusiztech": "GDG on Campus IZTECH", "iyteches": "İYTE ChES",
 "iztech_chem": "İYTE Kimya", "iztechracing": "IZTECH Racing", "iytesat": "İYTE SAT (Sualtı)", "iyteadt": "İYTE ADT",
 "iztechquantum": "Quantum IZTECH", "iztechphysicsociety": "IZTECH Physics Society",
 "iyteturkjaponkulturu": "İYTE Türk Japon Kültür", "iztechcaracals": "IZTECH Caracals", "iytembt": "İYTE Malzeme Bilimi (MBT)",
 "iytevoleybol": "İYTE Voleybol", "iztech.cybersec": "IZTECH CyberSec", "cevreiyte": "İYTE Çevre Mühendisliği",
 "iytenerjitoplulugu": "İYTE Enerji (İYTEEN)", "iztechmath": "İYTE Matematik", "iztech_bike": "İYTE Bisiklet",
 "iytesatranc": "İYTE Satranç", "tog.iyte": "İYTE Toplum Gönüllüleri", "iytedusunce": "İYTE Düşünce",
 "iztechmun": "IZTECH MUN", "iytepolifoni": "İYTE Polifoni", "iyte.edebiyattoplulugu": "İYTE Edebiyat",
 "ecomotion_iyte": "İYTE Ecomotion", "ufb.iyte": "1907 ÜNİFEB İYTE", "iyte_blockchain": "İYTE Blockchain",
 "vortech.ultimate": "Vortech Ultimate Frisbee", "iztechfoodengsociety": "IZTECH Food Engineering Society",
 "iyteinsanvemedeniyet": "İnsan ve Medeniyet", "ihatech_iyte": "İHATECH", "iyteekot": "İYTE EKOT",
 "iytegencyesilay": "İYTE Genç Yeşilay", "avrupacalismalaritoplulugu": "İYTE Avrupa Çalışmaları",
}
hesap = {}
for satir in (D / "kuyruk_tekil.tsv").read_text(encoding="utf-8").splitlines():
    kod, profil, sahip, _ = satir.split("\t")
    hesap[kod] = (profil, sahip)
gonderiler = {}
for satir in (D / "ham.jsonl").read_text(encoding="utf-8").splitlines():
    k = json.loads(satir)
    profil, sahip = hesap[k["kod"]]
    zaman = datetime.fromisoformat(k["zaman"] + ":00+00:00").timestamp()
    gonderiler[k["kod"]] = {
        "hesap": profil, "hesap_adi": ADLAR.get(profil, profil), "kod": k["kod"], "zaman": int(zaman),
        "aciklama": k["metin"], "baglanti": f"https://www.instagram.com/{sahip}/p/{k['kod']}/",
    }
cikti = {"gonderiler": gonderiler, "hesaplar": {h.strip(): ADLAR.get(h.strip(), h.strip())
         for h in (D.parent / "topluluklar.txt").read_text(encoding="utf-8").split()}}
(D / "gonderiler.json").write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(gonderiler), "gönderi → veri/gonderiler.json")
