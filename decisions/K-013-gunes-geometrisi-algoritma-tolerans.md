## K-013: Güneş geometrisi: Spencer algoritması, gölge kaymasıyla tanımlı kabul ölçütü
- Tarih: 2026-12-03
- Durum: Cevap bekliyor
- Girdi:
  - Algoritma: Spencer (1971) Fourier serileri (sapma açısı, zaman
    denklemi), Duffie & Beckman'daki denklemlerle. Alternatifler: NOAA
    (Meeus), NREL SPA.
  - Referans: pvlib 0.16.1, `get_solarposition(..., method="nrel_numpy")`,
    yalnızca testte (dev bağımlılığı). Karşılaştırma geometrik yükseklikle
    (`elevation`), `apparent_elevation` ile değil.
  - Kabul ölçütü: 20 m yüksekliğindeki bir engelin gölge kenarı en fazla
    1 m kayar. Yükseklik farkı için dL = H·dh / sin²h, azimut farkı için
    dL = (H / tan h)·dA; ikisi birleştirilip metre olarak denetlenir.
    Açı farkları ayrıca derece olarak raporlanır.
    Karşılıkları: h = 10°'de dh ≈ 0,086°, dA ≈ 0,5°; h = 5°'te dh ≈ 0,022°.
  - Test yalnızca h ≥ 5° saatlerde. Simülasyon h > 0 olan bütün saatleri
    hesaplar.
  - Alt sınır için veri (pvlib, TMY, gölgesiz, damga anı): yıllık doğrudan
    ışınımın h < 5° saatlerdeki payı üst yüzde %0,2, güneyde %1,1, doğuda
    %4,3, batıda %1,0 (+30 dk varsayımında %6,5), kuzeyde %15 (kuzeyin
    yıllığı 22 kWh/m²). h < 10° için doğu/batıda %10–16.

**Ne karar verdik?**
>

**Neden bunu seçtik?**
>

**Bu kararın bedeli / riski ne?**
>

**Toleransı açı yerine gölge kayması (metre) olarak tanımlamak neyi
değiştirdi? 20 m ve 1 m sayıları nereden geliyor, değişirlerse ne olur?**
>

**Test neden h ≥ 5° ile sınırlı? 5°'in altında Spencer'ın doğruluğu
hakkında ne söyleyebiliyoruz, ne söyleyemiyoruz?**
>

**Referansla karşılaştırırken neden kırılmasız yükseklik kullanılıyor?
Gerçek gölge hangisine göre düşer?**
>

**İki aday konum ~85 m aralıklı; Güneş'in konumu ikisinde pratikte aynı
(fark ~0,0008°). O zaman konumlar arası farkı ne belirliyor, yüzler arası
farkı ne belirliyor? Güneş konumu hatası göreli karşılaştırmada neden
tamamen sadeleşmiyor?**
>
