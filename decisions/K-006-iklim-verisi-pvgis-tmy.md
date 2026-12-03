## K-006: İklim verisi: PVGIS TMY ile başlamak
- Tarih: 2026-12-01
- Durum: Cevap bekliyor

**Ne karar verdik?**
> MVP'nin iklim girdisi PVGIS'ten alınan saatlik TMY (temsili yıl).
> Ertelenen şey iklim verisi değil; çok yıllık değişkenlik ve gelecek
> iklim senaryoları.

**TMY nedir, uzun vadeli analiz için neden yeterli bir başlangıç?**
> TMY (Typical Meteorological Year), çok yıllık bir kayıttan her ay için
> en "tipik" geçen yılın o ayı seçilerek oluşturulan 8760 saatlik tek
> bir yıldır. İçinde DNI, difüz ışınım, sıcaklık ve rüzgâr bulunur.
> Uzun vadeli ortalama davranışı temsil eder; göreli karşılaştırmada
> iki konum aynı iklim verisiyle hesaplandığı için yeterli bir
> başlangıçtır. Ücretsiz, saatlik ve tutarlıdır.

**Çok yıllık geçmiş veri ve CMIP6 senaryoları neden şimdilik
ertelendi?**
> Çok yıllık veri yıllar arası değişkenliği gösterir ama konumlar arası
> göreli karşılaştırmaya katkısı sınırlıdır, veri ve hesap yükünü ise
> artırır. CMIP6/SSP gelecek senaryoları Aşama 4'ün konusu; sonucu tek
> sayı değil aralık olarak verir ve temel hesap doğrulanmadan bu
> belirsizlik katmanını eklemek anlamsız.

**Bu kararın bedeli / riski ne?**
> TMY uç değerleri (sıcak hava dalgaları gibi) yumuşatır ve iklim
> değişikliği eğilimini içermez. Bu, ileride sıcaklık ve ısıl döngü
> metriklerinde önemli olacak; MVP sonuçları da bugünün tipik iklimini
> temsil eder, geleceği değil.
