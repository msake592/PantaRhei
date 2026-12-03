## K-004: Difüz ışınım Aşama 2'nin ilk maddesi
- Tarih: 2026-12-01
- Durum: Cevap bekliyor

**Ne karar verdik?**
> MVP yalnızca doğrudan ışınımla çalışır; difüz ışınım Aşama 2'nin ilk
> maddesi olarak eklenecek. O zamana kadar sonuçlar "toplam ışınım"
> diye etiketlenmez.

**Yalnızca doğrudan ışınımla yapılan açık/gölgeli karşılaştırma
farkı neden abartır? Bu, plastik/UV senaryosunda neden özellikle
önemli?**
> Gölgedeki bir yüzey doğrudan ışınım almaz ama gökyüzünden difüz
> ışınım almaya devam eder. Yalnızca doğrudan ışınımla hesaplayınca
> gölgeli yüzey sıfıra yakın çıkar ve iki konum arasındaki fark
> olduğundan büyük görünür. UV'de etki daha güçlü: kısa dalga boyları
> atmosferde çok daha fazla saçılır (Rayleigh saçılması, yaklaşık
> λ⁻⁴), bu yüzden UV'nin önemli kısmı difüz gelir. Plastikte baskın
> bozunma mekanizması UV kaynaklı foto-oksidasyon olduğu için, gölgenin
> "koruduğu" sanılan yüzey aslında önemli UV dozu alır.

**Neden difüzü MVP'ye almadık?**
> Difüz ışınım ayrı bir gökyüzü modeli ve her yüzey için gökyüzü görüş
> faktörü gerektirir; bu ayrı bir karmaşıklık katmanı. Önce doğrudan
> ışınım zincirini (güneş konumu → yüzey normali → DNI·cosθ → gölge)
> doğrulamak, sonra difüzü eklemek hataları ayırmayı kolaylaştırır.

**Bu kararın bedeli / riski ne?**
> MVP sonuçları açık/gölgeli farkını olduğundan büyük gösterir ve bu
> uyarıyla sunulmak zorunda. Difüz eklenince sonuçlar değişecek.
