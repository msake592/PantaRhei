# CLAUDE.md

Bu dosya, Claude'un (ve diğer katkıcıların) bu repoda nasıl çalışacağını
anlatır. Repo içinde izlenir; yerel, git dışı eski bir `CLAUDE.md` varsa
bu dosya onun yerini alır. Kullanıcı Türkçe yazar; yanıtlar Türkçe olur.

## Proje amacı

PantaRhei, 3D nesnelerin farklı konumlarda uzun vadede güneşe maruziyetini
karşılaştıran bir kavram kanıtıdır (portfolyo projesi). Çıktı **göreceli
karşılaştırmadır** ("B konumu A'dan %X daha az yıllık doğrudan ışınım
alır"); kaynaklı malzeme katsayısı yoksa mutlak ömür/hasar tahmini
üretilmez (K-002). Ayrıntı: `README.md`, yol haritası: `ROADMAP.md`.

MVP: tek plastik nesne (kutu, K-010), Utrecht'te iki aday konum (açık ve
kısmen gölgeli, K-009), yıllık doğrudan ışınım (kWh/m²), kaynaklı bir
katsayıyla soğurulan enerji. MVP yalnızca **doğrudan** ışınımı modeller;
sonuçlara "toplam ışınım" denmez (K-004).

## Çalışma kuralları (en önemli bölüm)

Projenin bilimsel çekirdeğini kullanıcı kendisi yazar; Claude inceler.

1. **Çekirdek hesaplar kullanıcıya aittir** (🧠 ile işaretli kilometre
   taşları): güneş geometrisi, yüzey ışınımı, gölge hesabı ve doğrulama
   testleri. Claude bunları ilk önce **yazmaz**; kullanıcı yazar, Claude
   inceler, hataları ve eksikleri açıklar. Kullanıcı açıkça istemedikçe
   bu modüller için çözüm kodu verilmez.
2. **Yan işleri Claude yazabilir:** veri yükleyiciler, CLI, grafikler,
   README ve dokümantasyon, paket iskeleti.
3. **Karar kayıtları (`decisions/K-0XX`):** Claude yalnızca **soru**
   yazar; cevap, ipucu ya da öneri yazmaz. Cevapları kullanıcı kendi
   kelimeleriyle doldurur ve kaydı "Kabul edildi" yapar. Şablon ve
   indeks: `decisions/README.md`. Her geliştirme adımından sonra o
   adımdaki kararlar için yeni soru kaydı açılır. Karar silinmez;
   değişirse yeni kayıt açılır, eskisi "Yerini aldı: K-0YY" olur.
   Cevap bekleyen kayıtları cevaplanmış gibi ele alma.
4. Karar kayıtlarına ve `ROADMAP.md`'ye uymayan bir şey gerekiyorsa
   sessizce sapma; önce sor.

## Klasör yapısı

```
src/pantarhei/
  config.py          Pilot bölgenin sabitleri (SITES: "golgeli", "acik"; RD New dönüşümü)
  fetch.py           Ham veriyi tek komutla indirir (python -m pantarhei.fetch)
  loaders/pvgis.py   PVGIS TMY indirme ve okuma
  loaders/ahn.py     AHN DSM/DTM (0,5 m, RD New) indirme ve okuma
tests/               pytest testleri (varsayılan olarak çevrimdışı)
decisions/           Karar kayıtları K-0XX-*.md + README.md (şablon, indeks)
ROADMAP.md           Sıralı kilometre taşları (M0..); "bitti" kriterleri
reports/, research_notes/   Malzeme araştırması (kaynaklar, α değeri)
data/                Ham veri; git dışı (gitignored)
```

Sıradaki: `solar.py` (M2, kullanıcı yazar), ardından yüzey ışınımı ve
gölge modülleri.

## Kurulum, test, çalıştırma

Python >= 3.11.

```bash
pip install -e ".[dev]"          # numpy, pandas, requests, rasterio, pyproj + pytest, pvlib
pytest                           # çevrimdışı testler (-m 'not network' varsayılan)
pytest -m network                # (varsa) internet gerektiren testler
python -m pantarhei.fetch        # PVGIS TMY + AHN indirir -> data/raw (ağ gerekir)
```

Ayrı bir build adımı yoktur (saf Python paketi); "build" doğrulaması
`pip install -e ".[dev]"` ve `pytest`'in geçmesidir. Bir iş, testler
geçmeden bitmiş sayılmaz.

Ağ gerektirenler: PVGIS (`re.jrc.ec.europa.eu`) ve PDOK/AHN
indirmeleri. Testler bunlara dokunmaz; ağ olmadan çalışan testler
sahte/küçük yerel veriyle yazılır (örn. `tests/test_ahn.py` küçük
GeoTIFF üretir). İndirme gerektiren bir şeye erişilemiyorsa uydurma,
mock'lama ya da tahmin yapma; neyin eksik olduğunu söyle.

## Kod stili ve isimlendirme

- Python, `from __future__ import annotations`, tip ipuçları, modül
  başında kısa docstring (neyi, hangi birimle yaptığı).
- Kod tanımlayıcıları İngilizce, `snake_case`; yorumlar, docstring'ler,
  karar kayıtları ve kullanıcıya dönük metin Türkçe.
- **Birimler sütun/değişken adında yazılır:** `dni_w_m2`, `temp_air_c`,
  `wind_speed_m_s`, `ghi_w_m2`. Açılar için derece mi radyan mı olduğu
  adda ya da docstring'de belirtilir.
- **Eksik veri NaN'dır, asla 0 değil.** Eksiği 0'a çevirmek, doldurmak
  veya sessizce atlamak yok; eksik sayıları raporlanır.
- Zaman damgaları UTC'dir. Koordinatlar: WGS84 (enlem, boylam) ve RD New
  (EPSG:28992, metre; `always_xy=True`).
- Sabit veri sınıfları `@dataclass(frozen=True)`.
- Sayısal sonuçların yanında kaynak/varsayım (algoritma, tolerans,
  katsayının kaynağı) belgelenir; kaynaksız katsayı kullanılmaz.

## Git ve güvenlik

- Her iş ana branch'ten yeni bir branch'te yapılır; anlamlı her adımdan
  sonra commit ve push.
- Merge, force-push, CI ayarı değişikliği ve büyük mimari kararlar için
  önce kullanıcıya sorulur. PR'ları kullanıcı merge eder.
- API anahtarı veya token asla repoya yazılmaz (`.env` gitignored).
- İşi yarıda bırakırken kalınan yer push edilir ve kısaca özetlenir.
