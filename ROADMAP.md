# Yol Haritası (MVP)

Kilometre taşları sıralı, tarihsiz (K-007). Her taşın "bitti" kriteri
sağlanmadan tamamlanmış sayılmaz. Kararlar `decisions/` klasöründe.

**MVP hedefi:** tek plastik nesne, Utrecht'te aynı parkta iki aday
konum (biri açık, biri kısmen gölgeli), yıllık doğrudan ışınım
maruziyeti (kWh/m²) ve kaynaklı bir katsayıyla soğurulan enerji.

Durum: ⬜ başlamadı · 🟨 sürüyor · ✅ bitti · 🧠 çekirdek hesap (sen
yazarsın, Claude inceler)

---

## M0 – Açık kararlar ✅

- [x] Pilot bölge ve veri: Utrecht, AHN DSM/DTM 0,5 m (K-008, K-009)
- [x] Aday konumlar: Grauwaart, OSM way 911547072 (kısmen gölgeli) ve
      911547088 (açık) (K-009)
- [x] Nesne geometrisi: kutu, 2,0 × 1,0 × 1,5 m, ana yönlere hizalı
      (K-010)
- [x] Malzeme: yeşil PE; α ≈ 0,80 tek bir patent numunesinden
      (US 2011/0151163 A1, LDPE, opaklık belgelenmemiş) (K-011)

**Bitti:** dört karar `decisions/` içinde kayıtlı; katsayı bulunamazsa
soğurulan enerji "hesaplanamadı" olarak işaretlenir.

## M1 – Proje iskeleti ve veri yükleme ✅

Yan iş; Claude kod üretebilir.

- [x] Paket yapısı (`src/pantarhei`), bağımlılıklar, pytest
- [x] PVGIS TMY okuyucu: UTC, birimler sütun adında, eksik = NaN
- [x] AHN DSM/DTM okuyucu: 0,5 m, RD New, nodata = NaN
- [x] `usehorizon` 0/1: bu konumda 8760 saatin hepsi birebir aynı (K-012)
- [x] α değeri patentin orijinal PDF'inden doğrulandı: TSR %20,3 → α ≈ 0,80
      (opaklık belgelenmemiş; pigment NIR yansıtıcı) (K-011)

**Bitti:** tek komutla TMY ve DSM yükleniyor; eksik veri "eksik" olarak
işaretleniyor; testler geçiyor.

## M2 – Güneş geometrisi 🧠 ⬜

- [ ] Güneş yükseklik ve azimut açısı
- [ ] Bağımsız referansla doğrulama (NOAA veya pvlib); kabul toleransı
      bu adımda belirlenir ve gerekçelendirilir

**Bitti:** gündönümleri, ekinokslar ve sabah/akşam saatleri referansla
tolerans içinde eşleşiyor.

## M3 – Yüzey ışınımı, gölgesiz 🧠 ⬜

- [ ] Her yüzün dış normali; DNI·cosθ (W/m²), cosθ < 0 ise 0
- [ ] Analitik testler: dik yüzey → DNI, yatay → DNI·sin(h), sırtı
      dönük → 0

**Bitti:** analitik testler geçiyor; birimler her çıktıda yazılı.

## M4 – Gölge kontrolü 🧠 ⬜

- [ ] Yüzeyden güneşe ışın atıp DSM'e çarpma kontrolü
- [ ] Analitik test: yüksekliği h olan engelin gölge boyu h / tan(h_güneş)

**Bitti:** analitik gölge testi geçiyor; kısmen gölgeli adayda gölge
gerçekten çıkıyor.

## M5 – Yıllık birikim 🧠 ⬜

- [ ] TMY'nin 8760 saatinde M2–M4; her yüz için yıllık kWh/m²
- [ ] Soğurulan enerji (katsayı varsa) veya "hesaplanamadı"
- [ ] Yatay yüzeyin yıllık toplamı PVGIS değeriyle kabaca karşılaştırıldı

**Bitti:** iki konumun her yüzü için değerler üretiliyor; eksik saatler
raporlanıyor.

## M6 – SOLWEIG taraması ve çapraz doğrulama ⬜

- [ ] SOLWEIG ile pilot bölgenin güneşlenme/gölge haritası (K-005)
- [ ] Aday konumların SOLWEIG değerleri ile M4–M5 sonuçlarının farkı

**Bitti:** karşılaştırma tablosu var; tutarsızlıklar açıklanmış ya da
açık sorun olarak not edilmiş.

## M7 – Karşılaştırma, görselleştirme, demo ⬜

Yan iş; Claude kod üretebilir.

- [ ] "B'de yıllık doğrudan ışınım %X daha düşük" çıktısı, yüz bazında
- [ ] Sınırlamalar bölümü: yalnızca doğrudan ışınım; açık/gölgeli farkı
      abartılı; TMY uç değerleri yumuşatır; ömür tahmini yok; tek bölge;
      AHN yapraksız dönemde toplandı (K-008, K-009)

**Bitti:** README'yi izleyen biri demoyu çalıştırıp aynı sonucu alıyor.

---

## MVP sonrası

`CLAUDE.md` yol haritası: Aşama 2 (difüz, UV, yüzey sıcaklığı, ısıl
döngü) → Aşama 3 (hasar modeli) → Aşama 4 (iklim senaryoları).
