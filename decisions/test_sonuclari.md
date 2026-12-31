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

## M8 – İklim ve bozunma (K-024, 2026-12-14)

`pytest` (çevrimdışı, Python 3.13, `[solweig]` kurulu): **140 geçti**, 2 ağ
testi seçilmedi. Yeni: `test_sky.py` (10), `test_climate.py` (24). Kanıt:
`python -m pantarhei.reproduce_climate` → `decisions/evidence/climate.json`
(~75 s; SOLWEIG SVF dahil ~4 dk).

Seçimler ve kaynaklar: `decisions/m8_decisions.md`. Bütün sonuçlar göreceli
(K-002); "toplam ışınım" artık difüz dahil (K-004).

Hava (PVGIS TMY, yıllık): GHI 1064,8, DHI 582,0 (%54,7 difüz), DNI 963,9
kWh/m². ISO 9223 ıslaklık süresi 4742 saat. Hava sıcaklığı ort. 10,6 °C,
en çok 29,2 °C.

Kutu toplamları (11 m², kWh/yıl; indeks Ea = 55 kJ/mol, p = 1, göreceli birim):

| Ölçü | Açık | Kısmen gölgeli | Gölgeli % daha az |
|---|---|---|---|
| Doğrudan (M5) | 2994,8 | 2469,9 | 17,53 |
| Gök (doğrudan + difüz) | 6080,8 | 5271,4 | 13,31 |
| Toplam (+ yerden yansıma) | 7182,9 | 6373,5 | 11,27 |
| UV-A | 339,5 | 299,6 | 11,75 |
| Bozunma indeksi | 722 822 | 623 374 | 13,76 |
| Yüzey ıslaklık süresi (saat, alan ort.) | 1290 | 1226 | 64 saat az |
| Yüzey sıcaklığı, en çok (°C) | 71,4 | 71,5 | – |

İndeksin Ea × p bandı (gölgeli % daha az): Ea 30,2 / 55 / 85,6 kJ/mol ile
p = 1'de 13,1 / 13,8 / 14,2; p = 0,7'de 11,6 / 12,9 / 13,9. Doğrudan
ışınımdaki %17,5'lik fark, difüz ve UV eklenince %11–14'e iner.

Yüzler (açık / gölgeli): F_gök üst 0,936 / 0,910, güney 0,433 / 0,335,
batı 0,424 / 0,229, doğu 0,305 / 0,362, kuzey 0,269 / 0,353. Toplam ışınım
(kWh/m²) üst 1026,7 / 959,1, güney 847,3 / 716,3, batı 665,9 / 387,4, doğu
531,0 / 557,7, kuzey 264,0 / 296,3. Gölgeli konumun kuzey ve doğu yüzleri
açıktan fazla alır (açık konumun kuzeyinde ve doğusunda daha yüksek ufuk).

M7 yerleşimleri (harita penceresi, taban maskeli): en az doğrudan doz alan
(yaw 15) / en çok (yaw 120): doğrudan 258,8 / 3219,7; gök 1404,2 / 6714,9;
toplam 2506,3 / 7817,0; UV-A 92,4 / 375,5; indeks 98 139 / 784 774
(%87,5 az); ıslaklık 589 / 1497 saat.

Doğrulama:

- Hay–Davies, pvlib `haydavies` ile 5 yüzde birebir (≤ 1e-6 W/m²); yerden
  yansıma `get_ground_diffuse` ile birebir; Spencer I0 ve Young (1994) hava
  kütlesi pvlib ile birebir ✅.
- Gölgesiz yatay: Σ doğrudan + Σ DHI, PVGIS GHI'den −%0,067 ✅. Doğrudan
  bileşen M5 ile birebir (2994,8 / 2469,9) ✅.
- SVF analitik: engelsiz yatay 1, dikey 0,5, eğik (1 + cos β)/2; düzgün
  ufukta kapalı form; uzun kanyon tabanı cos(atan(2H/W)) (Oke 1987) 360
  azimutta ±0,01 ✅. Ufuk profili DDA nokta ışınıyla tutarlı (ufuk ± 0,05°
  testi, 50+ ışın) ✅.
- SVF azimut yakınsaması: 72 ile 144 azimut arası yüz ortalaması farkı
  ≤ 0,004 (en çok gölgeli üst: 0,9096 / 0,9107) ✅.
- Enerji dengesi: bilinen T*'ı geri bulma (1e-6 K), güneşsiz denge = T_hava,
  doğrusallaştırılmış kapalı çözüm, açık gece hava altına soğuma; toplu
  model sabit zorlamada kararlı çözüme yakınsar; örtük Euler Δt = 3600 s
  ≫ τ'da sınırlı (açık Euler bu adımda patlar) ✅.
- Kararlı kabul: 5 mm PE duvarın zaman sabiti gündüz medyan 8,5 dk, %95'lik
  12,5 dk; 30 dk'yı aşan gündüz saati yok. Toplu model en büyük sıcaklığı
  71,4 → 70,4 °C değiştirir, göreceli indeksi 13,76 → 14,07 ✅.
- UV-A: yatay global 60,2 kWh/m² (GHI'nin %5,66'sı; Laguarda & Abal LES
  ortalaması %5,6); doğrudan oranı c_b %4,07 (773 açık saatten); yıllık UV-A
  difüz payı %67,4; negatif difüz saati 0; kt kırpılan saat 150.

Duyarlılık (gölgeli % daha az, indeks Ea 55 / p 1; açık konum en çok °C;
açık konum yüzey ıslaklık saati):

| Varyant | İndeks farkı | En çok °C | Islaklık (s) |
|---|---|---|---|
| Ana (ISO 6946 h_c, ε 0,92, kararlı) | 13,76 | 71,4 | 1290 |
| h_c × 0,7 / × 1,3 | 13,98 / 13,56 | 78,5 / 66,0 | 1616 / 1067 |
| ε 0,85 / 0,97 | 13,82 / 13,71 | 73,9 / 69,7 | 1215 / 1342 |
| Toplu model (5 mm) | 14,07 | 70,4 | 1237 |
| UV açık gün difüz payı 0,40 / 0,50 | 13,86 / 13,66 | – | – |
| UV 3A: global pay × yüz ışınımı, ayrım yok | 12,51 | – | – |

3A satırı (2026-12-14, kullanıcı isteği): ayrım kalkınca gölgeli konumun UV-A
açığı %11,75 → %10,01, indeks farkı %13,76 → %12,51 (Ea × p bandı 10,3–13,2).
Beklenenin tersine ayrım farkı büyütüyor. Sebep yerden yansıma: 3A'da UV
yansıması geniş bant albedosuyla (0,23) hesaplanır ve iki konumda aynı olan
bu terim farkı seyreltir; ayrımlı modelde UV albedosu 0,015. Gökten gelen
kısımda ayrımın etkisi ters yönde (difüzce zengin UV farkı küçültür), ama
yansıma etkisi daha büyük.

Göreceli indeks farkı 3A dışındaki bütün varyantlarda %13,6–14,1; mutlak sıcaklık ve
ıslaklık süresi parametreye çok duyarlı (en çok sıcaklık 66–79 °C,
ıslaklık ±%25). Sonuç olarak yalnızca göreceli değerler raporlanabilir.

Model belirsizliği (gölgesiz yüz, yıllık gök difüzü, Perez − Hay–Davies):
güney +%9,4, batı +%4,8, doğu +%3,9, kuzey −%3,3, üst −%0,05. Perez dikey
yüzlerde güneye bakanı daha da artırır; konumlar arası farka etkisi
ölçülmedi (Perez'in ufuk bandı engelle modellenmedi).

SOLWEIG SVF (zemin pikselleri, 10 m, 153 yama; Rust 0.1.0b106): bizimki
ortalama −0,0167 (−%1,9) açık, −0,0246 (−%3,0) gölgeli; medyan |fark|
0,009 / 0,012; %95'lik 0,080 / 0,107; piksellerin %75 / %83'ünde bizimki
düşük. Alıcı +5 cm: −%1,2 / −%2,1. Konumlar arası SVF farkı bizde %6,35,
SOLWEIG'de %5,33 (modelimiz konum farkını biraz büyütüyor olabilir). Fark
K-022'deki sütun modeli etkisiyle aynı yönde (yere yakın alıcının dibindeki
komşu piksel alçak gökyüzünü kapatır). Kullanıcı kararı (2026-12-14):
ölçüt yok, yalnız rapor; ölçüt sonuçlar görüldükten sonra konmadı.
Karşılaştırma zemin pikselinde yatay SVF'dir, kutu yüzü SVF'sini
doğrulamaz; yüz SVF'sinin doğrulaması analitik testlerdir.

Eksik veri: DSM NaN örnekleri sayıldı (açık konum gök ışınlarında 574 689,
güneş ışınlarında 1 833 076; pencerenin %6,7'si veri yok, su vb.), engel
sayılmadı. TMY'de eksik değer yok.

Sınırlamalar: yerden yansıma gölgesiz GHI ile (gölgeli yerde fazla; M7 en
az yerleşimde toplamın %44'ü yansıma, bu yüzden karşılaştırmada "gök"
satırı esas); engellerin yansıması ve ısıl yayımı (hava sıcaklığında kara
cisim kabulü) basit; iki konum aynı rüzgârı görür; arka yüz yalıtılmış
(tepe sıcaklıkları üst sınır); yağış yok, ıslaklık yalnızca yoğuşma; UV
katsayıları başka iklimlerden (Uruguay, İspanya); geniş bant UV-A, PE etki
spektrumu yok; AHN yapraksız (K-008), yazın F_gök yüksek.

## M9 – Portfolyo sürümü (2026-12-14, K-025)

Testler: `pytest` → 145 geçti, 7 atlandı ([solweig] kurulu değil),
2 seçimsiz (ağ). Yeni: `shadow_map(region=...)` tam haritanın kesitiyle
birebir aynı (4 Güneş konumu, kenar ve NaN bloğu dahil); güneşlenme
haritası analitik sahnede (açık zemin = Güneş üstte saatleri, doz =
Σ DNI·sin h; bina kuzeyi hep gölgede; özdeş günlerde 7. gün örneklemesi
her günle birebir); demo karşılaştırıcısının toleransı ve atlanan dallar.

Yeniden üretim (bulutta, temiz veri indirmesiyle; Python 3.13, numpy 2.5,
pandas 3.0, pyproj 3.8, rasterio 1.5): M5 `annual_dose.json` 324 değer,
M8 `climate.json` 925 değer (SOLWEIG SVF dalı atlandı), M7
`placement.json` 515 değer, commit'li kanıtla **birebir** aynı (fark 0).

Güneşlenme haritası (M7 harita alanı, 46 934 zemin pikseli, 0,5 m; her
gün, 4 461 Güneş konumu, ~10 dk tek çekirdek): ortalama 2 659 sa/yıl
(Güneş üstte 4 461 sa); kutu merkezi pikseli açık 3 527 sa, kısmen
gölgeli 2 755 sa; yatay doğrudan doz harita ortalaması 380 kWh/m².
Bölge-kısıtlı çekirdek tam pencereye göre ~35 kat ucuz (200 × 300 piksel
yerine 1440²); tam yıl başta 1–3 sa sanılıyordu.

Gün örneklemesi (her 7. gün, ofset 0, 53 gün, ölçek 365/53; referans her
gün = 7 ofsetin birleşimi):
- Geometrik saat: |hata| p50 22 sa, p95 47 sa, en çok 90 sa; ortalama
  −22 sa (−%0,8; ofset 0 hem ilk hem son günü, ikisi de kış, içerir).
  7 ofsetin harita ortalaması 2 637–2 663 sa.
- DNI ağırlıklı doz: |hata| p50 %9,5, p95 %15,9; ofsete göre harita
  ortalaması 344–416 kWh/m² (referans 380). Hata geometriden değil,
  bulutlu/açık gün örneklemesinden gelir (TMY günleri arası DNI oynaması).
- Kullanıcı kararı: ana harita her gün; 7. gün yalnız demoda hızlı kontrol.

Demo (`python -m pantarhei.demo`, veri zaten indirilmiş, 7,5 dk): PASS
`annual_dose.json` 324 değer, `climate.json` 925 değer (1 dal atlandı:
SOLWEIG SVF), `sunshine.json` 44 değer (2 dal atlandı: her gün ve
örnekleme hatası, yalnız tam koşuda); fark 0.

## M10 – Kaynaklı hasar modeli (K-026..K-029, 2026-12-15)

Komut: `python -m pantarhei.reproduce_damage` → `decisions/evidence/damage.json`
(~55 s; iki koşu bayt bayt aynı). Malzeme: katkısız referans HDPE
(Fairbrother ve ark. 2019), ölçüt kopma uzaması < %20. Sonuçlar ticari
ürün ömrü değildir.

Testler (`tests/test_damage.py`, `test_spectral.py`, `test_pvgis.py`):
sabit laboratuvar koşulu kendi Q_i'siyle laboratuvar süresini birebir
verir (3 nokta); parçalı model üç noktadan geçer ve uç parçaların eğimiyle
(8,8 / 63,4 kJ/mol) dış değerler; I^p ve Arrhenius ölçeklemesi; birikimin
saat içi doğrusal ara değeri, ulaşılmazsa NaN, NaN girdi NaN; yıllık
döngüde başlangıç saati; yamuk bant integrali analitik; SPECTRL2 oranının
fiziksel yönü (> 1, difüz > doğrudan, Güneş alçaldıkça küçülür); ERA5
yatay + iki eksenli seri birleştirme. pytest: tümü geçti (özet PR'da).

Kalibrasyon: Q_i (Ea 30,2, p 0,79, T_ref 30 °C) 50 / 40 / 30 °C → 10 260 /
15 227 / 11 608 (W/m²)^p·h; ana Q geometrik ortalama 12 195, bant min–maks
(×0,84–1,25). Laboratuvar şiddeti doz/süreden 60,19 W/m².

UV bandı (SPECTRL2, ozon 0,31 atm-cm, AOD500 0,1; 295–300 nm ızgarada yok,
ihmal): Utrecht 295–400 / 315–400 UV ağırlıklı doğrudan 1,010, difüz
1,026. Ozon 0,27 / 0,35 ve AOD 0,05 / 0,3 ile kutu süreleri < %0,5 değişir.

Florida 2016 (Homestead, ERA5 saatlik; nem/IR/basınç TMY'den; başlangıç
3 Ağu 00:00 EDT). Güneş: PVGIS H_sun ile ortalama fark −0,04°.
- UV zinciri: ilk 1512 h'te modelin 295–385 nm dozu 58,5 MJ/m² (5°),
  ölçülen 56,7 (+%3,2); 0° 57,8, 45° 51,6. Tüm dönem (3 Ağu – 25 Eki,
  1992 h; makale "2016 h" diyor) model 73,6, ölçülen 79,0 (−%7).
  Ölçülen doz 295–400 nm'ye çevrilince 73,6 MJ/m² (planlamada ~74).
- Panel sıcaklığı: Utrecht ısıl parametreleriyle (α = 0,80) model ort.
  34,1 °C, en çok 81 °C, > 30/40/50 °C süre %41,6 / 29,4 / 16,8; ölçülen
  29 °C, 54 °C, %35 / 14 / 1. Etkin α ölçülen ortalama + üç aşım
  süresine uydurulunca α = 0,41 (RMS 0,5): 29,6 °C, 56 °C, %35,7 / 13,8 /
  1,5 (en yüksek değer uydurmaya girmedi, yine tuttu).
- Tahmin / gözlem (1512 h), 5° (ana):
  uydurulmuş α: **0,77** (1167 h), Ea×p×Q bandı 0,65–1,04, eğim 0–45°
  0,77–0,90, parçalı model 0,79 → kabul (0,67–1,5) **geçti**;
  α = 0,80: 0,50 (756 h), bant 0,36–0,65, eğim 0,50–0,63, parçalı 0,28 →
  kalırdı. Uydurulmuş α'da hasarın %4,5'i 30 °C altında, %11'i 50 °C
  üstünde; α = 0,80'de %70'i 50 °C üstünde.
- Model ölçülenden erken gevrekleştiriyor (0,77). Olası nedenler (ölçülmedi):
  dış ortamdaki günlük döngü ve nem, numune yüzeyi ≠ panel arka yüzü
  sıcaklığı, bulutlu saatlerde açık gök spektrumu, Q'nun 30–40 °C
  noktası (Arrhenius'tan en uzak nokta, Q bandının üst ucu).

Utrecht (TMY tekrarlı, K-019; yüz başına eleman ortalamalı hız):
| Yerleşim | İlk yüz | Süre, yıl (gün) | Bant, yıl | Parçalı | Alan ort., yıl |
|---|---|---|---|---|---|
| Açık | üst | 0,343 (125) | 0,273–0,448 | 0,287 | 0,640 |
| Kısmen gölgeli | üst | 0,362 (132) | 0,288–0,472 | 0,300 | 0,727 |
| M7 en az | üst | 1,286 (469) | 0,962–1,791 | – | 2,694 |
| M7 en çok | üst | 0,333 (122) | 0,266–0,435 | – | 0,585 |

Göreceli (süre oranı, gölgeli / açık): üst 1,06, güney 1,18, batı 2,01,
doğu 0,94, kuzey 0,84, alan ortalaması 1,14. M7 en az / en çok: alan
ortalaması 4,6, üst 3,9.

Başlangıç mevsimi: sonuç aylar mertebesinde olduğu için yıl ortalaması
yanıltıcı. Açık konum üst yüz: Haziran başı 54 gün, Eylül başı 247 gün
(×4,6). Yaz başlayan numune yazı tamamen görür.

Sıcaklık dış değerlemesi: Utrecht'te hasarın %30–96'sı 30 °C altında
(kuzey yüz %96), %0–20'si 50 °C üstünde birikiyor; parçalı model (30 °C
altında 8,8 kJ/mol) süreleri %15–30 kısaltır. Bu, sonuçların ana
belirsizliğidir ve Ea×p×Q bandına dahil değildir.

Sınırlamalar: laboratuvar 30–50 °C, < %5 RH; SPHERE spektrumu ≠ güneş
(bant oranı yalnız enerjiyi çevirir, etki spektrumu yok); doğrusal
birikim (toplanabilirlik) varsayımı; ıslaklık ve yağmur yok; ölçüt
"yüzey gevrekleşmesi" (0,73 mm film), kalın cidarlı parça için değil;
Utrecht kutusu yeşil PE (α = 0,80, K-011), ama kinetik katkısız doğal
HDPE'den.

## K-030 – Sıcaklık modeli bandı (2026-12-18)

Enerji dengesi (α = 0,80) Florida'da paneli fazla ısıttığı için (K-029)
Utrecht süreleri iki ampirik PV modül modeliyle de hesaplandı (Faiman:
u0 = 25, u1 = 6,84, rüzgâr 1,5 m; SAPM açık raf cam/polimer: a = −3,56,
b = −0,075, rüzgâr 10 m). Uydurma yok; pvlib `faiman` ve `sapm_module`
ile birebir (test). Ana Ea, p, Q.

| Yerleşim | Enerji dengesi | Faiman | SAPM | Üst yüz en yüksek T (EB/F/S) |
|---|---|---|---|---|
| Açık, üst yüz | 125 gün | 158 gün | 171 gün | 71 / 51 / 45 °C |
| Kısmen gölgeli, üst yüz | 132 gün | 168 gün | 181 gün | 72 / 51 / 45 °C |
| M7 en az, üst yüz | 469 gün | 510 gün | 525 gün | 63 / 45 / 41 °C |
| M7 en çok, üst yüz | 122 gün | 154 gün | 166 gün | 71 / 51 / 45 °C |

Göreceli (gölgeli / açık, alan ortalaması süre oranı): 1,137 / 1,129 /
1,126. M7 en az / en çok: 4,61 / 4,02 / 3,87. 50 °C üstü hasar payı (açık
üst yüz) %19 → %0,5 / %0; 30 °C altı payı %30 → %51 / %60 (Arrhenius dış
değerlemesi alt uca kayar).

Florida (eğim 5°, uydurmasız): Faiman ortalama 32,7 °C, en yüksek 62,7 °C,
oran 0,68; SAPM 31,9 / 55,0 °C, oran 0,72 (ölçülen 29 / 54 °C; kabul
0,67–1,5). Uydurulmuş α = 0,41 enerji dengesi 0,77.

Testler: `pytest` 161 geçti, 7 atlandı (SOLWEIG eki yok). Demo: 4/4 PASS.

## M11 – İklim senaryoları, K-031 (2026-12-21)

`python -m pantarhei.reproduce_scenarios` (~100 s) →
`decisions/evidence/climate_scenarios.json`. Bugünkü PVGIS TMY, KNMI'23
temel rakamlarıyla (kullanıcı raporu Tablo 1; mevsimlik, ülke ortalaması)
morph edildi. Zincir M10 ile aynı; bugünkü durum `damage.json` ile birebir
(açık / gölgeli üst yüz 125 / 132 gün). İki koşu bayt düzeyinde aynı.

Katkısız referans HDPE, kutunun üst yüzü (ilk gevrekleşen), enerji dengesi:

| Senaryo | Açık | Gölgeli | Değişim | Sıcaklık modeli bandı (açık) | Gölgeli/açık oranı | Üst yüz > 50 °C saat | > 50 °C hasar payı |
|---|---:|---:|---:|---|---:|---:|---:|
| Bugün | 125 | 132 | – | 125–170 | 1,137 | 141 | %19 |
| 2050 Ld (= 2100 Ld) | 115 | 121 | −8,2% | 115–158 | 1,134 | 183 | %23 |
| 2050 Ln (= 2100 Ln) | 116 | 123 | −7,0% | 116–160 | 1,135 | 177 | %23 |
| 2050 Hd | 112 | 118 | −10,5% | 112–153 | 1,134 | 200 | %25 |
| 2050 Hn | 116 | 122 | −7,3% | 116–158 | 1,135 | 184 | %23 |
| 2100 Hd | 101 | 106 | −19,5% | 101–136 | 1,131 | 278 | %31 |
| 2100 Hn | 107 | 112 | −14,9% | 107–142 | 1,133 | 241 | %29 |

Etki ayrıştırması (açık, alan ortalaması süre değişimi; dört senaryonun
bandı): 2050'de toplam −6,4…−9,6%, yalnız sıcaklık/nem −3,2…−6,0%, yalnız
ışınım −1,9…−4,0%. 2100'de toplam −6,4…−18,5%, sıcaklık −3,2…−14,7%,
ışınım −0,6…−4,5%. 2050'de ışınım artışı etkinin üçte biri ile %40'ı; yüksek emisyonlu
2100'de sıcaklık baskın.

Açık gök sınırı: senaryo başına 500–1100 saat kesiliyor; yazın hedef
ışınım oranının (örn. Ld ×1,058) ancak ×1,044'ü gerçekleşiyor. Sınırsız
varyant süreleri 1,5–3 puan daha kısaltır (2050: −7,8…−11,8%). Bu, ana
sonucun ışınım etkisini biraz küçük gösterdiği anlamına gelir.

Sıcaklık germe: germe katsayısı −0,14…+0,07; sonuçlar ±0,3 puan içinde
(ihmal edilebilir).

Arrhenius dış değerlemesi: enerji dengesiyle 50 °C üstü hasar payı %19 →
%23–31 (Faiman %0,5 → %1–6, SAPM ≈ 0). Isınma, laboratuvar aralığının
dışını büyütüyor; ampirik modellerde etkisi küçük.

Sınırlamalar: aşırı olay sıklığı değişmez (TMY günleri aynı); ülke
ortalaması deltalar; TMY ayları 2008–2023'ten (referans 1991–2020),
taban farkı düzeltilmedi (TMY zaten biraz ısınmış olduğundan ısınma
etkisi hafif fazla sayılıyor olabilir); KNMI "solar radiation" küresel
ışınım varsayıldı; rüzgâr değişimi (≤ 0,2 m/s) yok sayıldı.

Testler: `tests/test_morph.py` (8): tablo tutarlılığı (mevsim ortalaması
= yıllık satır, yuvarlama içinde), mevsim ortalamasını koruma, sıfır delta
= özdeşlik, açık gök sınırı, germe, geometri ölçekleme.

## Nesne şekli (K-032, 2026-12-21)

Kanıt: `python -m pantarhei.reproduce_shape` → `decisions/evidence/shape.json`
(239 s, 4 çekirdek). Şekiller taban 2,0 × 1,0 m, uzun kenar doğu-batı:
kutu (K-010), basamak (L kesit; güney yarısı 1,5 m, kuzey yarısı 0,75 m),
eğik kapak (kuzey 1,5 m, güney 1,0 m; üst yüz güneye 26,6°).

| Konum, şekil | Alan ort. (gün) | %5 alan (gün) | Sıcaklık modeli bandı, %5 (gün) | İlk yüz |
|---|---:|---:|---:|---|
| Açık, kutu | 234 | 125 | 125–170 | ust |
| Açık, basamak | 260 | 125 | 125–170 | ust |
| Açık, eğik kapak | 211 | 100 | 100–148 | egik_ust |
| Gölgeli, kutu | 266 | 132 | 132–181 | ust |
| Gölgeli, basamak | 297 | 132 | 132–181 | ust |
| Gölgeli, eğik kapak | 239 | 107 | 107–160 | egik_ust |

Kutuya göre süre (açık / gölgeli): basamak alan ort. 1,112 / 1,116, %5
1,00; eğik kapak 0,905 / 0,899, %5 0,801 / 0,809. Gölgeli / açık: alan ort.
1,133–1,145, %5 1,056–1,066 (şekle duyarsız).

Kendi gölgesi: basamağın alçak üst yüzünün doğrudan dozunun %72,1 (açık) /
%75,8'i (gölgeli) yüksek kısmın gölgesinde; diğer yüzlerde 0. Alçak üst yüz
F_gök 0,62 (nesne payı 0,283), basamak alnı F_zemin 0,29 (alçak üst yüzü
görür). Bu yüzde alan ortalaması 0,85–0,91 yıl, en hızlı eleman 0,45–0,48
yıl (kuzey kenarı): yüz içi fark ~2×.

Doğrulama:
- Kutu, mesh yolundan K-018 ızgara noktalarıyla: güneşli, F_gök, F_zemin
  dizileri M5/M8 yolu ile birebir (en büyük fark 0).
- Kutu, mesh bölmesi ızgaraya karşı (örnekleme farkı): yüz dozu −1,14…+0,06%
  (büyük farklar küçük dozlu kuzey ve gölgeli güney/batı yüzlerinde), F_gök
  ≤ 0,003.
- Bölme yakınsaması (gölgeli, basamak; 331 / 1098 / 4198 eleman): yüz dozu
  0,25→0,125 m ≤ %0,6 (alçak üst yüz 103,6 → 104,2 kWh/m²); alan ort. ve
  %5 süreleri 0,815 / 0,361 yıl, değişmiyor.
- Yön kümesi yakınsaması (alt azimut, ε adımı): (2, 2°) / (4, 1°) /
  (8, 0,5°) alçak üst yüz nesne payı 0,28238 / 0,28316 / 0,28319.
- Analitik testler (`tests/test_shape.py`): basamak gölge derinliği
  Δh/tan h (bir şerit içinde), eğik Güneş Δh·cos Δaz/tan h; uzun duvar
  görüş faktörü (1 − d/√(d² + H²))/2 ve paralel şerit sin 45° (≤ 3e-3);
  dışbükey şekillerde 200 rastgele Güneş'te kendi gölgesi yok; ofset
  1e-9…1e-3 m duyarsız; aşağı bakan yüz F_gök kapalı formu.

Bulgu (önceden var olan): gölgeli konumda kutu tabanının 0,25 m genişletilmiş
izdüşümünde DSM − DTM = 0,64 m bir piksel var (`check_site`: "taban zemin
değil"). M5–M11 sabit konumlarda taban maskelemesi yapmıyordu; bu sonuçlar
da aynı kuralla (maskesiz) hesaplandı. Etkisi ayrı bir iş olarak
incelenebilir.

Sınırlamalar: nesnenin kendi yüzlerinden yansıma ve çoklu yansıma yok
(iç köşe biraz az ışık alır); dikdörtgen olmayan taban izi gerekmedi; M7
haritası şekillerle yeniden çıkarılmadı.

Testler: `pytest` 206 geçti, 7 atlandı (SOLWEIG eki yok). Yeni:
`tests/test_mesh.py` (18), `tests/test_shape.py` (19).

## Hizalı pencere, taban maskeleme ve bitişik cisim (K-033, 2026-12-22)

M5, M8, M10, M11 ve şekil sonuçları ortak sahneyle (`sites.py`) yeniden
üretildi. Önceki bölümlerdeki sayılar o günkü (hizasız) pencereye aittir.

| Büyüklük | Önce | Sonra |
|---|---:|---:|
| Kutu, açık / gölgeli (kWh/yıl) | 2994,8 / 2469,9 | 2989,1 / 2475,0 |
| Doğrudan, gölgeli % daha az | 17,5 | 17,2 |
| Gök / toplam / UV-A, % daha az | 13,3 / 11,3 / 11,8 | 12,9 / 10,9 / 11,3 |
| Bozunma indeksi (Ea 55, p 1), % daha az | 13,8 | 13,5 |
| Üst yüz gevrekleşme, açık / gölgeli (gün) | 125 / 132 | 125 / 132 |
| Gölgeli/açık süre oranı (alan ort.) | 1,137 | 1,132 |
| M11 oran bandı (2050, 2100) | 1,131–1,135 | 1,127–1,130 |

Konum duyarlılığı (doğrudan, gölgeli % daha az): cisimsiz 14,9 (toplam 9,2,
UV-A 9,5, indeks 11,6); kutu 2 m yarıçapta 1 m adımla kaydırılınca 13
yerleşimin 10'u geçerli, en az / medyan / en çok 14,5 / 16,9 / 20,9 (açık
konum yerinde sabit). Açık konumun kendi yayılımı %1,7. Bitişik cismin
etkisi (2,3 puan), pencere değişikliğinin etkisinden (0,3 puan) büyük.

Doğrulama:
- M5 kutu toplamları M7'nin bağımsız tam hesabıyla aynı (2989,1 / 2475,0):
  aynı girdi, iki kod yolu.
- Sabit adım → DDA yakınsaması yine tek yönlü: 15,1 / 16,0 / 16,7 / 17,1 → 17,2.
- Kutu, mesh yolundan ızgara noktalarıyla M8 yolu ile birebir (fark 0).
- M7 en az / en çok yerleşimleri ve SOLWEIG SVF bloğu değişmedi (beklenen).
- Konumlardan pencere kenarına en az 300 m tampon (test, K-014).

Tekrarlanabilirlik notu: hesap sırasında PVGIS bakımdaydı. Utrecht TMY'si
yerel kopyadan alındı, SHA-256'sı commit'li kanıtla aynı. `damage.json`
içindeki Florida bloğu yeniden hesaplanmadı, önceki kanıttan aynen taşındı
(Utrecht penceresinden bağımsız, kodu değişmedi); PVGIS açılınca
`python -m pantarhei.demo` ile denetlenmeli.

Testler: `tests/test_sites.py` (6): cisim ana sonuçta kalır, varyantta
silinir; uzak engel silinmez; geçersiz taban hata verir; cisim dozu yalnız
azaltır; komşuluk ızgarası; tampon.

## Tekrar üretilebilirlik (2026-12-24)

Kilit dosyası (`requirements-lock.txt`, Python 3.13), CI (çevrimdışı
`pytest`, 3.13 kilitli + 3.11 güncel), repo kökü denetimi, Florida verisi
ve okunan commit'li kanıtların SHA-256'ları. Kanıt M5 → M7 → M8 → M10 →
M11 sırasıyla yeniden üretildi; yalnız yeni SHA satırları eklendi, hiçbir
sayı değişmedi.

Testler: `pytest` 219 geçti, 2 atlandı. `demo --full`: 5/5 PASS
(placement 516, annual_dose 387, climate 943, sunshine 44, damage 1213
değer, 0 fark).

## Küçük temizlik (2026-12-25)

DDA geçişi tek kopyada (`traversal.py`; `shadow.point_sunlit` ve
`sky.horizon_dda` kullanır), `Raster.fractional_rowcol` public,
`failure_time_h` eşik 0 → 0 h, `uv.py` yükseklik notu (görünür yükseklik;
h ≥ 7°'de hava kütlesi farkı ≤ %1,5, f_UV ≤ %0,3). ruff temiz; mypy
çekirdek modüllerde temiz (betikler kapsam dışı). Kanıt değişmedi.

Testler: `pytest` 220 geçti, 2 atlandı. `demo --full`: 5/5 PASS, 0 fark.

## Bölge ayarı (2026-12-27, K-034)

Eski ve yeni kod aynı girdiyle (gerçek AHN, yapay hava, 6 m ızgara,
küçültülmüş arama) karşılaştırıldı: ayar dosyasının adı dışında çıktı
birebir aynı. İndirilen Utrecht AHN dosyalarının SHA-256'sı M7 kanıtıyla
aynı. Valkenburg yalnız ayar dosyasıyla uçtan uca çalıştı (yapay hava).
PVGIS kapalı olduğundan gerçek TMY ile M7 yeniden üretimi yapılmadı.

Testler: `pytest` 225 geçti, 8 atlandı (isteğe bağlı paketler).

## Karo haritası ve web sayfası (2026-12-31, K-035)

Utrecht, 100 × 150 karo, gerçek TMY (SHA-256 M7 kanıtıyla aynı): 0° yönde
8568, 90° yönde 8707 uygun karo; hız engelsiz kutunun %21–98'i.

- Yüz merkezi ile 0,25 m ızgara farkı (40 karo): medyan %0,2, en çok %3,8.
- Karoya oturtma hatası (299 rastgele yer): medyan %0,1, %95'i ≤ %2,1, en
  çok %8,6; %1'inde %5'i aşıyor.
- Tutarlılık: doğrudan doz M7 fonksiyonuyla aynı (test); gölgeli konumun
  tam karosu bitişik cisim yüzünden kapalı, çevresindeki 2 m içinde uygun
  karolar açık konumdan %10–16 yavaş (M8 indeksi: %13,5).
- Sayfa Chromium'da 1280, 720 ve 390 px genişlikte denendi: sürükleme,
  döndürme, koordinat, geri alma, yasak karo uyarısı.

Testler: `pytest` 256 geçti, 7 atlandı; ruff ve mypy temiz.
