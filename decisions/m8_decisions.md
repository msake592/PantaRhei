# M8 kararları: iklim ve bozunma

M8'in kritik seçimleri burada, seçenekler ve ödünleşimlerle birlikte
tutulur. Ana karar kaydında (`README.md`) tek satır (K-024) bu dosyaya
işaret eder. Her bölümün sonunda **senin seçimin** yazar. Karar
silinmez; değişirse "Yerini aldı" diye işaretlenir.

Bağlam: Utrecht'te yıllık ışınımın yaklaşık yarısı difüz. Difüz
eklenince M5'teki "gölgeli konum %17,5 daha az doğrudan ışınım" farkı
küçülür, çünkü gölgeli konum difüzün çoğunu hâlâ görür. Bu sayfadaki
seçimler küçülmenin ne kadar olduğunu belirler. Sonuçlar göreceli kalır
(K-002); "toplam ışınım" adı ancak difüz eklenince kullanılır (K-004).

Sayılardaki "~" işaretli değerler tipik literatür büyüklükleridir;
kodlanırken ölçülüp `test_sonuclari.md`'ye yazılır.

Seçim tarihi: 2026-12-14. Seçim: 1B, 2B, 3B, 4A (+B duyarlılık),
5B (Ea taraması, p ∈ {0,7; 1}), 6A + B.

---

## 1) Difüz model

| Seçenek | Ne yapar | Kazanç | Kayıp |
|---|---|---|---|
| A. İzotropik | Yüz difüzü = DHI × SVF | Tek parametre, gölgeyle bağlamak kolay | Güneş çevresi parlaklığını görmez; dikey yüzde ~%10 hata (güneye bakan düşük, kuzey yüksek). Kutunun 9/11'i dikey |
| **B. Hay–Davies** | Difüz = circumsolar (pay = DNI / dış atmosfer ışınımı, güneş yönünden) + izotropik | Circumsolar pay DDA güneşli kesriyle, izotropik pay SVF ile çarpılır: gölge modeliyle fiziksel olarak tutarlı. `pvlib.irradiance.haydavies` ile birebir doğrulanır | Ufuk parlaması yok; dikey yüzü biraz düşük gösterebilir |
| C. Perez (1990) | İzotropik + circumsolar + ufuk bandı; 8 berraklık kutusundan deneysel katsayı | Dikey yüzde en iyi bilinen model | Ufuk bandı gölgeli konumda ağaçların kapattığı yer: modellenmezse gölgeli konum fazla aydınlık çıkar (fark yanlış yönde küçülür); modellemek ek varsayım ister. Kutu sınırında katsayı sıçraması, negatif F1 kırpması |

Yerden yansıma (küçük seçim): albedo sabit (çim, kaynaklı değer), yüzün
zemin görüşü (1 − cos eğim)/2; engellerin yansıması yok sayılır.

**Senin seçimin: B.** Perez gölgesiz yüzlerde pvlib ile yanına konup
"model seçimi belirsizliği" olarak raporlanır.

## 2) SVF (gökyüzü görüş faktörü, yüz noktası başına)

| Seçenek | Ne yapar | Kazanç | Kayıp |
|---|---|---|---|
| A. Monte Carlo ışınları | Yarıküreye kosinüs ağırlıklı rastgele DDA ışınları | Her geometride çalışır, kod basit | Gürültü ~1/√N (1000 ışında nokta başına ~%1,5); sabit tohum şart; maliyet B'nin katları |
| **B. Ufuk profili + kapalı form** | Her noktada N azimutta DDA ile en yüksek engel açısı; eğik yüz görüş faktörü her dilimde analitik integre | DSM 2,5 boyutlu (altı boş çıkıntı yok), bu yüzden profil DSM'e göre tam; tek hata azimut ayrıklaştırması. Gürültüsüz, deterministik, zamandan bağımsız (bir kez hesaplanır). Kutu başı ~13 bin ışın | İki ışın arasındaki dar engel (direk, ince gövde) kaçabilir: açısal "atlama". 36/72/144 azimut yakınsamasıyla ölçülür |
| C. SOLWEIG SVF | Zemin pikseli SVF'si | Bağımsız, hazır | Yüz yönelimi yok; dikey yüzü temsil etmez. Yalnız doğrulamada (6B) |

Ortak sınırlamalar: engellerin yansıttığı/yaydığı ışık yok (gölgeli
konum biraz karanlık); AHN yapraksız (K-008), yazın SVF yüksek çıkar;
kenar açık gökyüzü (K-014).

**Senin seçimin: B.**

## 3) UV kaynağı

Fizik: UV (280–400 nm) toplamın ~%3–5'i; Rayleigh saçılması nedeniyle
açık havada bile UV'nin yarıdan fazlası difüz olabilir; bulutta UV/toplam
oranı artar.

| Seçenek | Ne yapar | Kazanç | Kayıp |
|---|---|---|---|
| A. Sabit yüzde | UV = k × toplam | Tek kaynaklı sayı | Konumlar arası UV oranı toplam ışınım oranının aynısı; k sadeleşir, yeni bilgi yok |
| **B. Doğrudan ve difüz için ayrı UV payı** | Gerekirse bulutluluk indeksine bağlı | Gölgeli konum doğrudanı (UV'ce fakir) kaybeder, difüzü (zengin) korur: UV farkı toplam farktan küçük çıkar. Bozunma için asıl fark | İki-üç kaynaklı katsayı; genelde başka iklimde ölçülmüş |
| C. Uydu UV (CAMS/TEMIS) | Saatlik ölçüme dayalı UV | Gerçek veri | Ağ izni yok; TMY ayları farklı yıllardan, saat saat kaynak yıl eşleştirmesi; yeni veri kaynağı (K-006 değişir) |

Ortak sınırlama: geniş bant UV; PE'nin etki spektrumu (~300–340 nm)
ağırlıklandırılmaz.

**Senin seçimin: B.** Kaynak bulunamazsa uydurulmaz; kullanıcıya
sorulur, A'ya düşülür.

## 4) Yüzey sıcaklığı

Denge (yüz başına, saatlik): α·G_soğurulan + ε·(SVF·L_gök + (1 − SVF)·σT_hava⁴)
= ε·σ·T⁴ + h_c·(T − T_hava). L_gök PVGIS'in IR(h) sütunu.

Neden hassas: Arrhenius üstel. Ea ≈ 50 kJ/mol ve ~40 °C'de 1 °C hata
→ bozunma hızında ~%6 (Ea / (R·T²)); 5 °C tepe hatası o saatte ~%35.

| Seçenek | Ne yapar | Kazanç | Kayıp |
|---|---|---|---|
| **A. Saatlik kararlı denge** | Isıl kütle yok; her saat bağımsız çözülür | Az parametre (α = 0,80 var, ε ve h_c kaynaklı). Denklem T'de monoton: tek kök, Newton 3–5 adımda yakınsar, kararlılık sorunu yok | Isıl gecikme yok, öğlen tepesini hafif abartır. Kontrol: τ = ρ·c·d / h ≈ 950·1900·0,005 / 15 ≈ 10 dk < 1 saat; rüzgârsız saatte (h ≈ 5) τ ~30 dk, bu saatler sayılır |
| B. Geçici (lumped) model | Duvar ısı kapasitesiyle zaman adımlı | Gecikme ve sönüm | Kalınlık ve ρc girdi (bilinmiyor). Δt = 3600 s, τ = 600 s: açık Euler patlar (Δt < 2τ gerekir); örtük Euler ya da alt adım şart |
| C. PV modül modelleri (Faiman, Sandia) | Ampirik U0 + U1·v | Hazır, pvlib'de | Cam/silikon modüle uydurulmuş; PE için yeniden uydurma verisi yok |

Ortak belirsizlikler: h_c bağıntıları ±%30 farklı (tepe birkaç °C);
rüzgâr 10 m → ~1,5 m log profili (z0 ≈ 0,1 m, katsayı ~0,6); iki konum
aynı rüzgârı görür; kutu içi yalıtılmış (adyabatik) sayılır, tepe üst
sınırdan.

**Senin seçimin: A**, h_c ve ε duyarlılık bandıyla; B bir duyarlılık
testi olarak (örtük Euler) koşulur.

## 5) Bozunma indeksi

Biçim: I = Σ_t UV_t^p · exp(−Ea/R · (1/T_t − 1/T_ref)). Konumlar arası
oranda T_ref sadeleşir; kritik parametreler Ea ve p.

| Seçenek | Ne yapar | Kazanç | Kayıp |
|---|---|---|---|
| A. UV × Arrhenius | Tek indeks | PE'nin ana mekanizması fotooksidasyon; yorum kolay | Nemin rolü görünmez |
| **B. A + ayrı ıslaklık süresi (TOW)** | TOW = yüzey sıcaklığı çiy noktasının altında kalan saatler; çarpılmaz, yan yana raporlanır. ISO 9223 hava tabanlı TOW (RH > %80, T > 0 °C) referans | İki mekanizma ayrı görünür; kaynaksız birleştirme katsayısı yok. Konumlar ayrışır: açık konum gece daha çok ışınımla soğur, çiylenir; gölgeli daha az çiylenir, yavaş kurur | İki sayı; PVGIS TMY'de yağış yok, yağmurla ıslanma modellenemez (TOW yalnız yoğuşma) |
| C. Nem çarpanlı tek indeks (Peck tipi RH^n) | Tek sayı | Tek sayı | PE hidrolizle bozunmaz; n için PE kaynağı yok, uydurma parametre |

Parametreler: Ea PE için kaynaklı bir aralıkta taranır (tek değer
verilmez). p = 1 karşılıklılık (reciprocity); polimerlerde p sıklıkla
0,6–1; p < 1 düşük şiddeti (difüzü) daha etkili yapar, gölgeli konumun
aleyhine.

**Senin seçimin: B**, Ea taraması ve p ∈ {0,7; 1}.

## 6) Doğrulama

**A. Analitik + pvlib + PVGIS iç tutarlılığı**

- Engelsiz dikey yüz SVF = 0,5, yatay = 1; sonsuz kanyon kapalı formu
  (SVF integrali).
- Gölgesiz yüzde `pvlib` haydavies / perez (formül, açı, birim).
- Gölgesiz yatayda doğrudan + difüz = PVGIS GHI (okuma, zamanlama).
- Doğrusallaştırılmış enerji dengesinin kapalı çözümü; °C/K tuzağı.
- T = T_ref'te Arrhenius = 1.

**B. SOLWEIG SVF'siyle zemin pikseli karşılaştırması** (M6 kurulumu).
SOLWEIG SVF'yi gölge dökümüyle, farklı ayrıklaştırmayla hesaplar;
birkaç %'lik fark beklenir. Plan, kabul ölçütünü kodlamadan önce
sormaktı; ölçüt sonuçlar çıktıktan sonra soruldu ve kullanıcı ölçütsüz
raporlamayı seçti (aşağıda "Sonradan verilen kararlar").

Doğrulanamayan: yüzey sıcaklığının mutlak değeri (ölçüm yok); yalnız
makullük kontrolü (koyu plastik NL yazında öğlen ~50–60 °C) ve
duyarlılık bandı.

**Senin seçimin: A + B.**

## Kapsam

İki M5 konumu (açık, kısmen gölgeli). M7'nin en iyi ve en kötü
yerleşimi de eklenir (kutu başına birkaç saniye; küçük, geri alınabilir
seçim).

## Sonradan verilen kararlar (2026-12-14)

- **UV ayrımı:** iki kaynaklı model (Laguarda & Abal 2019 global UV-A +
  Román ve ark. 2013 açık gün difüz payı) onaylandı. Ayrımın kendi
  etkisini göstermek için 3A (yüze UV = f_UV × yüz kısa dalga ışınımı,
  ayrım yok) duyarlılık tablosuna ayrı satır olarak eklendi.
- **SOLWEIG SVF:** ölçüt yok, yalnız rapor. Ölçüt sonuçlar görüldükten
  sonra konmadı. Karşılaştırma zemin pikselinde yatay SVF'dir; kutu yüzü
  SVF'sini doğrulamaz (SOLWEIG yüz SVF'si vermez). Yüz SVF'sinin
  doğrulaması analitik testlerdir (engelsiz 1 / 0,5, kanyon, yakınsama).

## Parametreler ve kaynakları

| Parametre | Değer | Kaynak | Durum |
|---|---|---|---|
| Global UV-A / GHI | a0·kt^a1·m^a2, (0,054; −0,24; −0,20) | Laguarda & Abal 2019, ISES SWC, F21, LES (Uruguay), h > 7° | kullanıldı |
| Açık gün UV-A difüz payı | 0,45 (bant 0,40 / 0,50) | Román ve ark. 2013, Tellus B 65, 19578 (Granada) | **kullanıcı onayladı** (2026-12-14): iki kaynaklı model + 3A duyarlılık satırı |
| Çim UV albedosu | 0,015 | Turner & Parisi 2018 derlemesi (Diffey ve ark. 1995: %1,2–1,8) | kullanıldı |
| Zemin albedosu | 0,23 | FAO-56 referans çim | kullanıldı |
| PE uzun dalga ε | 0,92 (bant 0,85 / 0,97) | Engineering ToolBox "polyethylene, black plastic" (zayıf) | kullanıldı, bantla |
| h_c | 4 + 4·v (± %30) | ISO 6946 Ek C; yayılım Mirsadeghi ve ark. 2013 | kullanıldı |
| Rüzgâr profili | z = 1,5 m, z0 = 0,1 m | log profil, Wieringa sınıfı | kullanıldı (küçük seçim) |
| Ea | 30,2 / 55 / 85,6 kJ/mol | Fairbrother ve ark. 2019 (HDPE, NIST) | kullanıldı |
| p | 0,7 / 1 | aynı çalışma: 0,54–1,2 | kullanıldı |
| Duvar (toplu model) | 5 mm, ρ 950, c 1900 | varsayım, yalnız duyarlılık | kullanıldı |
| SOLWEIG SVF kabulü | ölçüt yok, yalnız rapor | – | **kullanıcı seçti** (2026-12-14) |

Küçük seçim (kayıtsız): yüzey sıcaklığı ve indeks yüz noktası başına
hesaplanıp sonra ortalanır (Arrhenius dışbükey; önce ortalamak indeksi
düşük verir). Sonuçlar: `test_sonuclari.md` M8 bölümü.
