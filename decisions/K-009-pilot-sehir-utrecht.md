## K-009: Pilot şehir Utrecht; aynı parkta açık ve kısmen gölgeli aday çifti
- Tarih: 2026-12-02
- Durum: Cevap bekliyor
<!-- Cevaplar geliştiricinin isteğiyle Claude tarafından yazıldı
(2026-12-02). Kendi kelimelerinle gözden geçirip durumu "Kabul
edildi" yap. -->

**Ne karar verdik?**
> Pilot şehir Utrecht. İki aday konum, Leidsche Rijn'deki Grauwaart
> mahallesinde (André Voltenlaan çevresi), aynı yeşil şeritte ve
> birbirinden yaklaşık 85 m uzakta. İkisi de OSM'de `leisure=playground`:
> - Kısmen gölgeli aday: OSM way 911547072 (RD New yaklaşık
>   132572, 456368). Kum zeminli gerçek oyun alanı, aletleri hava
>   fotoğrafında görünüyor. Ufuk açısı (kuzey/doğu/güney/batı):
>   20°/15°/17°/36°. Gölgeyi batıdaki bina ve doğudaki ağaçlar yapıyor.
> - Açık aday: OSM way 911547088 (RD yaklaşık 132597, 456286).
>   Çimenlik içinde. Ufuk açısı: 33°/21°/1°/2°. Kuzey ve doğuda ağaç
>   var, güney ve batı açık.
> Ağaç örtüsü oranı değil, ufuk açısı ve tepenin açık olması ölçüt
> olarak kullanıldı. Ufuk açıları AHN DSM/DTM'den 100 m × 100 m
> pencerede, gözlemci yüksekliği 1 m varsayılarak hesaplandı; yalnızca
> aday seçimi içindir, güneşlenme sonucu değildir.

**Ülke içindeki asıl veriler her şehirde aynıyken şehri ne belirledi?**
> AHN, PVGIS ve OSM bütün ülkede aynı kalitede; şehirleri ayıran şey
> doğrulama ve yardımcı verilerdi. Utrecht'in avantajı: yaklaşık 20 km
> uzaktaki Cabauw BSRN istasyonu DNI, difüz ve global ışınımı ayrı ayrı
> ölçüyor (PANGAEA'da 1 dakikalık kalite kontrollü veri). Bu, PVGIS
> TMY'yi ve Aşama 2'deki difüz modelini gerçek ölçümle karşılaştırma
> imkânı verir. Ayrıca belediyenin CC0 lisanslı bir ağaç verisi var
> (öznitelikleri ve erişimi henüz doğrulanmadı).

**Neden ilk seçilen çifti (Overvecht ağaç altı + Vleuten plaj) eledik?
Neden tamamen kapalı bir gölgeli aday iyi bir seçim değil?**
> İlk seçimde ölçüt "ağaç örtüsü ne kadar yüksekse o kadar gölgeli"
> idi; bu yanlış bir ölçüttü. Overvecht'te oyun alanı yoğun bir tacın
> tam altında. Üç sorun: (1) AHN yapraksız dönemde toplandığı için
> taç veride seyrek görünür, model yazın gerçekte gölgede olan saatlere
> ışınım hesaplar; sonucu konum değil veri hatası belirler. (2) Tamamen
> kapalı ile tamamen açık arasındaki fark baştan belli, ışın izlemeye
> gerek kalmaz; aracın değeri ara durumlarda. (3) Kapalı bir tacın
> altında nesnenin bütün yüzleri neredeyse sıfır ışınım alır, yüzler
> arası fark kaybolur ve "hangi yüzü daha çok yıpranır?" sorusu
> cevapsız kalır. Ayrıca oradaki aletlerin varlığı hava fotoğrafıyla
> doğrulanamadı. Vleuten adayı ise farklı bir parkta ve kum plajın
> yanındaydı; "aynı parkta taşıma" senaryosunu temsil etmiyordu.

**Aday çiftini neden aynı parkta, kısmen gölgeli bir konumla seçtik?**
> Kullanıcı senaryosu "bunu aynı parkta A'dan B'ye taşısam ne
> değişir?" sorusu. Birkaç yüz metre içindeki iki konum aynı iklimi
> paylaşır, fark yalnızca çevredeki engellerden gelir. Kısmen gölgeli
> konumda gölge günün ve yılın belirli saatlerinde oluşur (batıdaki
> bina öğleden sonra, doğudaki ağaçlar sabah), yani hesap gerçekten bir
> şey ölçer. Gölgeyi yapan engellerin tepede değil yanda olması, yapraksız
> veri hatasının etkisini de azaltır.

**Aday seçim metriğinin zayıf yanları neler?**
> Eşikler (3 m bitki, 6 m tepe yarıçapı, 15–40° kısmen gölgeli aralığı,
> 40–300 m çift mesafesi) keyfi seçildi. Binalar DTM'deki boşluklardan
> yaklaşık olarak ayrıldı. Tarama 673 çokgen oyun alanının hepsini
> kapsıyor ama OSM'de eksik veya yanlış çizilmiş alanlar olabilir.
> 17 aday çiftten yalnızca dördü hava fotoğrafıyla incelendi.
> Hava fotoğrafı yapraklı dönemde, AHN yapraksız dönemde; ağaçların
> ufuk açısı yazın veride olduğundan düşük görünür.

**Bu kararın bedeli / riski ne?**
> - Açık adayın OSM çokgeni, hava fotoğrafında yuvarlak bir çiçek
>   yatağına benziyor ve alet görünmüyor. Konum geçerli bir yerleştirme
>   noktası, ama gerçek bir oyun alanı olduğu doğrulanmadı.
> - Açık aday tamamen açık değil: kuzey ve doğuda ağaçlar (33° ve
>   21°) sabah ve yaz akşamı ışınımını biraz keser. "Güney ve batıdan
>   açık" demek daha doğru.
> - Gölge engeli büyük ölçüde bina. Karşılaştırma "ağaç gölgesi" değil,
>   "engelli konum" karşılaştırması olarak sunulmalı.
> - Sonuç öğleden sonraki gölge farkına dayanacak; sabah farkı küçük
>   kalacak.
> - Cabauw'un ve belediye ağaç verisinin avantajları henüz yalnızca
>   potansiyel; ağaç verisinin boy/taç alanı içerdiği doğrulanmadı.
