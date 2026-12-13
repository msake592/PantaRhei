# Kararlar

Bu dosya projenin tek karar kaydıdır. Yalnızca sonucu gerçekten etkileyen
kritik kararlar buraya yazılır; küçük ve geri alınabilir seçimler kayıt
açılmadan, işin içinde kısaca söylenip geçilir.

Eski K-001..K-013 kayıtları tek bir tabloda toplandı (numaralar kodda ve
belgelerde geçtiği için korundu). Ayrıntıları git geçmişinde:
`git log --diff-filter=D -- decisions/`.

## Kesinleşmiş kararlar

| No | Karar |
|---|---|
| K-001 | Ürün, ömür tahmini değil, konumlar arası **göreceli güneş maruziyeti karşılaştırmasıdır**; tek pilot bölgeli kavram kanıtı. |
| K-002 | Kaynaklı doz–hasar katsayısı yoksa mutlak ömür/hasar tahmini üretilmez; yalnızca "B, A'dan %X daha az alır". |
| K-003 | Kapsam sırası: MVP (doğrudan ışınım) → difüz/UV/sıcaklık → hasar modeli → iklim senaryoları. |
| K-004 | MVP yalnızca doğrudan ışınımdır; sonuçlara "toplam ışınım" denmez, açık/gölgeli farkın abartıldığı uyarısı yazılır. |
| K-005 | SOLWEIG yalnızca alan ölçeğinde ve çapraz doğrulamada (M6); nesne ölçeğindeki yüz bazlı hesap kendi çekirdeğimizin. CityShadeMapper (AGPL) yalnızca çıktı karşılaştırması. |
| K-006 | İklim girdisi PVGIS saatlik TMY; çok yıllık veri ve CMIP6 senaryoları ertelendi. |
| K-007 | Yol haritası tarihsiz, sıralı kilometre taşları; her taşın "bitti" kriteri analitik test veya bağımsız referans. |
| K-008 | Pilot ülke Hollanda: AHN 0,5 m DSM/DTM (CC0) + PVGIS TMY. Sınırlama: AHN yapraksız dönemde toplandı (gölgeli konumu olduğundan güneşli gösterir). |
| K-009 | Pilot: Utrecht, Leidsche Rijn / Grauwaart; aynı parkta ~85 m arayla kısmen gölgeli (OSM way 911547072) ve açık (911547088) aday. Sonuç "engelli konum" karşılaştırması olarak sunulur, "ağaç gölgesi" olarak değil. Ufuk açıları yeniden üretildi (`python -m pantarhei.reproduce_site_selection`, 300 m pencere): eski yöntem belgelenmemiş, değerler yönteme göre 0,3–12,5° farklı; gölgeli konum güneyde ve batıda yine daha engelli, seçim geçerli. Özet ±22,5° dilim en büyüğüdür (gölgeli / açık: güney 21,0 / 9,7°, batı 36,3 / 9,0°, doğu 20,6 / 23,1°, kuzey 20,3 / 40,5°); tek ışın değerleri kanıt dosyasında. Bkz. `decisions/evidence/site_selection.json`. **Senin seçimin:** dilim esas. |
| K-010 | Nesne: kutu, 2,0 × 1,0 × 1,5 m, yüzleri ana yönlere hizalı; eğik plaka MVP dışı. |
| K-011 | Malzeme: yeşil PE; α ≈ 0,80 (tek patent numunesi, US 2011/0151163 A1; opaklık belgelenmemiş, pigment NIR yansıtıcı). Kaynak notu: `reports/Renkli polietilen güneş soğurması.md`. |
| K-012 | Ham veri git dışında (`data/raw`); eksik veri NaN (asla 0); TMY zaman damgaları UTC ve olduğu gibi; `usehorizon=0` (bu konumda 0 ve 1 birebir aynı çıktı; yeniden doğrulandı, yıllık DNI 963,9 kWh/m²). |
| K-013 | Güneş geometrisi: **NOAA (Meeus, sadeleştirilmiş)**, `pantarhei.solar`. Spencer (1971) kendi ölçütünü geçmedi (SPA'ya göre 0,51°; 20 m engelde gölge kenarı 21 m'ye kadar, h ≥ 5° saatlerin %21'inde > 1 m; yıllık yüz farkı ≤ 0,5 kWh/m²); NOAA en fazla 0,33 m (0,008°/0,013°). Kabul: 20 m engelin gölge kenarı ≤ 1 m kayar; pvlib `nrel_numpy`, geometrik yükseklik, h ≥ 5°, 8760 TMY saati. Her saat **kendi kaynak yılında** değerlendirilir (sabit yıl: gölgede 6–8 m, yıllıkta ≤ 0,5 kWh/m² fark). Eski pvlib bulguları (h < 5° payları, doğu/batı kWh/m²) birebir yeniden üretildi. Kanıt: `python -m pantarhei.reproduce_solar_validation` → `decisions/evidence/solar_validation.json`. Alternatifler: Spencer + gevşek ölçüt; üretimde pvlib SPA (bağımsız referans kalmaz). **Senin seçimin:** NOAA ve kaynak yıl. |
| K-014 | Raster kenarı: `Raster.rowcol` pencere dışında hata verir (`contains` ile önceden denetlenir); ışın izleme kenara varan ışını engelsiz (açık gökyüzü) sayar. Bu yalnızca ~200–300 m tampon varsa güvenlidir. Kanıt: 100 m pencere açık konumda ~120 m uzaktaki güney-güneydoğu engelini (≈10°) kaçırıyordu; `fetch` varsayılanı artık 300 m. **Senin seçimin:** hem hata hem kenar kuralı. |
| K-015 | TMY zamanlaması ve gölgesiz yüz ışınımı (M3): her TMY saati **saat ortasında (+30 dk) tek anda** değerlendirilir; yüz ışınımı E = DNI · max(cos θ, 0), cos θ vektör yöntemiyle (n · s); h ≤ 0 ise bütün yüzler 0 (alt yüz dahil). Saat ortasında Güneş ufkun altındayken DNI > 0 olan 8 saat (0,41 kWh/m², yıllık DNI'nin %0,04'ü) atılır ve raporlanır; eksik veri olmadığı için NaN yapılmaz. Alternatif: saat içi 12 alt örnekle cos θ ortalaması; yıllık yüz farkı ≤ %0,8 (batı 288,7 / 286,3 kWh/m²), ama M4'te ışın izleme maliyeti 12 kat. Doğrulama: analitik testler + 8760 saatte `pvlib.irradiance.beam_component` (bağımsız eğim/azimut formülü, fark ≤ 1e-9 W/m²). Kanıt: `python -m pantarhei.reproduce_unshaded_irradiance` → `decisions/evidence/unshaded_irradiance.json`. **Senin seçimin:** saat ortası tek an; analitik + pvlib. Not: K-017 (kırılma) sonrası atılan saat 1'e iner (0,07 kWh/m²); alt örnek farkı en çok kuzey yüzde %1,3 (0,3 kWh/m²), diğerlerinde ≤ %0,6. |
| K-016 | Gölge çekirdeği ve animasyon (M4): **iki bağımsız çekirdek**. (1) Nokta ışını: yüz bazlı sonuç bundan gelir (kutu DSM'de yok; 2×1 m yüz 0,5 m pikselde yalnızca 2–4 piksel). (2) Harita gölgesi, Ratti–Richens kaydır-ve-karşılaştır (SOLWEIG'in yöntemi): tüm raster vektörel, animasyon için uygun maliyet. Aynı geometrinin iki ayrı ayrıklaştırması olduğundan konum piksellerinde karşılıklı tutarlılık testi M6'dan önce iç çapraz doğrulama sağlar. Animasyon ayrı `viz` modülünde (çekirdek viz'e bağlı değil), matplotlib → GIF/MP4, M4'te görsel doğrulama (sentetik sahne + tek gün), cilalı sürüm M7'de. Alternatifler: yalnız nokta ışını, animasyon M7'de kaba ızgarada (piksel başına ışın, 1200² pikselde kare başına ~0,9 milyar örnek; iç çapraz test yok); yalnız güneş yolu/ufuk diyagramı (ucuz, gölge hataları haritada görülmez). **Senin seçimin:** iki çekirdek + M4'te test animasyonu. |
| K-017 | Atmosferik kırılma (M4): ışın **görünür Güneş** yönünden gelir; gölge ve cos θ görünür yükseklikle hesaplanır (`SolarPosition.apparent_elevation_deg`, NOAA hesaplayıcısının parçalı formülü, standart atmosfer). Kırılmasız: h = 5°'te 0,16° → 20 m engelde gölge kenarı ~7 m kayar (eski not ~4 m diyordu; doğrusu H·Δh/sin²h). Doğrulama: SPA'nın bağımsız formülüyle h ≥ 0'da fark ≤ 0,002° (gölgede < 0,1 m). Etki (M3): yıllık yüz farkı ≤ 0,6 kWh/m²; K-015'te atılan 8 ufuk altı saat 1'e iner (0,41 → 0,07 kWh/m²). K-013 ölçütü geometrik yüksekliğe aittir. Alternatifler: kırılmasız + sınırlama notu; TMY sıcaklık/basıncıyla ölçekli kırılma (fark birkaç %, ufka yakın gerçek belirsizlik zaten ±%10–20). **Senin seçimin:** NOAA kırılması, her yerde. |
| K-018 | Yıllık yüz dozu (M5): her yüz **0,25 m ızgarada** hücre merkezlerinden nokta ışınıyla örneklenir; saatlik güneşli kesir f_t (kısmi gölge) ile D = Σ DNI·max(cos θ,0)·f_t·1 h. Kutunun uzun kenarı doğu-batı. Yakınsama (yüz merkezi / 0,5 / 0,25 / 0,125 m): 0,25 ile 0,125 m arası ≤ 0,3 kWh/m² (%0,2); tek merkez noktası gölgeli konumda batı yüzünde %8, güneyde %2 fazla veriyordu. Maliyet iki konum için ~20 s. Doğrulama: gölgesiz yüzler M3 ile ≤ 0,1 kWh/m²; gölgesiz yatay doz PVGIS'in GHI − DHI toplamından %0,12 düşük. Kanıt: `python -m pantarhei.reproduce_annual_dose` → `decisions/evidence/annual_dose.json`. Alternatifler: yüz merkezi (kısmi gölgeyi görmez); 0,5 m ızgara (≤ %2 fark). **Senin seçimin:** 0,25 m ızgara + yakınsama raporu. |
| K-019 | Uzun vadeli doz (M5): **TMY tek tipik yıl, N yıllık doz = N × yıllık** (`dose.cumulative_kwh_m2`); yıllar arası oynama ve iklim eğilimi raporlanmaz, sonuç "tipik yıl × N" diye etiketlenir (K-006 korunur). Gerekçe: iki konum ~85 m arayla aynı havayı görür, göreceli oran yıldan yıla az oynar. Alternatif: PVGIS 2005–2023 saatlik seri, her yıl ayrı (yıllar arası yayılım verir; DNI türetme ve doğrulama ek iş, K-006 değişir). **Senin seçimin:** TMY × N. |
| K-020 | SOLWEIG ile çapraz doğrulama (M6, K-005): **Rust `solweig` 0.1.0b106 ile tüm yıl, resmi `umep-solweig` (git commit bc37351) ile örnek saatlerde eşdeğerlik**; isteğe bağlı `[solweig]` eki, çekirdek bağımlı değil (ikisi de GPL-3.0). Büyüklük (K-004): konumun 10 m çevresindeki zemin piksellerinde (DSM − DTM < 0,5 m) yıllık yatay doğrudan ışınım; kutu DSM'de olmadığı için yüzler karşılaştırılamaz. SOLWEIG kendi SPA Güneşi + kendi gölgesiyle (uçtan uca); tanılama için bizim Güneşimizle de. Eşleştirme: aynı DSM, ağaçlar dahil opak (kanopi katmanı yok); NaN → DSM en düşüğü (engel olamaz); aynı an (damga + 30 dk, kaynak yıl); Rust'ın 3° gölge erimi sınırı kapatıldı. Birim tuzağı: `scale` Rust'ta piksel boyu, resmi kodda 1/piksel (testli). Kabul: yıllık fark ≤ %2, göreceli fark ≤ 1 puan, gölge kenarı dışında saatlik uyum ≥ %99. Sonuç (gölgeli / açık): SOLWEIG +%1,47 / +%0,39; göreceli 15,7 / bizde 16,6 (−0,89 puan); kenar dışı uyum %99,90 / %99,86; Güneş farkı ≤ 0,015°, farkın tamamı gölgeden. Fark kenar piksellerinde ve hep "biz gölge, SOLWEIG güneş" yönünde: nokta ışınının adımı yere yakın alıcıda mikro-rölyefe duyarlı (gölgeli konumda adım 0,125 / 0,25 / 0,5 m → SOLWEIG'e göre −%2,6 / −%1,3 / −%0,5; alıcı +5 cm → −%0,6; SOLWEIG piksel adımıyla, 0,5 m, ilerler). Rust = resmi kod: 24 karede 34,6 milyon pikselde 1 uyuşmazlık. Zamanlama uyarısı: TMY SOLWEIG'in okuyucusuna doğrudan verilse Güneş damga − 30 dk'da hesaplanır (yatayda −%1,5). Kanıt: `python -m pantarhei.reproduce_solweig` → `decisions/evidence/solweig_comparison.json`. Alternatifler: yalnız resmi kod (tüm yıl ~15–30 saat); QGIS UMEP eklentisi (bulutta yok, GUI); kutuyu DSM'e gömüp yüz karşılaştırması. **Senin seçimin:** Rust + resmi kodla kontrol, zemin pikseli, ±%2. |

> Bu tablodaki kararlar eski kayıtlardan özetlendi ve uygulandı; eski
> kayıtların cevaplarının büyük kısmı Claude tarafından yazılmıştı. Bir
> satırı değiştirmek istersen söyle, değişiklik burada bir satır olarak
> güncellenir.

## Açık kritik sorular

- **Yere yakın alıcıda nokta ışını adımı (M6'da bulundu).** Zemin
  piksellerinde yıllık sonuç ışın adımına göre ~%2 oynuyor (K-020):
  ilk örnekler komşu zemin piksellerine düşüyor ve AHN'nin cm düzeyindeki
  pürüzü alçak ışını kesiyor. M4'teki adım yakınsaması 1,5 m yükseklikteki
  üst yüz merkezinde yapılmıştı. Kutuda bundan en çok dikey yüzlerin en alt
  sırası (zeminden 0,125 m) etkilenir (M5'te `sunlit_hours_lowest_row_mean`).
  Seçenekler: olduğu gibi bırakıp sınırlama olarak yazmak; alıcıyı DSM
  belirsizliği kadar (~5 cm) yükseltmek; ilk ~0,5 m'yi engel saymamak.
  Karar senin; çekirdek değişikliği olduğu için M6'da yapılmadı.

## Yeni kayıt eklemek

Yalnızca algoritma, yöntem, sayısal şema, veri kaynağı veya doğrulama
yaklaşımı gibi **sonucu etkileyen** bir seçim için. Biçim: tabloya bir
satır; seçenekler ve ödünleşimler kısa, son sütunda **senin seçimin**.
Karar silinmez; değişirse eski satır "Yerini aldı: K-0YY" olur.
