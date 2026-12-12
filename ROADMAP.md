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

## M3 – Yüzey ışınımı, gölgesiz ⬜

- [ ] Her yüzün dış normali; DNI·cosθ (W/m²), cosθ < 0 ise 0
- [ ] Analitik testler: dik yüzey → DNI, yatay → DNI·sin(h), sırtı
      dönük → 0; Güneş ufkun altındayken (h ≤ 0) her yüz → 0 (alt yüzde
      cosθ > 0 çıkar, kırpma bunu yakalamaz)
- [ ] İsteğe bağlı: vektör yöntemi (n·s) ile klasik eğim/azimut formülü
      aynı cosθ'yı veriyor

**Bitti:** analitik testler geçiyor; birimler her çıktıda yazılı.

## M4 – Gölge hesabı (ışın izleme) ⬜

Sonucu üreten çekirdek adım, doğrulama değil: iki konumda Güneş konumu
pratikte aynı (~85 m, ~0,0008°), konumlar arası farkı gölge belirler
(K-013).

- [ ] Yüzeyden güneşe ışın atıp DSM'e çarpma kontrolü; gölgedeyse
      doğrudan ışınım 0
- [ ] Analitik test: yüksekliği H olan engelin gölge boyu H / tan(h)

**Bitti:** analitik gölge testi geçiyor; kısmen gölgeli adayda gölge
gerçekten çıkıyor.

## M5 – Yıllık birikim ⬜

- [ ] Karar: TMY'deki saatlik değer için Güneş hangi anda hesaplanacak
      (damga anı, + `irradiance_time_offset`, saat ortası); PVGIS
      belgelerinden araştırılacak (M2'den ertelendi). Ön bulgu (pvlib,
      gölgesiz): üst ve güney yüzü etkilenmiyor, ama doğu/batı sıralaması
      tersine dönüyor (damga: doğu 299, batı 251 kWh/m²; +30 dk: doğu 256,
      batı 289 kWh/m²); +30 dk'da Güneş ufkun altındayken 0,4 kWh/m² DNI
      kalıyor
- [ ] TMY'nin 8760 saatinde M2–M4; her yüz için yıllık kWh/m²
      (Güneş konumu iki konum için bir kez hesaplanır)
- [ ] Soğurulan enerji (katsayı varsa) veya "hesaplanamadı"
- [ ] Yatay yüzeyin yıllık toplamı PVGIS değeriyle kabaca karşılaştırıldı

**Bitti:** iki konumun her yüzü için değerler üretiliyor; eksik saatler
raporlanıyor.

## M6 – SOLWEIG ile çapraz doğrulama ⬜

Aday seçimi SOLWEIG beklenmeden ufuk açısı taramasıyla yapıldı (K-009);
SOLWEIG'in rolü artık ağırlıkla doğrulama (K-005).

- [ ] SOLWEIG ile pilot bölgenin güneşlenme/gölge haritası (K-005)
- [ ] Aday konumların SOLWEIG değerleri ile M4–M5 sonuçlarının farkı;
      aynı büyüklük karşılaştırılır (gölge deseni veya yalnızca doğrudan
      bileşen; SOLWEIG difüzü de hesaplar)
- [ ] İsteğe bağlı: ufuk açısı taramamız SOLWEIG haritasıyla tutarlı mı?
- [ ] İsteğe bağlı: CityShadeMapper ile dış karşılaştırma (AGPL; yalnızca
      çıktısı kullanılır, koda girmez)

**Bitti:** karşılaştırma tablosu var; tutarsızlıklar açıklanmış ya da
açık sorun olarak not edilmiş.

## M7 – Karşılaştırma, görselleştirme, demo ⬜

- [ ] "B'de yıllık doğrudan ışınım %X daha düşük" çıktısı, yüz bazında
- [ ] Sınırlamalar bölümü: yalnızca doğrudan ışınım; açık/gölgeli farkı
      abartılı; TMY uç değerleri yumuşatır; sonuç maruziyettir, bozunma
      veya ömür tahmini değil; tek bölge;
      AHN yapraksız dönemde toplandı (K-008, K-009)

**Bitti:** README'yi izleyen biri demoyu çalıştırıp aynı sonucu alıyor.

---

## MVP sonrası

Yol haritası (bkz. `README.md`): Aşama 2 (difüz, UV, yüzey sıcaklığı, ısıl
döngü) → Aşama 3 (hasar modeli) → Aşama 4 (iklim senaryoları).
