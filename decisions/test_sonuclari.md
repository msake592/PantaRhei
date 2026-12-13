# Test ve doğrulama sonuçları

Her kilometre taşındaki doğrulamaların özet sonuçları. Bu dosya bir
günlüktür (log): yeni bir doğrulama yapıldığında en alta bir bölüm
eklenir, eski sonuçlar silinmez. Sayılar `decisions/evidence/` altındaki
JSON dosyalarından alınır; o dosyalar betiklerle yeniden üretilir.
Kararların kendisi `decisions/README.md` içindedir.

Konumlar: **açık** (OSM 911547088) ve **gölgeli** (kısmen gölgeli, OSM
911547072). Ölçüt satırındaki ✅, kabul ölçütünün geçtiğini gösterir.

## Birim ve analitik testler (pytest)

`pytest` (çevrimdışı): **94 geçti**, 2 ağ testi varsayılan olarak atlandı
(2026-12-13, Python 3.12, `pip install -e ".[dev,solweig]"`; K-022 sonrası).

| Dosya | Test | Kapsam |
|---|---|---|
| `test_solar.py` | 12 | Güneş konumu: SPA'ya karşı tüm TMY saatleri, gündönümü/ekinoks öğle yüksekliği, kırılma |
| `test_irradiance.py` | 12 | Gölgesiz yüz ışınımı: analitik durumlar, pvlib `beam_component` 8760 saat |
| `test_shadow.py` | 17 | Gölge: sentetik kulede boy ve yön (iki çekirdek), analitik alan, rastgele şehirde çekirdek tutarlılığı |
| `test_shadow_dda.py` | 10 | DDA: analitik kule kenarı ±2 cm, köşe sıyırma (tunneling), sabit adımın limiti, sınırda başlangıç |
| `test_dose.py` | 8 | Yıllık doz: sabit Güneş'te analitik değer, kısmi gölge, N yıl doğrusallığı |
| `test_solweig_compare.py` | 11 | SOLWEIG: kulede nokta ışınıyla uyum, Rust = resmi UMEP, `scale` birim tuzağı, 3° erim sınırı |
| `test_horizon.py` | 6 | Ufuk taraması: analitik duvar açısı, kuzeyden dilim birleşmesi |
| `test_ahn.py` | 12 | DSM/DTM okuma: nodata → NaN, CRS, pencere dışı hata |
| `test_pvgis.py` | 6 | TMY okuma: birimler, UTC, eksik değer NaN, eksik saat reddi |
| `test_placement.py` | 12 | M7: yaw 0 = M5 `box_dose` birebir, 90° yüz değişimi, 180° simetrisi (gölgeli sahne), taban maskeleme, geçersiz yerleşim NaN, kaide, paralel = seri, TOML |

## M2 – Güneş konumu (K-013)

Kaynak: `solar_validation.json` (`reproduce_solar_validation`).
Referans: pvlib NREL SPA, h ≥ 5° olan 3961 TMY saati, 20 m engel.

| Ölçü | NOAA (seçilen) | Spencer (1971) |
|---|---|---|
| En büyük yükseklik farkı | 0,008° | 0,514° |
| En büyük azimut farkı | 0,013° | 0,516° |
| En büyük gölge kenarı kayması | 0,33 m ✅ (ölçüt ≤ 1 m) | 21,1 m |
| 1 m'yi aşan saat | 0 | 836 |

Sabit yıl yerine kaynak yıl: sabit yıl gölgede 6,2–8,5 m kayma veriyordu.

## M3 – Gölgesiz yüz ışınımı (K-015)

Kaynak: `unshaded_irradiance.json`.

- pvlib `beam_component` ile 8760 saatte fark ≤ 1e-9 W/m² ✅
- Saat ortası tek an ile saat içi 12 alt örnek arasında yıllık fark:
  üst −%0,21, güney −%0,26, batı −%0,56, doğu +%0,23, kuzey +%1,33
- Ufuk altında atılan DNI: 1 saat, 0,07 kWh/m² (kırılmayla, K-017)

## M4 – Gölge çekirdekleri (K-016, K-017)

Kaynak: `shadow_validation.json` (`reproduce_shadow`).

| Ölçü | Açık | Gölgeli |
|---|---|---|
| İki çekirdek tutarlılığı (nokta ışını vs harita) | 53 088 karşılaştırmada 0 uyuşmazlık ✅ | 53 088'de 0 ✅ |
| Üst yüz yıllık, adım 0,5 / 0,25 / 0,125 / 0,0625 m (kWh/m²) | 477,11 / 476,80 / 476,75 / 476,73 | 435,12 / 434,77 / 434,58 / 433,87 |
| Güneşli saat oranı (üst yüz merkezi) | %83 | %69 |

Kırılma formülü SPA'nınkiyle h ≥ 0'da ≤ 0,002° farklı.

## M5 – Yıllık yüz dozu (K-018)

Kaynak: `annual_dose.json` (`reproduce_annual_dose`).

- Gölgesiz yatay doz PVGIS'in GHI − DHI toplamıyla: 482,3 / 482,9 kWh/m²,
  **−%0,12** ✅
- Gölgesiz yüzler M3 ile: fark ≤ 0,1 kWh/m² ✅
- Izgara yakınsaması (gölgeli konum, kWh/m²; merkez / 0,5 / 0,25 / 0,125 m):
  batı 139,18 / 131,30 / 128,96 / 128,79; güney 377,56 / 373,25 / 368,88 /
  368,60. 0,25 ile 0,125 m arası ≤ 0,3 kWh/m² (%0,2) ✅

## M6 – SOLWEIG çapraz doğrulaması (K-020)

Kaynak: `solweig_comparison.json` (`reproduce_solweig`, ~35 dk).
Büyüklük: konumun 10 m çevresindeki zemin piksellerinde yıllık yatay
doğrudan ışınım. SOLWEIG `solweig` 0.1.0b106 (Rust), kendi SPA Güneşiyle.

| Ölçü | Açık | Gölgeli | Ölçüt |
|---|---|---|---|
| Biz (kWh/m²) | 452,79 | 377,76 | |
| SOLWEIG (kWh/m²) | 454,57 | 383,30 | |
| Fark | **+%0,39** ✅ | **+%1,47** ✅ | ≤ %2 |
| Gölge kenarı dışında saatlik uyum | %99,86 ✅ | %99,90 ✅ | ≥ %99 |
| Gölgesiz yatay fark (yalnız Güneş) | −%0,002 | −%0,002 | |

- "Gölgeli, açıktan % daha az": biz %16,57, SOLWEIG %15,68 →
  **−0,89 puan** ✅ (ölçüt ≤ 1 puan)
- Güneş konumu farkı ≤ 0,015°; farkın tamamı gölgeden.
- Rust ile resmi UMEP Python kodu: 24 karede 34,56 milyon pikselde
  1 uyuşmazlık.
- Açık soru: nokta ışını adımı (0,125 / 0,25 / 0,5 m) gölgeli konumda
  sonucu SOLWEIG'e göre −%2,6 / −%1,3 / −%0,5 yapıyor (yere yakın alıcı,
  `decisions/README.md`).

## K-021 – Işın adımı belirsizlik bandı (2026-12-13)

Kaynak: `annual_dose.json` (`reproduce_annual_dose`, `ray_step_band`
alanları). Sonuç 0,25 m adımla; bant 0,125 / 0,25 / 0,5 m.

| Ölçü | 0,125 m | 0,25 m (sonuç) | 0,5 m |
|---|---|---|---|
| Kutu toplamı, açık (kWh/yıl) | 2996,5 | 2998,6 | 3002,5 |
| Kutu toplamı, gölgeli (kWh/yıl) | 2487,6 | 2515,8 | 2545,6 |

- Kutu "gölgeli, açıktan % daha az": **16,1** (bant **15,2–17,0**)
- Yüzlerde bant: güney 13,3 (11,7–15,1), batı 52,3 (51,2–52,9), üst 8,9
  (8,9–9,0), kuzey 50,6 (50,3–50,7), doğu −0,5 (−0,8 – −0,2)
- Kutunun kendi taban pikselleri: iki konumda da ilk 3 m içinde ışını
  kesen taban pikseli yok (taban DSM'i zeminle ±3 cm, en kötü −9 cm).

## K-022 – Tam piksel geçişi (DDA) üretim çekirdeği (2026-12-13)

Kaynaklar: `annual_dose.json`, `shadow_validation.json`,
`solweig_comparison.json` (üçü de DDA ile yeniden üretildi).

Yeni testler (`test_shadow_dda.py`, 6 test): analitik kulede gölge kenarı
±2 cm ✅; köşeyi 2 cm sıyıran ışını DDA yakalıyor, 0,25 m adım kaçırıyor ✅;
rastgele şehirde 1 mm adım DDA'ya eşit ya da daha güneşli, tersi hiç yok ✅;
sınırda başlayan nokta ışının girdiği pikseli görüyor ✅; başlangıç
pikseli, kenar ve ufuk altı ✅. `test_shadow.py`: harita çekirdeği = sabit
adım (eşleşik) ve DDA haritanın üst kümesi ✅.

| Ölçü (kutu, kWh/yıl) | 0,5 m | 0,25 m | 0,125 m | 0,05 m | DDA (sonuç) |
|---|---|---|---|---|---|
| Açık | 3002,5 | 2998,6 | 2996,5 | 2995,3 | **2994,8** |
| Gölgeli | 2545,6 | 2515,8 | 2487,6 | 2474,4 | **2469,9** |
| Gölgeli % daha az | 15,22 | 16,10 | 16,98 | 17,39 | **17,53** |

- Tek yönlülük: iki konumda her adımda "adım gölge, DDA güneş" 0 ✅
- Yüz ızgarası yakınsaması (DDA ile, gölgeli): 0,25 ile 0,125 m arası
  batı 125,32 / 124,95, güney 357,09 / 356,67 kWh/m² (≤ %0,3) ✅
- M4: adım–harita 2 × 53 088 karşılaştırmada 0 uyuşmazlık ✅; DDA
  gölge / harita güneş 1048 (açık), 1370 (gölgeli); ters yön 0 ✅
- M6 kabul (eşleşik örnekleme, sabit adım): gölgeli +%1,47, açık +%0,39,
  göreceli −0,89 puan, kenar dışı uyum %99,90 / %99,86 ✅ (önceki koşuyla
  birebir aynı). Rust = resmi kod: 34,56 milyon pikselde 1 uyuşmazlık.
- M6 DDA (raporlanır, ölçüt değil): gölgeli 366,67 vs SOLWEIG 383,30
  (+%4,54), açık 446,36 vs 454,57 (+%1,84); göreceli DDA 17,85, SOLWEIG
  15,68 (−2,17 puan). "DDA güneş, SOLWEIG gölge" 0.
- Süre: DDA, 0,25 m adımla aynı (kutu ~8 s/konum, 1171 zemin pikseli
  ~70 s/konum); 0,05 m adım ~50 s/konum.

Önce / sonra (kutu, gölgeli konum açıktan % daha az):

| | Önce (K-021, 0,25 m adım) | Sonra (K-022, DDA) |
|---|---|---|
| Sonuç | %16,1 (bant 15,2–17,0) | **%17,5** (adım parametresi yok) |
| Kutu toplamı açık / gölgeli (kWh/yıl) | 2998,6 / 2515,8 | 2994,8 / 2469,9 |
| SOLWEIG farkı, zemin pikselleri (gölgeli / açık) | +%1,47 / +%0,39 | +%4,54 / +%1,84 (raporlanır) |

Adım yakınsaması 15,2 / 16,1 / 17,0 / 17,4 → 17,5: eski bant limiti
içermiyordu. Bu sayısal (ayrıklaştırma) hatasıydı ve DDA ile kalktı.

**Bilinen sınırlama – SOLWEIG ile kalan fark (model farkı, hata değil):**
DDA her pikseli DSM yüksekliğinde tam sütun sayar; SOLWEIG (ve harita
çekirdeği) komşu pikseli yalnızca merkezinde, 0,5 m adımlarla örnekler.
Zemindeki alıcıda DDA'nın fazladan bulduğu gölgenin %55–82'si alıcıdan
0,5 m içindeki, 15–25 cm daha yüksek komşu pikselden gelir: sütun duvarı
alıcıdan ~0,25 m ötede başladığı için alçak Güneş'te gölge verir. Ters
yönde ("DDA güneş, SOLWEIG gölge") hiç durum yok. İki sonuç aynı DSM'in
iki ayrıklaştırmasıdır; gerçek değer ölçümsüz bilinemez. Sütun modeli
yere yakın alıcıda kötümser olabilir; gerekirse yakın alan yüzey modeli
(bilinear) sonraki adımdır. Kutu toplamında DDA ile 0,25 m adım arası
fark açık konumda %0,13, gölgeli konumda %1,8.

## M7 – Parametrik yerleştirme (K-023, 2026-12-13)

`pytest` (çevrimdışı, Python 3.13, `[solweig]` kurulu değil): **99 geçti**,
7 atlandı (SOLWEIG testleri), 2 ağ testi seçilmedi. Yeni: `test_placement.py`
(12 test). Kanıt: `python -m pantarhei.reproduce_placement` →
`decisions/evidence/placement.json` (641 s, 4 çekirdek); harita GeoTIFF ve
görsel (`python -m pantarhei.viz placement`) git dışı `outputs/m7/`.

Harita: iki konumu kapsayan 100 × 150 m, 2 m ızgara, yaw 0, yüz merkezli
tarama; pencere AHN ızgarasına hizalı, 360 m (tampon 285 m, K-014).

| Ölçü | Değer |
|---|---|
| Harita noktası / geçerli | 3876 / 2406 (geçersiz: taban zemin değil 1020, tabanda DSM/DTM yok 239, merkezde DTM yok 211) |
| Kutu toplamı yüzdelikleri (kWh/yıl) | p0 377,8 · p5 1528,8 · p25 2275,8 · p50 2752,3 · p75 3028,9 · p95 3069,1 · p100 3083,4 (gölgesiz 3147,6) |
| En çok doz alan yüz | üst 2382 noktada; doğu 8, batı 9, güney 7 |
| Açık konum (tarama / tam) | 2993,5 / 2989,1; haritada yüzdelik 67 |
| Gölgeli konum (tarama / tam) | 2548,2 / 2475,0; haritada yüzdelik 39 |
| Gölgeli, açıktan % daha az (tam) | 17,2 (M5: 17,5) |
| En az / en çok yerleşim (tam, yönelim aranmış) | 258,8 (yaw 15) / 3219,7 (yaw 120) kWh/yıl |

Doğrulama:

- yaw 0 yerleşim, M5 `box_dose` ile birebir (sentetik sahne, 0,25 m ve
  merkez örnekleme) ✅; 90° dönüşte gölgesiz yüz dozları analitik olarak
  yer değiştirir ✅; 180° dönüşte gölgeli toplam aynı (rel 1e-9) ✅.
- Maskeleme: taban altındaki alçak cisim (0,3 m) maskelenince sonuç düz
  zeminle aynı ✅; iki gerçek konumda taban pikselleri DSM = DTM, maskeleme
  M5'i değiştirmiyor (2994,8 / 2469,9) ✅.
- Harita penceresi ile M5 penceresi arasında aynı konumda tam hesap farkı:
  açık −%0,19, gölgeli +%0,21. Kaynak: M5 pencereleri hizasız (PDOK WCS en
  yakın komşu yeniden örnekler, piksel ≤ 0,25 m kayar; iki konum
  penceresinde aynı yer farklı AHN pikseline düşebiliyor) ve Güneş harita
  merkezinde tek kez hesaplanıyor. Göreceli sonuç 17,5 → 17,2.
- Tarama hatası (yüz merkezi / tam): haritanın en yüksek 10 noktasında
  −%0,06…+%0,08 (açık alanda tarama yeterli); en düşük 10 noktada medyan
  +%0,35, aralık −%5,95…+%11,3, Spearman 0,88 (gölge kenarında tek nokta
  kısmi gölgeyi görmüyor). Gruplar ayrık (en düşük tam 771,7 < en yüksek
  tam 3079,2) ✅. Gölgeli konumda tarama +%2,96, açıkta +%0,15.
- Yönelim etkisi: açık alanda kümeler içinde yönelimler arası fark %4,0–4,5;
  gölgeli/kapalı kümelerde %20–38. İnce arama (±1,5 m, 0,5 m) en düşük
  kümede taramayı 377,8 → 254,1'e indirdi: gölge manzarası metre ölçeğinde
  süreksiz, ızgara aralığı sonucu belirler.

Sınırlamalar: harita alanı parkın dışını da (bahçeler, ağaç kuşağı
kenarı) kapsar; en az doz alan yerleşimler yoğun ağaç kuşağının kuzey ve
doğu kenarında. AHN yapraksız (K-008) ve ağaç opak; harita "engelli/açık"
haritasıdır. Sonuç doğrudan ışınımdır (K-004).
