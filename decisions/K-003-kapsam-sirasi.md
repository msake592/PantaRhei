## K-003: Kapsam sırası (MVP → difüz/UV/sıcaklık → hasar → iklim)
- Tarih: 2026-12-01
- Durum: Cevap bekliyor

**Ne karar verdik?**
> MVP yalnızca doğrudan ışınım maruziyeti ve soğurulan enerjiyi
> hesaplar. Ardından sırayla: Aşama 2 difüz ışınım, UV dozu, yüzey
> sıcaklığı, ısıl döngü; Aşama 3 kaynaklı katsayılarla hasar modeli;
> Aşama 4 gelecek iklim senaryoları.

**Neden hasar modeline doğrudan başlamadık, sırayı neye göre
belirledik?**
> Sıra bağımlılık zincirine göre: hasar modeli girdi olarak UV dozuna
> ve sıcaklığa ihtiyaç duyar; bunlar da doğru ışınıma (difüz dahil)
> ihtiyaç duyar. Her katman bir öncekinin doğrulanmış çıktısını
> kullanır. Doğrulanmamış bir ışınım hesabının üstüne hasar modeli
> kurarsak hatanın nereden geldiğini ayıramayız.

**Hangi alternatifler vardı, neden elendi?**
> Doğrudan hasar/ömür modeliyle başlamak (kaynaklı katsayı ve
> doğrulanmış girdiler yok) ya da gelecek iklim senaryolarını erkenden
> eklemek (temel hesap doğrulanmadan belirsizlik katmanı eklemek
> olurdu). İklim verisinin kendisi (TMY) MVP'de kullanılıyor; ertelenen
> yalnızca gelecek senaryoları.

**Bu kararın bedeli / riski ne?**
> MVP'de hasar çıktısı yok. Difüz ışınım eklenene kadar açık/gölgeli
> karşılaştırmalar yanlı (farkı abartır) ve uyarıyla sunulmak zorunda.
