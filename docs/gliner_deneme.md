# GLiNER2.5-Decide-TR denemesi (doğrulama seti, işlemci) — 15.12.2026

`python src/gliner_dene.py modeller/flag-model-kendi-v6+modeller/flag-model-kendi-v4f --gliner sevket09/GLiNER2.5-Decide-TR`
(gliner2 2.2.0, i5-11400H, 6 iş parçacığı, toplam 8,3 dk)

- Bizim model: `flag-model-kendi-v6+…` · GLiNER: `sevket09/GLiNER2.5-Decide-TR`
- 683 müşteri cümlesi, 276 diyalog (çağrı başına ~2,5 müşteri cümlesi). test3 kullanılmadı.
- Soru biçimleri: **coklu** = tek soruda tüm türler (+ "hiçbiri"); **evet-hayir** = her tür için ayrı soru.
- GLiNER eşiği doğrulamada seçildi: coklu **0.7** · evet-hayir **0.8** (bizim modelin eşikleri de doğrulamada seçilmişti).

## 1. Cümle düzeyi kıyas (P / R / F1 · yanlış alarm)

| Tür | Gerçek cümle | Bizim | GLiNER coklu | GLiNER evet-hayir |
| --- | --- | --- | --- | --- |
| SIKAYET | 281 | 0.81 / 0.86 / **0.83** · 56 | 0.66 / 0.49 / **0.57** · 71 | 0.74 / 0.53 / **0.62** · 51 |
| IPTAL | 59 | 0.77 / 0.92 / **0.84** · 16 | 0.43 / 0.92 / **0.59** · 71 | 0.59 / 0.85 / **0.69** · 35 |
| KUFUR | 90 | 0.99 / 0.82 / **0.90** · 1 | 0.47 / 0.81 / **0.60** · 81 | 0.37 / 0.82 / **0.51** · 126 |
| IADE | 36 | 0.95 / 0.97 / **0.96** · 2 | 0.77 / 0.83 / **0.80** · 9 | 0.58 / 0.94 / **0.72** · 25 |

Cümlenin tür kümesini tam doğru bilme: bizim %82,1 · coklu %53,9 · evet-hayir %54,3

Eşik taraması (ortalama F1) — coklu: 0.2: 0.58 · 0.3: 0.60 · 0.4: 0.61 · 0.5: 0.62 · 0.6: 0.63 · 0.7: 0.64 · 0.8: 0.63 ·
evet-hayir: 0.2: 0.56 · 0.3: 0.58 · 0.4: 0.59 · 0.5: 0.60 · 0.6: 0.61 · 0.7: 0.62 · 0.8: 0.64

## 2. Eş anlamlı testi ("başka firmaya geçme")

30 gitme cümlesi (listedeki ifadeler kullanılmadan) + 30 ilgisiz cümle, hepsi yapay.

| Yöntem | Yakalanan gitme | Yanlış alarm (ilgisiz) |
| --- | --- | --- |
| Kelime listesi (15 ifade) | 0 / 30 | 0 / 30 |
| GLiNER coklu, eşik 0.2 | 30 / 30 | 5 / 30 |
| GLiNER coklu, eşik 0.3 | 30 / 30 | 4 / 30 |
| GLiNER coklu, eşik 0.4 | 30 / 30 | 4 / 30 |
| GLiNER coklu, eşik 0.5 | 29 / 30 | 4 / 30 |
| GLiNER coklu, eşik 0.6 | 27 / 30 | 4 / 30 |
| GLiNER coklu, eşik 0.7 | 26 / 30 | 3 / 30 |
| GLiNER coklu, eşik 0.8 | 23 / 30 | 2 / 30 |
| GLiNER evet-hayir, eşik 0.2 | 11 / 30 | 0 / 30 |
| GLiNER evet-hayir, eşik 0.5 | 8 / 30 | 0 / 30 |
| GLiNER evet-hayir, eşik 0.8 | 6 / 30 | 0 / 30 |

## 3. Hız (işlemci)

- Bizim model: cümle başına ~15 ms (toplu)
- GLiNER coklu: cümle başına ~197 ms (toplu 8), tek tek ~229 ms; ortalama çağrıya ek ~0,5 sn
- GLiNER evet-hayir: cümle başına ~381 ms (toplu 8), tek tek ~377 ms; ortalama çağrıya ek ~0,9 sn

## Sonuç

- Dört ana türde bizim model her türde belirgin daha iyi (F1 0,83–0,96 / GLiNER 0,51–0,80); yanlış alarm GLiNER'de
  çok daha fazla (ör. küfürde 1'e karşı 81–126). **GLiNER ana türlerde bizim modelin yerine geçmez.**
- Kelime listesinde olmayan söyleyişlerde (özel tür) fark tersine: liste 0/30, GLiNER coklu 26–30/30, ilgisiz cümlede
  3–4/30 yanlış alarm. **Özel türler için "anlamdan bul" katmanı olarak değerli** (K-031).
- Hız sorun değil: coklu biçimde cümle başına ~0,2 sn, yalnız müşteri cümlelerinde ve yalnız tanımı olan özel türlerde.
- Uyarı: eş anlamlı seti küçük ve yapay (30 + 30). Gerçek çağrıda ilgisiz cümle çok daha fazla; yanlış alarm oranı
  doğrulama setinin gerçek cümlelerinde ayrıca ölçülmeli (eşik oradan seçilir).
