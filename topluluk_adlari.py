"""veri/topluluklar_sks.tsv (SKS listesi + Instagram eşleşmesi) → hesap: {ad, kisa} sözlüğü.

Arama, Instagram kullanıcı adına değil topluluğun adına ve bilinen kısaltmalarına göre yapılsın diye kullanılır.
"""
from pathlib import Path

KOK = Path(__file__).resolve().parent

# Bilinen kısaltmalar ve gayriresmî adlar (SKS tablosundaki notlardan derlendi)
KISA = {
    "ieeeiyte": ["IEEE"], "iytebiltet": ["BİLTET"], "iztechmun": ["MUN", "Model United Nations"],
    "iztech.yabito": ["YABİTO"], "iyte_gibessa": ["GIBESSA"], "bescoiztech": ["BESCO"],
    "gdgoncampusiztech": ["GDG", "GDSC", "Google Developer"], "iztechops": ["OPS"], "iytembt": ["MBT"],
    "iyteches": ["ChES"], "iztechnextgen": ["NextGen"], "iyte.tostt": ["TOSTT"], "iyteekot": ["EKOT"],
    "iytesst": ["SST"], "iyte_hdt": ["HDT"], "iyte_ddt": ["DDT"], "radiohightech": ["Radio Hightech"],
    "iyteoyunculari": ["İYTE Oyuncuları"], "iyteadt": ["ADT"], "iytebkfk": ["BKFK"], "tog.iyte": ["TOG"],
    "iytecagdasgenclik": ["ÇYDT"], "cydt.iyte": ["ÇYDT"], "iytedat": ["DAT"], "iyte.esut": ["ESÜT"],
    "iztechtudat": ["TÜDAT"], "iytegst": ["GST"], "iyte__kat": ["KAT"], "ufb.iyte": ["ÜFB", "Fenerbahçe"],
    "tedxiyte_": ["TEDx"], "iytesat": ["SAT", "Sualtı"], "iyteddst": ["DDST"], "iytehavk": ["HAVK"],
    "iztechcaracals": ["Caracals"], "vortech.ultimate": ["Vortech"], "iytenerjitoplulugu": ["İYTEEN"],
    "iyteyapi": ["İYAP"], "avciiyte": ["AVCI"], "hsdiyte": ["HSD", "Huawei"], "ihatech_iyte": ["İHATECH", "İHA"],
    "iytest.kariyertoplulugu": ["İYTEST"], "iztechuzaerospace": ["UZ"], "iyte_kickboks": ["Kickboks"],
    "iztechracing": ["Formula Student"], "iyteyelken": ["Yelken"], "iytefayda": ["LÖSEV"],
    "iyte_ft": ["Fotoğraf"], "iytefotografcilik": ["Fotoğraf"],
}
# SKS tablosunda olmayan ya da adı belirsiz hesaplar
EK_AD = {
    "cevreiyte": "Çevre Mühendisliği (@cevreiyte)", "iytewindsurf": "Windsurf", "iyte_taekwondo": "Taekwondo",
    "iyte_ft": "Fotoğrafçılık Topluluğu", "iyte_espor": "E-Spor Topluluğu", "iztechesports": "Espor Topluluğu",
}


def adlar():
    sonuc = {}
    for satir in (KOK / "veri" / "topluluklar_sks.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        kategori, ad, ig, *_ = (satir.split("\t") + [""] * 5)[:5]
        for h in [x.strip().lstrip("@") for x in ig.split(",") if x.strip().startswith("@")]:
            if h not in EK_AD:
                sonuc[h] = ad
    sonuc.update(EK_AD)
    return {h: {"ad": ad, "kisa": KISA.get(h, [])} for h, ad in sonuc.items()}


if __name__ == "__main__":
    a = adlar()
    print(len(a), "hesap;", sum(1 for h in (KOK / "topluluklar.txt").read_text().split() if h in a), "tanesi takip listesinde")
