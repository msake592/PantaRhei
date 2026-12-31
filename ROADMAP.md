# Yol Haritası (MVP)

Kilometre taşları sıralı, tarihsiz (K-007). Her taşın "bitti" kriteri
sağlanmadan tamamlanmış sayılmaz. Kararlar `decisions/README.md` içinde.

**MVP hedefi:** tek plastik nesne, Utrecht'te aynı parkta iki aday
konum (biri açık, biri kısmen gölgeli), yıllık doğrudan ışınım
maruziyeti (kWh/m²) ve kaynaklı bir katsayıyla soğurulan enerji.

Durum: ⬜ başlamadı · 🟨 sürüyor · ✅ bitti. Kodu Claude yazar; kritik
seçimlerde (algoritma, yöntem, veri kaynağı, doğrulama) önce seçenekler
sunulur, sen karar verirsin.

---

## M0 – Açık kararlar ✅

- [x] Pilot bölge ve veri: Utrecht, AHN DSM/DTM 0,5 m (K-008, K-009)
- [x] Aday konumlar: Grauwaart, OSM way 911547072 (kısmen gölgeli) ve
      911547088 (açık) (K-009)
- [x] Nesne geometrisi: kutu, 2,0 × 1,0 × 1,5 m, ana yönlere hizalı
      (K-010)
- [x] Malzeme: yeşil PE; α ≈ 0,80 tek bir patent numunesinden
      (US 2011/0151163 A1, LDPE, opaklık belgelenmemiş) (K-011)

**Bitti:** dört karar `decisions/README.md` içinde kayıtlı; katsayı bulunamazsa
soğurulan enerji "hesaplanamadı" olarak işaretlenir.

## M1 – Proje iskeleti ve veri yükleme ✅

- [x] Paket yapısı (`src/pantarhei`), bağımlılıklar, pytest
- [x] PVGIS TMY okuyucu: UTC, birimler sütun adında, eksik = NaN
- [x] AHN DSM/DTM okuyucu: 0,5 m, RD New, nodata = NaN
- [x] `usehorizon` 0/1: bu konumda 8760 saatin hepsi birebir aynı (K-012)
- [x] α değeri patentin orijinal PDF'inden doğrulandı: TSR %20,3 → α ≈ 0,80
      (opaklık belgelenmemiş; pigment NIR yansıtıcı) (K-011)

**Bitti:** tek komutla TMY ve DSM yükleniyor; eksik veri "eksik" olarak
işaretleniyor; testler geçiyor.

## M2 – Güneş geometrisi ✅

- [x] Algoritma: NOAA (Meeus, sadeleştirilmiş); Spencer (1971) ölçütü geçmedi (K-013)
- [x] Her TMY saati kendi kaynak yılında değerlendirilir (K-013)
- [x] Kabul ölçütü (K-013): 20 m'lik engelin gölge kenarı ≤ 1 m kayar.
      Açı farkları derece olarak raporlanır, karar metre üzerinden
      verilir (yükseklik ve azimut kayması birleşik); geometrik yükseklik
      (kırılmasız); test h ≥ 5° saatlerde
- [x] Güneş yükseklik ve azimut açısı (`solar.py`)
- [x] pvlib (NREL SPA) ile TMY'nin tüm saatlerinde karşılaştırma
      (`test_solar.py`): en büyük gölge kayması 0,33 m
- [x] Eski pvlib bulguları yeniden üretildi
      (`reproduce_solar_validation`)

**Bitti:** h ≥ 5° olan her saatte gölge kayması ≤ 1 m; gündönümleri,
ekinokslar ve sabah/akşam saatleri dahil.

## M3 – Yüzey ışınımı, gölgesiz ✅

- [x] Her yüzün dış normali; DNI·cosθ (W/m²), cosθ < 0 ise 0
      (`irradiance.py`)
- [x] Analitik testler: dik yüzey → DNI, yatay → DNI·sin(h), sırtı
      dönük → 0; Güneş ufkun altındayken (h ≤ 0) her yüz → 0 (alt yüzde
      cosθ > 0 çıkar, kırpma bunu yakalamaz)
- [x] Vektör yöntemi (n·s) ile klasik eğim/azimut formülü aynı cosθ'yı
      veriyor
- [x] TMY zamanlaması: saat ortası, tek an (K-015)
- [x] pvlib `beam_component` ile 8760 saatte karşılaştırma (K-015)

**Bitti:** analitik testler geçiyor; birimler her çıktıda yazılı.
Gölgesiz yıllık değerler (kWh/m²): üst 481,7, güney 432,5, batı 288,7,
doğu 255,9, kuzey 22,8 (`decisions/evidence/unshaded_irradiance.json`).

## M4 – Gölge hesabı (ışın izleme) ✅

Sonucu üreten çekirdek adım, doğrulama değil: iki konumda Güneş konumu
pratikte aynı (~85 m, ~0,0008°), konumlar arası farkı gölge belirler
(K-013).

İki bağımsız gölge çekirdeği ve görsel doğrulama animasyonu (K-016).

- [x] Nokta ışını (`shadow.py`): yüzeyden güneşe ışın atıp DSM'e çarpma
      kontrolü; gölgedeyse doğrudan ışınım 0. Yüz bazlı sonuç bundan gelir
- [x] Harita gölgesi (`shadow.py`, Ratti–Richens kaydır-ve-karşılaştır):
      bütün raster için gölge maskesi; animasyon ve tutarlılık testi için
- [x] Analitik test (sentetik DSM, düz zemin + H yüksekliğinde kule):
      gölge boyu H / tan(h), yönü azimut + 180°; iki çekirdek için de
- [x] Tutarlılık testi: konum piksellerinde iki çekirdek her karede aynı
      gölge/güneş sonucunu verir (uyuşmazlıklar sayılır ve raporlanır)
- [x] Görsel doğrulama (`viz.py`, isteğe bağlı `[viz]` eki, matplotlib):
      sentetik sahne ve bir günün gölge animasyonu (10–15 dk adım,
      h ≥ 5°) + güneş yolu/ufuk kutup diyagramı; harita yalnızca tamponun
      yettiği iç bölgede (K-014). Video/GIF git dışı (`outputs/`); kare
      başına gölge sonuçları `decisions/evidence/` altında JSON
- [x] Kırılma: görünür Güneş yüksekliği, NOAA formülü (K-017)

**Bitti:** analitik gölge testi iki çekirdekte geçiyor; iki çekirdek konum
piksellerinde tutarlı; kısmen gölgeli adayda gölge gerçekten çıkıyor ve
animasyonda görülüyor.

## M5 – Yıllık birikim ✅

- [x] Karar: TMY saatlik değeri için Güneş saat ortasında (K-015, M3'te
      kesinleşti)
- [x] TMY'nin 8760 saatinde M2–M4; her yüz için yıllık kWh/m² (ve MJ/m²)
      (`dose.py`); yüz 0,25 m ızgarada örneklenir, kısmi gölge güneşli
      kesirle (K-018). Güneş konumu konum başına bir kez hesaplanır
- [x] Soğurulan enerji: α = 0,80 (K-011, yaklaşık) ile α · doz
- [x] Yatay yüzeyin yıllık toplamı PVGIS değeriyle karşılaştırıldı:
      gölgesiz 482,3 kWh/m², PVGIS GHI − DHI 482,9 kWh/m² (−%0,12)
- [x] Uzun vadeli doz: N yıl = N × tipik yıl (TMY); yıllar arası oynama
      raporlanmaz (K-019)

Sonuç (gölgeli, kWh/m²; açık / kısmen gölgeli; tam piksel geçişi, K-022;
hizalı pencere ve taban maskeleme, K-033): üst 475,8 / 433,1, güney
425,3 / 363,0, batı 270,2 / 119,0, doğu 216,3 / 216,9, kuzey 10,6 / 5,3.
Kutunun toplamı (11 m² dış yüz) 2989 / 2475 kWh/yıl: kısmen gölgeli konum
%17,2 daha az doğrudan ışınım alır (K-033 öncesi %17,5). Kutuya bitişik
cisim silinirse %14,9; kutu 2 m içinde kaydırılırsa %14,5–20,9.
Kanıt: `decisions/evidence/annual_dose.json`.

**Bitti:** iki konumun her yüzü için değerler üretiliyor; eksik saatler
raporlanıyor.

## M6 – SOLWEIG ile çapraz doğrulama ✅

Aday seçimi SOLWEIG beklenmeden ufuk açısı taramasıyla yapıldı (K-009);
SOLWEIG'in rolü artık ağırlıkla doğrulama (K-005).

- [x] SOLWEIG kurulumu: Rust `solweig` 0.1.0b106 (tüm yıl) + resmi
      `umep-solweig` (git commit'ine sabit, eşdeğerlik); isteğe bağlı
      `[solweig]` eki (K-020)
- [x] Aynı büyüklük: konum çevresindeki zemin piksellerinde yıllık yatay
      doğrudan ışınım; SOLWEIG kendi Güneşi + gölgesiyle uçtan uca, ayrıca
      bizim Güneşimizle (farkı Güneş/gölge olarak ayırmak için)
      (`solweig_compare.py`, `reproduce_solweig.py`)
- [x] Testler: `scale` birim tuzağı, sentetik kulede yön ve gölge boyu,
      Rust'ın 3° erim sınırı, Rust = resmi kod, iki SPA kopyası aynı
- [x] Kabul ölçütü geçti (K-020): yıllık fark gölgeli +%1,47, açık
      +%0,39 (≤ %2); göreceli fark −0,89 puan (≤ 1); gölge kenarı dışında
      saatlik uyum %99,90 / %99,86 (≥ %99). Güneş farkı ≤ 0,015°.
- [x] Tutarsızlık açıklandı: fark gölge kenarında ve yere yakın alıcıda
      ışın adımına duyarlılıktan geliyor. Önce sınırlama + bant (K-021),
      sonra kök çözüm: nokta ışını tam piksel geçişine (DDA) çevrildi
      (K-022). Kabul artık eşleşik örneklemeli zincirle (sabit adım)
      değerlendirilir; DDA–SOLWEIG farkı ayrıklaştırma modeli farkı olarak
      raporlanır
- [ ] İsteğe bağlı: ufuk açısı taramamız SOLWEIG haritasıyla tutarlı mı?
- [ ] İsteğe bağlı: CityShadeMapper ile dış karşılaştırma (AGPL; yalnızca
      çıktısı kullanılır, koda girmez)

**Bitti:** karşılaştırma tablosu var (`decisions/evidence/solweig_comparison.json`);
tutarsızlıklar açıklanmış ya da açık sorun olarak not edilmiş.

## M7 – Parametrik yerleştirme ✅

Kutu artık sabit değil: konum, yön ve boyut girdi olur (K-023).

- [x] Girdiler (config): kutu konumu (x, y), yönelim, boyut, kaide
      (`configs/m7_placement.toml`, `placement.load_config`)
- [x] Kutu tabanının DSM'den maskelenmesi: merkezi tabanda kalan piksel
      DSM → DTM; taban zemin değilse yerleşim geçersiz (NaN) (`placement.py`)
- [x] Alan boyunca yıllık doz haritası: iki konumu kapsayan 100 × 150 m,
      2 m ızgara, yüz merkezli tarama; iki konumun dağılımdaki yeri
      (açık yüzdelik 67, gölgeli 39)
- [x] Yerleştirme ve yönelim eniyilemesi: ızgara tarama + ince arama,
      kümelerde tam hesap ve [0, 180) yönelim (K-023)

Sonuç (kutu toplamı, kWh/yıl): harita medyanı 2752; en az 258,8, en çok
3219,7. Tam hesapla gölgeli konum açıktan %17,2 daha az. M5 o gün %17,5
idi (hizasız pencere); K-033'ten sonra M5 de %17,2.
Kanıt: `decisions/evidence/placement.json`.

**Bitti:** verilen bir alanda doz haritası üretiliyor; eniyi/en kötü
yerleşim raporlanıyor; kutu maskeleme testli.

## M8 – İklim ve bozunma ✅

Eski "Aşama 2" kapsamı. Yalnızca doğrudan ışınımdan çıkıp daha geniş bir
maruziyet/bozunma göstergesine geçilir. Seçimler ve kaynaklar:
`decisions/m8_decisions.md` (K-024).

- [x] Difüz ışınım: Hay–Davies; circumsolar pay DDA güneşli kesriyle,
      izotropik pay yüz noktası SVF'siyle (ufuk profili + kapalı form,
      `sky.py`, `diffuse.py`); yerden yansıma ρ = 0,23. "Toplam ışınım"
      adı artık difüz dahil (K-004)
- [x] UV-A payı: kt'ye bağlı global pay (Laguarda & Abal 2019) + açık gün
      difüz payıyla doğrudan/difüz ayrımı (Román ve ark. 2013) (`uv.py`)
- [x] Yüzey sıcaklığı: saatlik kararlı enerji dengesi (PVGIS sıcaklık,
      rüzgâr, IR(h); ISO 6946 h_c), toplu model duyarlılığı
      (`surface_temp.py`)
- [x] Göreceli bozunma indeksi: UV^p × Arrhenius, Ea 30–86 kJ/mol ve
      p ∈ {0,7; 1} (Fairbrother ve ark. 2019); yüzey ıslaklık süresi
      (çiy noktası) ayrı (`degradation.py`, `exposure.py`)
- [x] Doğrulama: pvlib (Hay–Davies, I0, hava kütlesi) birebir, SVF
      analitik/kanyon, PVGIS GHI tutarlılığı, enerji dengesi kapalı çözüm,
      SOLWEIG SVF karşılaştırması (`reproduce_climate`)
- [x] Kullanıcı kararları (2026-12-14): UV ayrımı iki kaynaklı model,
      3A (ayrımsız) duyarlılık satırıyla (indeks farkı 13,8 → 12,5);
      SOLWEIG SVF farkı ölçütsüz raporlanır (zemin pikseli, yüz SVF'sini
      doğrulamaz)
- [x] Sınır: malzeme parametresi/ölçüm olmadan sonuçlar göreceli, mutlak
      ömür/hasar değil (K-002). Mekanik deformasyon FEA gerektirir,
      kapsam dışı

Sonuç (kutu, gölgeli konum açıktan % daha az; K-033 ile yenilendi):
doğrudan 17,2; gök (doğrudan + difüz) 12,9; toplam 10,9; UV-A 11,3;
bozunma indeksi 13,5 (Ea × p bandı 11,2–14,0; duyarlılıkta 13,3–13,8).
Yüzey ıslaklık süresi gölgeli konumda 54 saat az. Kanıt: `decisions/evidence/climate.json`.

**Bitti:** iki konum/yerleşim için göreceli bozunma indeksi üretiliyor;
varsayımlar ve kaynaklar yazılı.

## M9 – Karşılaştırma, görselleştirme, portfolyo sürümü ✅

K-025. `python -m pantarhei.demo`, `python -m pantarhei.figures`,
`python -m pantarhei.reproduce_sunshine`.

- [x] "B'de yıllık doğrudan ışınım %X daha düşük" çıktısı, yüz bazında
      (README tablosu, `docs/figures/headline.png`, `faces.png`; demo
      sonunda basılır)
- [x] M7 (yerleştirme) ve M8 (iklim/bozunma) çıktılarını da kapsar: yıllık
      doz haritası (`placement_map.png`), bozunma indeksi karşılaştırması
      (`headline.png`, `faces.png`)
- [x] Portfolyo animasyonu: iki konum yan yana, 21 Haziran ve 21 Aralık
      (`two_sites.gif`); güneş yolu diyagramı (`sun_path_horizon.png`);
      yıllık güneşlenme saati ısı haritası (`sunshine_map.png`, harita
      gölgesi K-016, bölge-kısıtlı `shadow_map(region=...)`)
- [x] Gün örneklemesi hatası ölçüldü (her 7. gün − her gün): geometrik
      saat dayanıklı, DNI ağırlıklı doz değil (bkz. `decisions/test_sonuclari.md`)
- [x] Sınırlamalar bölümü (README): yalnızca doğrudan ışınımın farkı
      abartması; TMY; maruziyet, ömür değil; tek bölge; AHN yapraksız
      (K-008, K-009); "piksel = tam sütun" ve SOLWEIG farkı (K-022);
      harita park dışını da içerir; güneşlenme saati bulutu görmez
- [x] Tek komut demo: veriyi indirir, M5/M8/M9'u yeniden hesaplar,
      commit'li kanıtla karşılaştırıp PASS/FAIL basar

**Bitti:** README'yi izleyen biri demoyu çalıştırıp aynı sonucu alıyor
(temiz klonda `python -m pantarhei.demo` → PASS).

---

## MVP sonrası

Aşama 2 (difüz, UV, yüzey sıcaklığı) M8'e alındı. Sonrası (bkz.
`README.md`): kaynaklı malzeme parametreleriyle hasar modeli → iklim
senaryoları.
Sıra K-003'e uyar: önce hasar modeli (M10), sonra iklim senaryoları
(M11). M10'un 0. adımı tutmazsa M11 göreceli indeksle öne alınabilir.
Taşlar taslaktır; ⬜ "açık" işaretli seçimler kullanıcı karar verene
kadar kesinleşmiş sayılmaz.

## M10 – Kaynaklı hasar modeli (tek malzeme) ✅

Amaç: M8'in göreceli bozunma indeksini, kaynaklı bir doz–hasar
ilişkisiyle bir hasar ölçütüne ulaşma süresine (yıl) çevirmek. Sonuç
tek sayı değil, belirsizlik bandıyla verilir. K-001/K-002 bu taşta
yeni bir karar satırıyla güncellenir.

Kaynaklar (hakemli, aynı laboratuvar, aynı malzeme):
- Fairbrother ve ark. 2019, Polym. Degrad. Stab. 165, 153–160 (NIST
  SPHERE, HDPE; 30/40/50 °C × UV şiddeti; doz–hasar ilişkileri,
  fototermal aktivasyon enerjileri; **Güney Florida dış ortam
  maruziyeti**)
- Hsueh ve ark. 2020, Polym. Degrad. Stab. 174 (aynı HDPE; kopma
  uzamasında p = 0,54; karbonilde Ea ≈ 86 kJ/mol)
- Gu ve ark. 2008, *Service Life Prediction for Polymeric Materials*,
  Springer (laboratuvar–dış ortam bağlama yöntemi: toplam etkin doz,
  toplanabilirlik, karşılıklılık)
- Standartlar parametre değil yöntem verir: ISO 4892, ASTM G154/G155.
  ASTM G151-19 §4.1.3 laboratuvar saatinden dış ortam yılına "hızlanma
  faktörü" önermez; bu kısayol kullanılmaz.

- [x] 0. Tam metin kontrolü (PMC11494731): sayılar var. Katkısız HDPE
      (DOW DGDB-2480, 0,73 mm); gevreklik = kopma uzaması < %20;
      laboratuvar dozu (295–400 nm, 61 W/m²) 50/40/30 °C → 41,6 / 88,4 /
      98,8 MJ/m²; Florida (Homestead, 2016) 1512 h, 56,7 MJ/m²
      (295–385 nm), panel ort. 29 °C, en çok 54 °C. Not: Hsueh 2020'nin
      kopma uzaması için verdiği p = 0,54 aslında modülün değeri;
      Tablo 2'de kopma uzaması p = 0,79 (0,05), Ea = 30,2 (0,5) kJ/mol
- [x] Derinlik (K-026): **B, tek ölçütle kalibre**: ömür = ölçüt dozu /
      konumun yıllık etkin dozu. A (göreceli kalır) 0. adım tutmazsa
      geri dönüş; C (mekanistik) kapsam dışı
- [x] Hasar ölçütü (K-027): **kopma uzaması < %20 (gevrek kırılma)**
- [x] UV bandı dönüşümü: saatlik SPECTRL2 (pvlib) bant oranı, hem bizim
      dozlara (315–400 → 300–400 nm, kaba kontrolde ×1,016–1,031) hem
      Florida dozuna (295–385 → 295–400, ~%76 kapsama: 56,7 → ~74 MJ/m²).
      Varsayım: açık gök oranı bulutlu saatlerde de geçerli. Sonuç
      (`spectral.py`): doğrudan/difüz ayrı oran; Utrecht UV ağırlıklı
      1,010 / 1,026; Florida 56,7 → 73,6 MJ/m²; ozon/AOD duyarlılığı < %0,5
- [x] Sıcaklık: ana hesap Ea = 30,2 kJ/mol; duyarlılık üç sıcaklık
      dozundan parçalı model; hasarın 30–50 °C dışında biriken payı
      raporlanır
- [x] p = 0,79 (0,05) (M8 göreceli indeksi p ∈ {0,7; 1} olarak kalır)
- [x] Malzeme (K-028): **katkısız referans HDPE** olarak kalır; sonuç
      "katkısız referans HDPE gevrekleşme süresi", ticari (stabilizanlı)
      ürün ömrü değil. Utrecht'te aylar mertebesi beklenir (üst yüz
      ~200 MJ/m²·yıl UV-A); konum sıralaması değişmez
- [x] Florida kabulü (K-028): tahmin/gözlem gevrekleşme süresi oranı
      **0,67–1,5**, kod çalışmadan önce sabitlendi. Hava: PVGIS-ERA5
      2016 saatlik (ışınım, T2m, rüzgâr); nem ve uzun dalga TMY'den
- [x] Malzeme: yalnız HDPE. Parametreler kaynağıyla ayrı bir veri
      dosyasında (`configs/materials/hdpe_ref_fairbrother2019.toml`) (yeni malzeme = veri girişi, kod değil). İkinci malzeme
      yalnız aynı kalitede tutarlı bir veri setiyle
- [x] Hasar fonksiyonu yüzey elemanı başına (nokta UV ve sıcaklık zaman
      serisi), sonra yüz ortalaması (Arrhenius doğrusal değil, M8 ile
      aynı sıra). Kutu yüzüne bağlanmaz
- [x] Belirsizlik: Ea × p × ölçüt dozu bandı; konumlar arası oran ve
      mutlak süre ayrı raporlanır
- [x] Doğrulama: aynı zincir Homestead PVGIS-ERA5 2016 saatlik verisiyle
      çalıştırılır, Florida dış ortam süresiyle karşılaştırılır (K-029:
      eğim ve panel ısıl modeli). Sonuç: tahmin/gözlem 0,77 (bant
      0,65–1,04), geçti; α = 0,80 satırı 0,50 (raporlu)
- [x] Sınırlar yazılır: laboratuvar 30–50 °C, Utrecht yüzeyleri çoğu
      zaman daha soğuk (Arrhenius dış değerleme); SPHERE spektrumu ≠
      güneş UV'si; kalın cidarda hasar yüzeyde (ölçüt "yüzey
      gevrekleşmesi"); ıslaklık ve yağmur modele girmez

**Bitti:** iki konum için HDPE ölçüt süresi bantla üretiliyor; Florida
karşılaştırması raporlanmış; kaynaklar ve sınırlar yazılı; README
"Limitations" güncel.

## M11 – İklim senaryoları ✅

Amaç: aynı zinciri gelecekteki iklimle çalıştırıp (M10 varsa) ölçüt
süresinin, yoksa göreceli indeksin nasıl değiştiğini göstermek.

- [x] İklim verisi (K-031): **TMY morphing + KNMI'23 temel rakamları**
      (kullanıcı raporu Tablo 1, mevsimlik, ülke ortalaması, referans
      1991–2020; `configs/climate/knmi23_key_figures.toml`). Ld, Ln, Hd,
      Hn × 2050, 2100. Ağ gerekmez
- [x] Yöntem (`morph.py`): ortalama koruyan harmonik mevsim→saat; sıcaklık
      kaydırma (germe duyarlılık); DNI+DHI aynı oran, açık gök sınırı;
      RH kaydırma, uzun dalga T⁴; rüzgâr sabit. Geometri bir kez
- [x] Geçerlilik aralığı: 50 °C üstü saatler ve hasar payı raporlanır
      (üst yüz 141 → 177–278 saat; pay %19 → %23–32)
- [x] Etki ayrıştırması: yalnız sıcaklık / yalnız ışınım; açık gök
      sınırının etkisi (sınırsız varyant)

**Bitti:** en az bir senaryo için iki konumun sonucu, bugünkü TMY'ye
göre fark olarak raporlanmış; veri kaynağı ve yöntem kayıtlı.
`python -m pantarhei.reproduce_scenarios` →
`decisions/evidence/climate_scenarios.json`.

## Nesne şekli ✅ (K-032)

Amaç: kutu dışındaki şekillerde (girintili, eğik yüzlü) aynı zinciri
çalıştırmak; hasar yüzey elemanı başına.

- [x] Temsil: kapalı üçgen ağ (`mesh.py`), üreteçler: kutu, basamak (L
      kesit, girintili), eğik kapaklı kutu
- [x] Ayrıklaştırma: üçgen bölme (en uzun kenar ≤ 0,25 m), alan ağırlığı
- [x] Kendi gölgesi: kesin ışın–üçgen (Möller–Trumbore) + DSM DDA
- [x] Kendi parçalarının gök/zemin görüşüne etkisi: deterministik yön
      kümesi, M8 kapalı formundan çıkarılır (`shape.py`)
- [x] Hasar: alan ortalaması + yüzeyin %5'inin gevrekleştiği süre
- [x] Doğrulama: kutu M5/M8 ile birebir (aynı noktalar); analitik gölge
      boyu ve görüş faktörü; bölme ve yön kümesi yakınsaması
- [ ] Dikdörtgen olmayan taban izi (`placement.py`): bu şekillerin tabanı
      dikdörtgen olduğundan gerekmedi; M7 haritası şekillerle yeniden
      çıkarılmadı (K-032 6A)

**Bitti:** üç şekil iki konumda; kutuya ve konumlar arası göreceli
süreler raporlanmış. `python -m pantarhei.reproduce_shape` →
`decisions/evidence/shape.json`.

## Bölge ayarı (K-034)

Amaç: Hollanda'daki herhangi bir küçük alanı kod değiştirmeden, bir ayar
dosyasıyla hesaplamak.

- [x] `region.py` + `configs/regions/`: Utrecht ve Valkenburg
- [x] Ham veri bölge başına ayrı klasörde; `fetch --region`,
      `reproduce_placement --region`
- [ ] Gerçek TMY ile M7 kanıtı birebir aynı; Valkenburg haritası
      (PVGIS 3 Ocak 2027'ye kadar kapalı)

**Bitti:** Utrecht'in M7 kanıtı değişmemiş, Valkenburg haritası yalnız
ayar dosyasıyla üretilmiş.

## Karo haritası ve web sayfası (K-035)

Amaç: nesneyi 1 m karolar üzerinde taşıyıp iki yerin yıpranma hızını
karşılaştırmak.

- [x] `tiles.py`, `build_tiles.py`: Utrecht karo haritası, hata ölçümü
- [x] `web/`: taşı, döndür, koordinat gir, iki yeri karşılaştır
- [ ] Valkenburg karo haritası (kendi TMY'si gerekir, PVGIS açılınca)

**Bitti:** iki bölge de sayfada seçilebiliyor.
