# Yapay test konuşmaları

Gerçek çağrı yok; elle yazılmış, kişisel veri içermez. `src/ses_uret.py` ile seslendirilir,
`src/uctan_uca.py` ile ölçülür. Eğitimde kullanılmaz (yalnız test).

- `fatura_test.jsonl`: 24 konuşma, Fatura itirazı (FATURA_ITIRAZ) özel türü için. 8 açık itiraz, 6 dolaylı
  itiraz ("itiraz/fatura" geçmeden), 4 itirazsız fatura sorusu, 3 fiyatla ilgisiz şikâyet, 3 itiraz + iade/iptal.
  İtiraz parçaları ayrıca SIKAYET olarak da etiketli (itiraz aynı zamanda şikâyettir).

```
python src/ses_uret.py --girdi data/sentetik/fatura_test.jsonl --adet 24 --cikti data/ses_fatura
python src/uctan_uca.py data/ses_fatura --api http://localhost:8001 --tur FATURA_ITIRAZ
```
