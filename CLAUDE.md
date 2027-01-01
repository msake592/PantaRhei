# CLAUDE.md

Bu dosya, Claude'un (ve diğer katkıcıların) bu repoda nasıl çalışacağını
anlatır. Repo içinde izlenir; yerel, git dışı eski bir `CLAUDE.md` varsa
bu dosya onun yerini alır. Kullanıcı Türkçe yazar; yanıtlar Türkçe olur.

## Proje amacı

PantaRhei, 3D nesnelerin farklı konumlarda uzun vadede güneşe maruziyetini
karşılaştıran bir kavram kanıtıdır (portfolyo projesi). Çıktı **göreceli
karşılaştırmadır** ("B konumu A'dan %X daha az yıllık doğrudan ışınım
alır"); kaynaklı malzeme katsayısı yoksa mutlak ömür/hasar tahmini
üretilmez (K-002). Ayrıntı: `README.md`, yol haritası: `ROADMAP.md`.

MVP: tek plastik nesne (kutu, K-010), Utrecht'te iki aday konum (açık ve
kısmen gölgeli, K-009), yıllık doğrudan ışınım (kWh/m²), kaynaklı bir
katsayıyla soğurulan enerji. MVP yalnızca **doğrudan** ışınımı modeller;
sonuçlara "toplam ışınım" denmez (K-004).

## Çalışma stratejisi (öğrenme-geliştirme dengesi)

Strateji güncellendi: eski "çekirdek hesapları kullanıcı yazar, Claude
yalnızca inceler" kuralı kaldırıldı, çünkü projeyi çok yavaşlatıyordu.
Amaç artık hızlı ilerlerken kullanıcıyı kritik seçimlerden haberdar
etmek ve simülasyon mühendisliği açısından önemli noktaları görünür
kılmaktır.

1. **Claude tüm kodu yazabilir**, çekirdek hesaplar dahil (güneş
   geometrisi, yüzey ışınımı, gölge, doğrulama testleri).
2. **Kritik seçimlerde önce seçenekleri sun, sonra kodla.** Kritik
   seçim: algoritma, yöntem, sayısal şema, veri kaynağı, doğrulama
   yaklaşımı. Her seferinde birkaç seçenek, aralarındaki ödünleşimler
   (doğruluk, maliyet, karmaşıklık, bakım) ve bir öneri sunulur;
   **kullanıcı karar verir**, sonra kod yazılır. Küçük ve geri
   alınabilir seçimlerde sormadan ilerle, yaptığını söyle.
3. **Simülasyon / bilgisayar mühendisliği konularına aktif dikkat
   çek.** Bir iş bunlara dokunuyorsa açıkça belirt: sayısal doğruluk ve
   kararlılık; ayrıklaştırma ve çözünürlük (zaman adımı, raster
   çözünürlüğü); birimler ve koordinat sistemleri; uç durumlar (ufuk
   altı güneş, gece, nodata, kenarlar); performans ve karmaşıklık;
   tekrarlanabilirlik (sabit sürümler, deterministik sonuç);
   doğrulama (bağımsız referansla karşılaştırma, analitik testler).
4. **Karar kaydı (`decisions/README.md`) tek ve kısadır.** Yalnızca
   sonucu gerçekten etkileyen kritik kararlar (algoritma, yöntem, sayısal
   şema, veri kaynağı, doğrulama yaklaşımı) tabloya bir satır olarak
   yazılır: seçenekler, ödünleşimler ve **kullanıcının seçimi**, kısa.
   Küçük/geri alınabilir seçimler kayıt açmadan, bir cümleyle geçilir.
   Karar silinmez; değişirse eski satır "Yerini aldı: K-0YY" olur.
   Onaylanmamış kararı karara bağlanmış gibi ele alma.
5. Karar kayıtlarına ve `ROADMAP.md`'ye uymayan bir şey gerekiyorsa
   sessizce sapma; önce sor.

## Çalışma kuralları

- Her iş ana branch'ten (main) yeni bir branch'te yapılır; her anlamlı
  adımdan sonra commit ve push.
- **Commit mesajları, PR başlıkları ve PR açıklamaları İngilizce yazılır.**
  (Sohbet, dosya içi Türkçe metinler ve karar kayıtları Türkçe kalır.)
- Bir işi bitti saymadan önce testleri ve build'i çalıştır; sonuç
  özetini son mesaja ekle.
- Bir repoya, anahtara, API'ye veya araca erişemezsen, tam olarak neyin
  eksik olduğunu söyle ve dur. Uydurma, mock'lama, tahmin etme.
- Merge, force-push, CI ayarı değişikliği ve büyük mimari kararlar için
  önce kullanıcıya sor. PR'ları kullanıcı merge eder.
- API anahtarı veya token'ı asla repoya yazma (`.env` gitignored).
- İşi bilerek yarıda bırakırken ya da başka ortama devrederken kalınan
  yeri push et ve nerede kaldığını kısaca özetle.

## Klasör yapısı

```
src/pantarhei/
  config.py          Pilot bölgenin sabitleri (SITES: "golgeli", "acik"; RD New dönüşümü)
  fetch.py           Ham veriyi tek komutla indirir (python -m pantarhei.fetch)
  paths.py           Repo kökü denetimi (betikler kökten çalışır) + okunan commit'li kanıtın SHA-256'sı
  loaders/pvgis.py   PVGIS TMY ve saatlik seri (seriescalc, ERA5) indirme ve okuma
  loaders/ahn.py     AHN DSM/DTM (0,5 m, RD New) indirme ve okuma
  loaders/bgt.py     BGT zemin sınıfları (su, bina, ray, yol; PDOK) indirme ve okuma
  ground.py          Yasaklı zemin kuralı: taban su, ray, araç yolu ya da binaya değiyor mu (configs/ground_bans.toml); M7 araması yasaklı yer önermez
  horizon.py         DSM üzerinde 360° ufuk açısı taraması (konum seçimi metriği)
  reproduce_site_selection.py  Konum seçimi sayılarını yeniden üretir -> decisions/evidence/
  solar.py           Güneş yükseklik/azimut (NOAA/Meeus, UTC, derece; K-013)
  reproduce_solar_validation.py  Güneş konumu doğrulama sayıları -> decisions/evidence/
  irradiance.py      Gölgesiz yüz ışınımı DNI·cosθ, W/m² (saat ortası; K-015)
  reproduce_unshaded_irradiance.py  Gölgesiz yıllık yüz ışınımı -> decisions/evidence/
  traversal.py       Ortak tam piksel geçişi (Amanatides–Woo DDA): shadow.point_sunlit ve sky.horizon_dda
  shadow.py          Gölge: nokta ışını (DDA, K-022) + Ratti–Richens harita gölgesi (K-016; görünür Güneş, K-017)
  reproduce_shadow.py  Gölge tutarlılığı, adım yakınsaması, konum güneşlenmesi -> decisions/evidence/
  dose.py            Yıllık yüz dozu: 0,25 m ızgara, güneşli kesir, kWh/m² (K-018)
  reproduce_annual_dose.py  İki konumun yıllık yüz dozları, ızgara ve adım→DDA yakınsaması, PVGIS kontrolü -> decisions/evidence/
  solweig_compare.py SOLWEIG (UMEP) Güneşi ve gölge maskesi sarmalayıcıları, isteğe bağlı [solweig] (K-020)
  reproduce_solweig.py  M6 çapraz doğrulama: zemin piksellerinde yıllık yatay doğrudan -> decisions/evidence/
  placement.py       M7: döndürülmüş kutu, taban maskeleme (DSM → DTM), geçerlilik, TOML girdi (K-023)
  region.py          Bölge ayarı (configs/regions/*.toml): merkez, harita alanı, AHN penceresi; bölge başına ham veri klasörü (K-034)
  tiles.py           1 m karo haritası: tam RD metresine hizalı ızgara, karo durumu, yüz merkezinde hasar hızı (3 sıcaklık modeli) + doğrudan doz (K-035)
  build_tiles.py     Karo haritasını bölge başına hesaplar -> web/data/, decisions/evidence/tiles_<bölge>.json
  sites.py           İki sabit konumun ortak sahnesi: hizalı pencere, taban maskeleme, cisimsiz varyant (K-033)
  reproduce_placement.py  M7 doz haritası, tarama–tam hatası, ince arama + yönelim -> decisions/evidence/
  sky.py             M8: yüz noktası SVF'si (DDA ufuk profili + kapalı form integral, K-024)
  diffuse.py         M8: Hay–Davies difüz, I0 (Spencer), yerden yansıma
  uv.py              M8: UV-A global payı (kt, hava kütlesi) + doğrudan/difüz ayrımı
  surface_temp.py    M8: yüzey enerji dengesi (kararlı + örtük Euler toplu), çiy noktası; Faiman/SAPM ampirik bant (K-030)
  degradation.py     M8: UV^p × Arrhenius göreceli indeks, ıslaklık süresi
  exposure.py        M8: nokta bazlı maruziyet motoru (geometri bir kez, fizik duyarlılık için)
  reproduce_climate.py  M8 iki konum + M7 en az/en çok, duyarlılık, SOLWEIG SVF -> decisions/evidence/
  viz.py             İsteğe bağlı ([viz], matplotlib) gölge animasyonu ve kutup diyagramı -> outputs/
  sunshine.py        M9: yıllık olası güneşlenme saati + yatay doğrudan doz haritası (Ratti–Richens, bölge)
  reproduce_sunshine.py  M9 güneşlenme haritası (her gün) + 7. gün örnekleme hatası -> decisions/evidence/, outputs/m9/
  figures.py         M9: README figürleri ([viz]) -> docs/figures/
  demo.py            M9: tek komut demo: indir, yeniden hesapla, commit'li kanıtla PASS/FAIL
  spectral.py        M10: SPECTRL2 (pvlib) saatlik UV bant oranı, 315–400 → 295–400 / 295–385 nm
  damage.py          M10: hasar hızı I^p·Arrhenius, ölçüt dozu Q, gevrekleşme süresi, parçalı sıcaklık modeli (yüzey elemanı başına)
  reproduce_damage.py  M10: Utrecht gevrekleşme süreleri + bant, Florida 2016 doğrulaması -> decisions/evidence/damage.json
  morph.py           M11: TMY morphing (KNMI'23 mevsim deltaları, ortalama koruyan harmonik, açık gök sınırı; K-031)
  reproduce_scenarios.py  M11: 8 senaryo × 2 konum gevrekleşme süresi, etki ayrıştırması -> decisions/evidence/climate_scenarios.json
  mesh.py            Nesne şekli: kapalı üçgen ağ, üreteçler (kutu, basamak, eğik kapak), üçgen bölme, Möller–Trumbore (K-032)
  shape.py           Nesne şekli: kendi gölgesi + nesnenin gök/zemin görüş payı -> PointGeometry (K-032)
  reproduce_shape.py  3 şekil × 2 konum gevrekleşme süresi (alan ort. + %5 alan), kutu eşdeğerliği, yakınsama -> decisions/evidence/shape.json
docs/figures/        README görselleri (commit'li; python -m pantarhei.figures ile yeniden üretilir)
web/                 Durağan yerleştirme sayfası (index.html, app.js, style.css; sunucusuz açılır) + data/: önceden hesaplanmış bölgeler (commit'li)
configs/             Girdi dosyaları (regions/: bölgeler; m7_placement.toml: kutu, harita alanı, arama; materials/: M10 malzeme verisi, kaynaklı; climate/: M11 KNMI'23 temel rakamları)
tests/               pytest testleri (varsayılan olarak çevrimdışı)
decisions/           README.md: tek, kısa karar kaydı (kesinleşmiş + açık sorular); m8_decisions.md: M8 seçenekleri
  test_sonuclari.md  Test ve doğrulama sonuçları günlüğü (her taşta en alta yeni bölüm eklenir)
  evidence/          Karar tablosundaki sayıları üreten betiklerin deterministik çıktıları
ROADMAP.md           Sıralı kilometre taşları (M0..); "bitti" kriterleri
reports/, research_notes/   Malzeme araştırması (kaynaklar, α değeri)
data/                Ham veri; git dışı (gitignored)
```

M9 (portfolyo sürümü, K-025): README baştan yazıldı, `pantarhei.demo` ve
`pantarhei.figures` eklendi. MVP yol haritası burada biter; sonrası için
`ROADMAP.md` "MVP sonrası" bölümüne bak, başlamadan kullanıcıya sor.
M10 (kaynaklı hasar modeli, K-026..K-029): katkısız referans HDPE
gevrekleşme süresi + Florida 2016 doğrulaması (`reproduce_damage`).
M11 (iklim senaryoları, K-031): KNMI'23 deltalarıyla TMY morphing
(`reproduce_scenarios`). Nesne şekli (K-032): üçgen ağ, kendi gölgesi,
nesnenin gök payı, alan ortalaması + %5 alan süresi (`reproduce_shape`).
K-033: M5/M8/M10/M11/şekil artık `sites.load_site_scene` ile M7'nin hizalı
penceresini kullanır; eski 300 m konum pencereleri yalnız M4, M6, konum
seçimi ve SOLWEIG SVF doğrulamasında.
Yol haritasındaki taşlar ve review maddeleri bitti; yeni iş için önce
kullanıcıya sor.

## Kurulum, test, çalıştırma

Python >= 3.11.

```bash
pip install -e ".[dev]"          # numpy, pandas, requests, rasterio, pyproj + pytest, pvlib
pip install -c requirements-lock.txt -e ".[dev,viz]"   # kanıtın denetlendiği sabit sürümler (Python 3.13)
pytest                           # çevrimdışı testler (-m 'not network' varsayılan)
pytest -m network                # (varsa) internet gerektiren testler
pip install ruff mypy && ruff check src tests && mypy   # lint + tip denetimi (pyproject'te ayarlı; betikler mypy dışında)
python -m pantarhei.fetch        # PVGIS TMY + AHN + M10 Florida (ERA5 2016 + TMY) (--half-size 300, M7 haritası --map-half-size 360) -> data/raw (ağ gerekir)
python -m pantarhei.fetch --region configs/regions/valkenburg.toml   # yalnız o bölge -> data/raw/<bölge>/; sonra reproduce_placement --region ... -> outputs/<bölge>/
python -m pantarhei.reproduce_site_selection   # konum seçimi sayıları -> decisions/evidence/
python -m pantarhei.reproduce_solar_validation # güneş konumu doğrulaması -> decisions/evidence/ (pvlib gerekir)
python -m pantarhei.reproduce_unshaded_irradiance # gölgesiz yüz ışınımı -> decisions/evidence/
python -m pantarhei.reproduce_shadow             # gölge çekirdekleri doğrulaması -> decisions/evidence/ (~3 dk)
python -m pantarhei.reproduce_annual_dose        # M5 yıllık yüz dozları -> decisions/evidence/ (~5 dk; konum bandı dahil)
python -m pantarhei.reproduce_placement          # M7 doz haritası + arama -> decisions/evidence/, outputs/m7/ (~11 dk, 4 çekirdek)
python -m pantarhei.reproduce_climate            # M8 -> decisions/evidence/climate.json (~75 s; SOLWEIG SVF için [solweig], ~4 dk; --no-solweig)
pip install -e ".[solweig]" && python -m pantarhei.reproduce_solweig  # M6 -> decisions/evidence/ (~35 dk)
pip install -e ".[viz]" && python -m pantarhei.viz synthetic|day|polar|placement   # görsel doğrulama -> outputs/
python -m pantarhei.reproduce_sunshine           # M9 güneşlenme haritası + gün örneklemesi hatası (~10 dk; --quick ~1,5 dk)
python -m pantarhei.figures                      # README figürleri -> docs/figures/ ([viz]; M7/M9 harita çıktıları gerekir)
python -m pantarhei.reproduce_damage             # M10 hasar modeli + Florida doğrulaması -> decisions/evidence/damage.json (~1 dk; pvlib gerekir)
python -m pantarhei.reproduce_scenarios          # M11 iklim senaryoları -> decisions/evidence/climate_scenarios.json (~100 s; pvlib gerekir)
python -m pantarhei.reproduce_shape              # nesne şekli (K-032) -> decisions/evidence/shape.json (~4 dk, 4 çekirdek; pvlib gerekir)
python -m pantarhei.ground --x X --y Y [--yaw D]  # yasaklı zemin denetimi, RD New metre (BGT indirir, ağ gerekir: api.pdok.nl)
python -m pantarhei.build_tiles                  # K-035 karo haritası -> web/data/, decisions/evidence/ (--region ...; ~30 dk, 4 çekirdek; pvlib gerekir); sayfa: web/index.html
python -m pantarhei.demo [--full]                # indir + yeniden hesapla + kanıtla PASS/FAIL (~10 dk; --full +M7)
```

Betikler repo kökünden çalıştırılır (`paths.ensure_repo_root`, değilse
açık hata). Bir betik başka bir commit'li kanıtı okuyorsa SHA-256'sı
`input_evidence_sha256` altına yazılır; o kanıt değişirse okuyan da
yeniden üretilir (sıra: M5 → M7 → M8, M10 → M11). CI
(`.github/workflows/tests.yml`) her PR'da çevrimdışı `pytest`'i kilitli
3.13 ve güncel 3.11 ile çalıştırır; CI ayarını değiştirmeden önce sor.

Ayrı bir build adımı yoktur (saf Python paketi); "build" doğrulaması
`pip install -e ".[dev]"` ve `pytest`'in geçmesidir. Bir iş, testler
geçmeden bitmiş sayılmaz.

Ağ gerektirenler: PVGIS (`re.jrc.ec.europa.eu`) ve PDOK/AHN
indirmeleri, BGT (`api.pdok.nl`; M7 araması yoksa indirir). Testler bunlara dokunmaz; ağ olmadan çalışan testler
sahte/küçük yerel veriyle yazılır (örn. `tests/test_ahn.py` küçük
GeoTIFF üretir). İndirme gerektiren bir şeye erişilemiyorsa uydurma,
mock'lama ya da tahmin yapma; neyin eksik olduğunu söyle.

## Kod stili ve isimlendirme

- Python, `from __future__ import annotations`, tip ipuçları, modül
  başında kısa docstring (neyi, hangi birimle yaptığı).
- Kod tanımlayıcıları İngilizce, `snake_case`; yorumlar, docstring'ler,
  karar kayıtları ve kullanıcıya dönük metin Türkçe. Web sayfasının
  (`web/`) görünen metni İngilizcedir.
- **Birimler sütun/değişken adında yazılır:** `dni_w_m2`, `temp_air_c`,
  `wind_speed_m_s`, `ghi_w_m2`. Açılar için derece mi radyan mı olduğu
  adda ya da docstring'de belirtilir.
- **Eksik veri NaN'dır, asla 0 değil.** Eksiği 0'a çevirmek, doldurmak
  veya sessizce atlamak yok; eksik sayıları raporlanır.
- Zaman damgaları UTC'dir. Koordinatlar: WGS84 (enlem, boylam) ve RD New
  (EPSG:28992, metre; `always_xy=True`).
- Sabit veri sınıfları `@dataclass(frozen=True)`.
- Sayısal sonuçların yanında kaynak/varsayım (algoritma, tolerans,
  katsayının kaynağı) belgelenir; kaynaksız katsayı kullanılmaz.
