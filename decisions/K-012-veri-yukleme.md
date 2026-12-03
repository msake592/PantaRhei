## K-012: Veri yükleme: ham veri git dışında, eksik veri NaN, TMY yılları olduğu gibi
- Tarih: 2026-12-03
- Durum: Cevap bekliyor
- Girdi:
  - Paket `src/pantarhei`; okuyucular `loaders/pvgis.py` ve `loaders/ahn.py`.
  - Ham veri `python -m pantarhei.fetch` ile `data/raw/` içine iner, git'e
    girmez. Dosya varsa yeniden indirilmez.
  - Eksik değerler (PVGIS'te boş, AHN'de nodata) NaN olur, 0 olmaz.
  - TMY zaman damgaları UTC ve aylara göre farklı yıllardan; olduğu gibi
    tutuldu. Güneş konumunda hangi yılın kullanılacağı M2'ye bırakıldı.
    PVGIS'in `irradiance_time_offset` değeri (≈0,18 saat) saklanıyor,
    yorumlanmadı.
  - Tek TMY, iki konumun orta noktası için (konumlar ~85 m aralıklı).
  - AHN penceresi her konum için 200 m × 200 m (yarı kenar 100 m).
  - `usehorizon=0` ve `usehorizon=1` bu konumda 8760 saatin hepsinde
    birebir aynı çıktı (yıllık DNI 963,9 kWh/m²). Bundan sonra
    `usehorizon=0` kullanılır; gölgenin tamamı bizim hesabımızda.
  - DSM'de piksellerin %1,9–3,3'ü, DTM'de %17–23'ü veri içermiyor.

**Ne karar verdik?**
>

**Neden bunu seçtik?**
>

**Bu kararın bedeli / riski ne?**
>

**`usehorizon` 0 ve 1'in aynı çıkması iki farklı nedenle açıklanabilir.
Bunlar ne olabilir, bizim için hangisi fark eder?**
>

**200 m'lik AHN penceresi gölge hesabı için yeterli mi? Pencere dışındaki
bir engel ne zaman sonucu değiştirir?**
>
