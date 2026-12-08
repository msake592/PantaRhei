## K-005: SOLWEIG'in rolü: alan ölçeğinde aday konum taraması
- Tarih: 2026-12-01
- Durum: Cevap bekliyor
- Not (2026-12-08): Aday konumlar SOLWEIG beklenmeden ufuk açısı
  taramasıyla seçildi (K-009). SOLWEIG'in pratikteki rolü M6'da
  çapraz doğrulama. Karar değişmedi; değişirse yeni kayıt açılır.

**Ne karar verdik?**
> SOLWEIG yalnızca alan ölçeğinde kullanılır: bölgenin güneşlenme/gölge
> haritasını çıkarıp aday konumları ön taramak ve kendi hesabımızı
> doğrulamak/karşılaştırmak için. Nesne ölçeğindeki yüzey bazlı hesabı
> kendi çekirdeğimiz yapar.

**SOLWEIG testinde ne gördük, neden deformasyon/nesne ölçeği için
yetmedi?**
> Repoda kayıtlı bir SOLWEIG testi yok; test yapılınca gözlemler buraya
> eklenecek. Neden yetmediği ise yöntemin yapısından gelir: SOLWEIG
> 2.5D raster ile çalışır, her piksel tek bir yükseklik değeri taşır.
> Bu yüzden bir kaydırağın dikey yüzlerini, eğik yüzeyini veya altını
> ayrı yüzeyler olarak göremez; "hangi yüzü daha çok yıpranır?"
> sorusunu cevaplayamaz. Deformasyon veya malzeme fiziği de içermez.

**Hangi alternatifler vardı, neden elendi?**
> - Her şeyi SOLWEIG ile yapmak: nesnenin yüzlerini ayrı göremediği
>   için elendi.
> - Alan ölçeğini de kendi kodumuzla yapmak: SOLWEIG bu işi zaten
>   yapıyor ve yerleşik bir araçla karşılaştırma doğrulama değeri
>   taşıyor.
> - CityShadeMapper: AGPL lisanslı; yalnızca karşılaştırma için
>   kullanılır, koda dahil edilmez.

**Bu kararın bedeli / riski ne?**
> İki ayrı aracın (SOLWEIG ve kendi çekirdeğimiz) güneş konumu, zaman
> dilimi ve veri kabullerinin tutarlı tutulması gerekir; tutarsızlık
> karşılaştırmayı bozar. SOLWEIG GPL-3.0 bağımlılığı getirir (proje de
> GPL-3.0, uyumlu).
