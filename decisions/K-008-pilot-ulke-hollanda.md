## K-008: Pilot ülke: Hollanda (AHN DSM + PVGIS-SARAH3)
- Tarih: 2026-12-02
- Durum: Cevap bekliyor
<!-- K-008 ve K-009 cevapları geliştiricinin isteğiyle Claude tarafından
yazıldı (2026-12-02). Kendi kelimelerinle gözden geçirip durumu
"Kabul edildi" yap. -->

**Ne karar verdik?**
> Pilot ülke Hollanda. Yükseklik verisi olarak AHN 0,5 m DSM ve DTM
> (PDOK, CC0), iklim verisi olarak PVGIS TMY (ışınım: PVGIS-SARAH3,
> 2005–2023; meteoroloji: ERA5) kullanılacak.

**Neden Türkiye değil de Hollanda? Bu tercih projenin "kendi
şehrimde bir park" hikâyesinden neyi götürüyor, neyi getiriyor?**
> Türkiye'de ülke çapında açık, ağaçları da içeren yüksek çözünürlüklü
> bir LiDAR DSM bulunmuyor; belediye verilerinin lisansı ve erişimi
> belirsiz. Hollanda'da ise ülkenin tamamı 0,5 m çözünürlükte, CC0
> lisanslı ve tek bir servisten indirilebiliyor. Kavram kanıtının amacı
> fikrin "iyi tanımlanmış verisi olan" bir bölgede çalıştığını
> göstermek olduğu için veri kalitesi önceliklidir. Kaybedilen şey
> kişisel bağ ve yerel hikâye; kazanılan şey doğrulanabilir ve
> tekrarlanabilir bir sonuç. Yöntem veriden bağımsız olduğu için uygun
> veri bulunduğunda Türkiye'ye taşınabilir.

**AHN DSM ağaç ve bitki örtüsünü de içeriyor. Bu proje için neden
yalnızca bina yüksekliği veren bir veri yetmezdi?**
> Bir çocuk parkındaki gölgenin büyük kısmını ağaçlar yapar. Yalnızca
> bina yüksekliği veren bir veriyle ağaç altındaki bir oyun alanı açık
> alan gibi görünür ve iki aday konum arasındaki fark tamamen kaybolur.
> Senaryonun sorusu ("ağaç altına mı, açığa mı koymalı?") ancak
> bitki örtüsü veride varsa cevaplanabilir.

**AHN DSM'in hangi mevsimde (yapraklı/yapraksız) uçuşla toplandığı
neden önemli? Bu, gölgeli konumdaki maruziyeti hangi yönde
yanıltabilir?**
> AHN2 ve AHN3 yapraksız dönemde (fiilen Ocak–Mart) toplandı; AHN4 için
> bunu henüz doğrulamadık. Yapraksız dönemde lazer dalların arasından
> geçip yere ulaşır, bu yüzden ağaç tacı DSM'de olduğundan seyrek
> görünür. Yaz aylarında yapraklı ağaç çok daha fazla gölge yapar.
> Sonuç olarak gölgeli konumun maruziyeti olduğundan yüksek hesaplanır
> ve iki konum arasındaki fark olduğundan küçük çıkar. Bu, difüz
> ışınımın eksikliğinin yarattığı yanlılığın (farkı büyütür) tersi
> yönde çalışır; iki etki birbirini kısmen gizleyebilir. Bu yüzden
> ikisi de sınırlamalar bölümünde ayrı ayrı yazılmalı.

**PVGIS TMY saatlik verisi kendi ufuk (horizon) düzeltmesini
kullanabiliyor. Bizim kendi gölge hesabımızla birlikte kullanınca
gölge iki kez sayılır mı, bunu nasıl kontrol ederiz?**
> Sayılabilir. PVGIS cevabı `use_horizon: true` ve DEM'den hesaplanmış
> bir ufuk kullandığını söylüyor. Bu ufuk düzeltmesi DNI değerlerini
> etkiliyorsa, uzaktaki arazi gölgesi hem PVGIS'te hem bizim DSM ışın
> izlememizde sayılır. Kontrol yöntemi: aynı nokta için TMY'yi
> `usehorizon=0` ve `usehorizon=1` ile iki kez indirip DNI
> sütunlarını karşılaştırmak. Fark varsa `usehorizon=0` kullanılır ve
> gölgenin tamamı bizim hesabımıza bırakılır. Hollanda düz olduğu için
> etkinin küçük olması beklenir, ama bu varsayılmaz, test edilir (M1).

**Verinin lisansı (CC0) bir portföy projesi için neden önemliydi?**
> Proje herkese açık ve GPL-3.0 lisanslı. CC0 veri, sonuçları,
> görselleri ve gerekirse veri kesitlerini hiçbir izin veya atıf
> zorunluluğu olmadan yayımlamaya izin verir. Kısıtlı lisanslı bir
> veriyle demo, ekran görüntüsü ve repoya konan örnek dosyalar hukuki
> belirsizlik taşırdı; bir mülakatçı veya başka bir geliştirici sonucu
> kendisi tekrar üretemeyebilirdi.

**Hangi alternatifler vardı, neden elendi?**
> - Türkiye'de bir şehir: ülke çapında açık LiDAR DSM yok, belediye
>   verilerinin lisansı belirsiz.
> - İsviçre (swissSURFACE3D): açık ve kaliteli, ama Alpler'deki
>   arazi gölgesi ek bir karmaşıklık katmanı getirir; Hollanda'nın düz
>   arazisi ilk sürüm için daha temizdir.
> - İngiltere (Environment Agency LiDAR): açık ama kapsamı bölgeden
>   bölgeye değişiyor.

**Bu kararın bedeli / riski ne?**
> Kişisel bağ ve yerel hikâye kayboluyor. Hollanda'nın iklimi (yüksek
> enlem, sık bulut, yüksek difüz oranı) Türkiye gibi güneşli bir
> ülkeyi temsil etmez; sonuçlar coğrafi olarak genellenemez. Yüksek
> difüz oranı, yalnızca doğrudan ışınımla yapılan MVP'nin yanlılığını
> burada daha belirgin kılar. AHN'in yapraksız toplanması gölgeli
> konumu sistematik olarak olduğundan güneşli gösterir.
