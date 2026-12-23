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

Etiket düzeltmesi (22.12): üç sırada tutar farkı söyleniyor ama itiraz etiketi unutulmuştu ("normalde iki yüz lira
ödüyorum bu ay beş yüz lira gelmiş", "tarifem aylık yüz seksen lira ama iki yüz kırk yazılmış", "üç yüz lira yerine
altı yüz lira çekilmiş"); FATURA_ITIRAZ + SIKAYET eklendi. Bu set kör test değil, geliştirme setidir.

- `grok_test.jsonl`: 12 konuşma, Grok ile üretildi (23.12), arayüzde elle deneme için. 3 fatura itirazı, 2 iptal
  (rakibe geçiş), 2 iade, 1 küfürlü şikâyet, 1 olumsuz söz ("hayır iptal etmeyin"), 1 övgü, 2 nötr.
  Grok'un bariz etiket hataları düzeltildi: "bu para geri gelsin istiyorum" ŞİKAYET → İADE; "ekran çatlamıştı" İADE
  → ŞİKAYET; "iki yüz elli lira fazla alınmış" ve "çift çekim olmuş gibi" İADE → FATURA_ITIRAZ + ŞİKAYET.
  İlk satırın başındaki eksik `{` eklendi.
