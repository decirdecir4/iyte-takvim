# Topluluk Takvimi

Üniversite topluluklarının Instagram gönderi açıklamalarını okuyup, içindeki tarih, saat ve yer
bilgilerinden kendi kendine güncellenen bir etkinlik takvimi sitesi oluşturur.

- **Yapay zekâ yok:** tarih, saat ve yer kurallarla (düzenli ifadelerle) çıkarılır.
- **Kimsenin bilgisayarında çalışmaz:** her gece 00.17'de GitHub Actions çalışır, site GitHub Pages'te durur.
- **Yalnızca yeni gönderilere bakar:** Apify'dan sadece son taramadan sonra atılan gönderiler istenir.
- **Maliyet ayda ~4,3 $:** Apify taranan her profil için ücret alır (~0,0017 $), yeni gönderi olmasa bile. Bu yüzden son 3 ayda paylaşım yapmamış topluluklara her gece değil, yalnızca pazar geceleri (pazartesi 00.17) bakılır. Günlük listedeki topluluk 3 ay paylaşım yapmazsa haftalığa düşer; haftalıktaki topluluk ancak art arda 3 pazar gecesi yeni gönderisi görülürse günlüğe çıkar (bir hafta boş geçerse sayaç sıfırlanır). Durum `veri/seviye.json` dosyasında tutulur. Aylık 5 $'lık ücretsiz hakkın içinde kalır.

## Üniversiteler

| Adres | İçerik |
|---|---|
| `/` | Bütün üniversitelerin etkinlikleri bir arada |
| `/iyte`, `/deu`, `/ege`, `/ieu` | Tek üniversitenin takvimi, kendi renk temasıyla |
| `/universiteler` | Üniversite arama sayfası |

- Üniversiteler ve renkleri: `universiteler.py`. Yeni üniversite: listeye bir satır + `veri/<slug>/topluluklar.tsv`.
- İYTE Apify ile okunur (aşağıda). Ötekiler `cek_diger.py` ile Instagram'ın ücretsiz resmî API'sinden okunur; Apify kullanılmaz.
- Okunamayan kişisel hesaplar `veri/<slug>/durum.json` içinde `okunamayan` listesindedir; haftada bir yeniden denenir.
- Yeni üniversitenin sayfası ilk başarılı taramadan sonra kendiliğinden açılır. Hesaba bir anda yük binmesin diye yeni üniversiteler listedeki sırayla, günde en fazla 150 hesap olacak kadar katılır (`cek_diger.py`: `YENI_HESAP`).
- Öteki üniversiteler günde iki kez okunur: o gün sırası gelen hesapların yaklaşık yarısı gece (00.17), kalanı gündüz. GitHub saatlerce geciktirebildiği için gündüz taramasının üç yedek saati vardır (06.17, 09.17, 12.17): ilk başlayan kalanı okur, sonrakiler Instagram'a sormadan biter. Son 2 haftada paylaşım yapanlar her gün, son 3 ayda yapanlar 3 günde bir, sessizler ve okunamayanlar haftada bir sorulur. Gündüz Apify çalışmaz. Meta engellerse o günün gündüz taramaları da yapılmaz.

## Nasıl çalışır?

```
GitHub Actions (her gece 00.17)
  └─ python guncelle.py
       1. veri/durum.json → son tarama ne zamandı?
       2. cek_apify.py    → Apify'dan yalnızca o andan (3 saat payla) yeni gönderiler
                            (her gece günlük liste, pazar geceleri haftalık liste de)
       3. veri/gonderiler.json → daha önce görülmemiş gönderiler eklenir (aynı gönderi iki kez girmez)
       4. ayristir.py     → açıklamadan tarih/saat/yer; etkinlik olmayanlar kenarda kalır
       5. takvim_olustur.py → site/ (ana sayfa + üniversite sayfaları)
  └─ veri/ ve site/ depoya kaydedilir, site GitHub Pages'e yayımlanır
```

Bir adım hata verirse (Apify kredisi biter, Instagram engeller, testler başarısız olur)
site **değişmez**, eski hâliyle yayında kalır. GitHub da depo sahibine e-posta ile haber verir.

## Kurulum (bir kerelik, ~15 dakika)

1. **Apify hesabı:** <https://apify.com> adresinden ücretsiz hesap aç.
   Settings → API & Integrations → **Personal API token**'ı kopyala.
2. **GitHub deposu:** GitHub'da yeni bir depo aç (örn. `iyte-takvim`) ve bu klasörün içeriğini yükle.
   Herkese açık depo olursa GitHub Actions dakikaları ücretsizdir.
3. **Anahtarı ekle:** Depoda Settings → Secrets and variables → Actions → **New repository secret**.
   Adı `APIFY_TOKEN`, değeri 1. adımda kopyaladığın anahtar.
4. **Pages'i aç:** Settings → Pages → Source: **GitHub Actions**.
5. **İlk çalıştırma:** Actions sekmesi → "Günlük güncelleme" → **Run workflow**.
   Birkaç dakika sonra site `https://KULLANICI-ADIN.github.io/iyte-takvim/` adresinde yayında olur.

Bundan sonra kimsenin bir şey yapmasına gerek yok.

**İlk koşuda kontrol et:** Apify panelinde (Billing/Usage) koşunun ne kadar tuttuğunu gör.
Normal bir gece ~0,09 $, haftalık tam tarama gecesi ~0,18 $ tutar. Tek bir koşu en fazla 0,50 $ harcayabilir
(`APIFY_MAKS_UCRET_USD` ile değiştirilebilir).

## Elle çalıştırmak

```bash
export APIFY_TOKEN='anahtarın'           # Apify anahtarı
python3 guncelle.py                       # gerçek tarama
python3 guncelle.py --cekme               # çekmeden, eldeki veriyle siteyi yeniden oluştur
python3 guncelle.py --ornek kayit.json    # Apify yerine kayıtlı bir Apify çıktısıyla dene (ücretsiz)
python3 test_ayristir.py                  # ayrıştırıcı testleri
```

## Topluluk eklemek / çıkarmak

- `topluluklar.txt`: izlenecek Instagram hesapları, satır başına bir tane.
- `veri/topluluklar_sks.tsv`: SKS listesi; sitede görünen resmî adlar buradan gelir.
- `topluluk_adlari.py`: kısaltmalar (ADT, TÜDAT, Caracals…). Arama bunlarla da çalışır.

## Neyi tanır?

- `25 Aralık`, `25 Aralık 2026`, `2-3 Ocak`, `December 25`, `25.12.2026`, `25/12`, `📅 25.12`
- `bugün`, `yarın`, `bu akşam`, `Cuma günü` (gönderi tarihine göre)
- Saat: `saat 18.00`, `18:30`, `⏰ 19.00-21.00`; yer: `📍 …`, `Yer: …`, `Konum: …`
- `Son başvuru …`, `… tarihine kadar` → takvimde ⏳ son tarih ("akşama kadar" gibi gün içi ifadeler hariç)
- Geçmişe dönük gönderiler ("kareler", "gerçekleştirdik", "10 Kasım 1938") etkinlik sayılmaz
- Parantez içindeki yan tarihler ("(21 Aralık gece çıkış)") ayrı etkinlik sayılmaz
- Aynı etkinliğin hatırlatma gönderileri tek kayıtta toplanır (`tekrar.py`): aynı topluluk ve gün için saat aynıysa, ya da birinde saat yoksa ortak ayırt edici sözcük veya aynı tür varsa. İki topluluğun aynı gün, saat ve yerdeki ortak etkinliği de birleşir. Saatleri farklı olanlar ayrı kalır
- Biteli 1 haftayı geçen etkinlikler aramada çıkmaz, takvimde kalır
- Açıklamadaki telefon numaraları sitede `[telefon gizlendi]` olarak görünür

Tarihi yalnızca görselde yazan gönderiler kaçar; açıklamada tarih yoksa sistem göremez.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `guncelle.py` | Tüm akış (çek → ayıkla → site) |
| `cek_apify.py` | Apify'dan artımlı çekme |
| `cek_instagram.py` | Resmî API denemesi ve karşılaştırma |
| `universiteler.py` | Üniversite listesi, renk temaları, topluluk adları |
| `cek_diger.py` | İYTE dışındaki üniversiteleri resmî API'den okur |
| `ayristir.py` | Kural tabanlı tarih/saat/yer çıkarımı |
| `takvim_olustur.py` | Siteyi ve .ics dosyasını üretir |
| `sablon.html` | Takvim sayfalarının tasarımı |
| `sablon_universiteler.html` | Üniversite arama sayfası |
| `.github/workflows/gunluk.yml` | Gece 00.17 (hepsi) ve gündüz 06.17 / 09.17 / 12.17 (öteki üniversitelerin kalanı) otomasyonu |
| `veri/gonderiler.json` | Biriken tüm gönderiler |
| `veri/durum.json` | Son tarama ve son haftalık tam tarama zamanı |
| `veri/son_gonderi.json` | Her topluluğun son gönderi günü (aktif / sessiz ayrımı için) |
| `veri/ilk_gorulme.json` | Her etkinliğin ilk görüldüğü gün ("Son eklenenler" için) |
| `cek.py`, `veri/donustur.py`, `veri/ham*.`… | İlk, tarayıcıyla yapılan toplamadan kalan eski araçlar |

## Resmî Instagram API'si (deneme aşamasında)

`cek_instagram.py` her gece aynı toplulukları Instagram'ın ücretsiz resmî API'siyle de okur, Apify'ın bulduklarıyla karşılaştırıp `veri/karsilastirma.json` dosyasına yazar. **Siteyi değiştirmez**; hata verirse gece taraması etkilenmez.

- Anahtar: GitHub'da `INSTAGRAM_TOKEN` (süresiz sayfa anahtarı). Meta'nın veri erişim izni yaklaşık 90 günde bir yenilenmeli; ilk bitiş **25 Mart 2027**. `izin_uyarisi.py` (iş akışı: "İzin uyarısı") bitişe iki hafta kala GitHub bildirimi gönderir; yenileme adımları o bildirimde yazar. Aynı kontrol Meta'nın erişimi engelleyip engellemediğine de her gün bakar (27 Aralık 2026'da hesap onayı istendiği için tarama durmuştu); engel varsa ayrı bir bildirim açar, tarama da ilk engelde durur.
- Kişisel Instagram hesapları okunamaz, bunlar için Apify gerekir.
- Ortak gönderiler yalnızca asıl sahibinin hesabında görünür; bilinen sahipler `ORTAK_SAHIPLER` listesindedir.

## LLM denemesi (isteğe bağlı, takvimi değiştirmez)

`deneme_llm.py` gönderi açıklamalarını Google Gemini'nin ücretsiz sürümüne okutur ve sonucu kurallarla karşılaştırmak için `llm_sonuc.json` olarak kaydeder. Telefon numaraları gönderilmeden önce gizlenir.

1. https://aistudio.google.com adresinden bir API anahtarı oluştur. Projeye faturalandırma ekleme; ücretsiz sürüm faturasız projede geçerlidir.
2. Anahtarı GitHub'a gizli değer olarak ekle: Settings → Secrets and variables → Actions → New repository secret, adı `GEMINI_API_KEY`.
3. Actions sekmesinde **LLM denemesi** iş akışını elle başlat; sonuç dosyası çalıştırmanın sayfasından indirilir.

Not: Google'ın ücretsiz sürüm şartlarına göre gönderilen içerik ürünlerini geliştirmek için kullanılabilir ve insanlarca incelenebilir. Açıklamalar zaten herkese açık olduğu için sakıncası yok.

## Ziyaret istatistikleri

Cloudflare paneli → Analytics → Web analytics → topluluktakvimi.com. Sayaç kodu `sablon.html` dosyasının sonundadır; çerez kullanmaz, ücretsizdir.
