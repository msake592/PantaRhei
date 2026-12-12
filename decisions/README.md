# Kararlar

Bu dosya projenin tek karar kaydıdır. Yalnızca sonucu gerçekten etkileyen
kritik kararlar buraya yazılır; küçük ve geri alınabilir seçimler kayıt
açılmadan, işin içinde kısaca söylenip geçilir.

Eski K-001..K-013 kayıtları tek bir tabloda toplandı (numaralar kodda ve
belgelerde geçtiği için korundu). Ayrıntıları git geçmişinde:
`git log --diff-filter=D -- decisions/`.

## Kesinleşmiş kararlar

| No | Karar |
|---|---|
| K-001 | Ürün, ömür tahmini değil, konumlar arası **göreceli güneş maruziyeti karşılaştırmasıdır**; tek pilot bölgeli kavram kanıtı. |
| K-002 | Kaynaklı doz–hasar katsayısı yoksa mutlak ömür/hasar tahmini üretilmez; yalnızca "B, A'dan %X daha az alır". |
| K-003 | Kapsam sırası: MVP (doğrudan ışınım) → difüz/UV/sıcaklık → hasar modeli → iklim senaryoları. |
| K-004 | MVP yalnızca doğrudan ışınımdır; sonuçlara "toplam ışınım" denmez, açık/gölgeli farkın abartıldığı uyarısı yazılır. |
| K-005 | SOLWEIG yalnızca alan ölçeğinde ve çapraz doğrulamada (M6); nesne ölçeğindeki yüz bazlı hesap kendi çekirdeğimizin. CityShadeMapper (AGPL) yalnızca çıktı karşılaştırması. |
| K-006 | İklim girdisi PVGIS saatlik TMY; çok yıllık veri ve CMIP6 senaryoları ertelendi. |
| K-007 | Yol haritası tarihsiz, sıralı kilometre taşları; her taşın "bitti" kriteri analitik test veya bağımsız referans. |
| K-008 | Pilot ülke Hollanda: AHN 0,5 m DSM/DTM (CC0) + PVGIS TMY. Sınırlama: AHN yapraksız dönemde toplandı (gölgeli konumu olduğundan güneşli gösterir). |
| K-009 | Pilot: Utrecht, Leidsche Rijn / Grauwaart; aynı parkta ~85 m arayla kısmen gölgeli (OSM way 911547072) ve açık (911547088) aday. Sonuç "engelli konum" karşılaştırması olarak sunulur, "ağaç gölgesi" olarak değil. Ufuk açıları yeniden üretildi (`python -m pantarhei.reproduce_site_selection`, 300 m pencere): eski yöntem belgelenmemiş, değerler yönteme göre 0,3–12,5° farklı; gölgeli konum güneyde ve batıda yine daha engelli, seçim geçerli; bkz. `decisions/evidence/site_selection.json`. |
| K-010 | Nesne: kutu, 2,0 × 1,0 × 1,5 m, yüzleri ana yönlere hizalı; eğik plaka MVP dışı. |
| K-011 | Malzeme: yeşil PE; α ≈ 0,80 (tek patent numunesi, US 2011/0151163 A1; opaklık belgelenmemiş, pigment NIR yansıtıcı). Kaynak notu: `reports/Renkli polietilen güneş soğurması.md`. |
| K-012 | Ham veri git dışında (`data/raw`); eksik veri NaN (asla 0); TMY zaman damgaları UTC ve olduğu gibi; `usehorizon=0` (bu konumda 0 ve 1 birebir aynı çıktı; yeniden doğrulandı, yıllık DNI 963,9 kWh/m²). |
| K-013 | Güneş geometrisi: Spencer (1971), Duffie & Beckman. Kabul ölçütü açıyla değil gölge kaymasıyla: 20 m'lik engelin gölge kenarı ≤ 1 m kayar; pvlib `nrel_numpy` ile karşılaştırma, geometrik yükseklik, h ≥ 5° saatlerde. Eski pvlib bulguları (h < 5° payları, doğu/batı kWh/m²) **doğrulanmadı**; M2'de pvlib ile doğrulanacak. |
| K-014 | Raster kenarı: `Raster.rowcol` pencere dışında hata verir (`contains` ile önceden denetlenir); ışın izleme kenara varan ışını engelsiz (açık gökyüzü) sayar. Bu yalnızca ~200–300 m tampon varsa güvenlidir. Kanıt: 100 m pencere açık konumda ~120 m uzaktaki güney-güneydoğu engelini (≈10°) kaçırıyordu; `fetch` varsayılanı artık 300 m. **Senin seçimin:** hem hata hem kenar kuralı. |

> Bu tablodaki kararlar eski kayıtlardan özetlendi ve uygulandı; eski
> kayıtların cevaplarının büyük kısmı Claude tarafından yazılmıştı. Bir
> satırı değiştirmek istersen söyle, değişiklik burada bir satır olarak
> güncellenir.

## Açık kritik sorular

- **TMY saatlik değeri için Güneş hangi anda hesaplanacak?** (M5)
  Seçenekler: saatin damga anı, damga + `irradiance_time_offset`,
  saat ortası (+30 dk). Etki: üst ve güney yüzü etkilenmez, ama doğu/batı
  sıralaması tersine dönebilir (doğu 299 / batı 251 kWh/m² damga anında;
  256 / 289 +30 dk'da). Bu sayılar doğrulanmadı (üreten kod yok); M2'de pvlib ile yeniden hesaplanacak. Önce PVGIS belgelerinden araştırılacak, sonra
  seçenekler ve öneriyle sana sunulacak.

## Yeni kayıt eklemek

Yalnızca algoritma, yöntem, sayısal şema, veri kaynağı veya doğrulama
yaklaşımı gibi **sonucu etkileyen** bir seçim için. Biçim: tabloya bir
satır; seçenekler ve ödünleşimler kısa, son sütunda **senin seçimin**.
Karar silinmez; değişirse eski satır "Yerini aldı: K-0YY" olur.
