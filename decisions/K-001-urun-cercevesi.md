## K-001: Ürün çerçevesi: karşılaştırmalı güneş etkisi analiz aracı
- Tarih: 2026-12-01
- Durum: Cevap bekliyor
<!-- K-001..K-006 cevapları geliştiricinin isteğiyle Claude tarafından
düzeltildi/yazıldı (2026-12-01). Kendi kelimelerinle gözden geçirip
durumu "Kabul edildi" yap. -->

**Ne karar verdik?**
> Bir nesnenin yüzeylerinin yıllık doğrudan güneş ışınımı maruziyetini
> (kWh/m²) aday konumlar arasında karşılaştıran bir araç yapıyoruz.
> Çıktı "B'de yıllık doğrudan ışınım %X daha düşük" gibi göreli bir
> sonuçtur; deformasyon ya da ömür tahmini değildir.

**Neden "fizik simülasyonu" değil de "karşılaştırma aracı" olarak
tanımladık?**
> Asıl soru kullanıcının sorusu: "Bu nesneyi nereye koymalıyım, hangi
> yüzü daha çok yıpranır?" Fizik bu soruyu cevaplayan motor, ürünün
> kendisi değil. Ayrıca kesin bir yargı yerine aynı yöntemle
> hesaplanmış iki durumu karşılaştırmak daha savunulabilir: modelin
> ortak varsayımları iki tarafı da aynı yönde etkiler.

**Neden tek pilot bölgeli bir kavram kanıtı, genel bir araç değil?**
> Gölge hesabı tamamen DSM'in (binaların ve ağaçların yüksekliğini
> veren sayısal yüzey modeli) kalitesine bağlı ve iyi bir DSM her yerde
> yok. Kavram kanıtının amacı fikrin çalıştığını verinin iyi olduğu tek
> bir bölgede inandırıcı biçimde göstermek; her yerde çalışan genel bir
> araç bu aşamada hem veri hem iş yükü açısından gerçekçi değil.

**Bu çerçevenin bedeli / riski ne?**
> Nesnenin dayanıklılığı veya ömrü hakkında yorum yapamıyoruz; yalnızca
> konumlar ve yüzeyler arasındaki göreli farkı gösterebiliyoruz. Sonuç
> pilot bölgenin dışına doğrudan genellenemez.
