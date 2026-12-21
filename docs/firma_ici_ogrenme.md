# Firma içi öğrenme ve güven ölçümü

Firma, arayüzde incelediği çağrılarla flag modelini **kendi sunucusunda** güncelleyebilir. Veri dışarı çıkmaz,
internet gerekmez, çalışan sistem kendiliğinden değişmez.

## Ne zaman?

Ayda bir ya da birkaç yüz yeni çağrı incelendiğinde. Yeterlilik: en az 30 tam incelenmiş çağrı ve eğitim payında en az
100 flag (`--en-az-cagri`, `--en-az-flag`). "Tam incelenmiş" demek, modelin koyduğu her flag'e ✓ / ✗ / Tür kararı
verilmiş ve kaçanların "Flag ekle" ile işaretlenmiş olması demektir. Yarım incelenen çağrı alınmaz.

## Adımlar

1. Önce verinin yeterli olup olmadığını kontrol edin. Bu adım eğitim yapmaz, birkaç saniye sürer:

       python src/firma_guncelle.py --mevcut modeller/flag-model-kendi-v8b+modeller/flag-model-kendi-v8c+modeller/flag-model-kendi-v8d+modeller/flag-model-kendi-v8e+modeller/flag-model-kendi-v8f+modeller/flag-model-kendi-v8g --kuru

2. Veri yeterliyse modeli güncelleyin:

       python src/firma_guncelle.py --mevcut modeller/flag-model-kendi-v8b+modeller/flag-model-kendi-v8c+modeller/flag-model-kendi-v8d+modeller/flag-model-kendi-v8e+modeller/flag-model-kendi-v8f+modeller/flag-model-kendi-v8g \
           --cikti modeller/flag-model-firma-2026-12 --genel-test data/bilou/test2_altin.jsonl

   Süre ekran kartıyla 5–15 dakika, yalnız işlemciyle daha uzun.

3. `modeller/flag-model-firma-2026-12/guncelleme_raporu.md` dosyasını okuyun. Rapor eski ve yeni modeli firma
   testinde (incelenmiş çağrıların kalıcı %20'si) ve genel testte karşılaştırır.
   - **KABUL** çıktıysa: raporda yazan `FLAG_MODEL_DIR=...` değerini backend ayarına yazın ve backend'i yeniden
     başlatın.
   - **RET** çıktıysa: hiçbir şey yapmayın. Çalışan model aynen kalır. Nedenler raporda yazar; çoğu zaman sebep
     incelenmiş çağrının az olmasıdır.

4. Geri dönmek için `FLAG_MODEL_DIR` değerini eski hâline çevirip backend'i yeniden başlatmanız yeterli. Eski
   modeller silinmez.

## Kabul kuralı

Firma testinde ortalama esnek F1 düşmemeli. En az 5 örneği olan hiçbir tür 0,03'ten fazla düşmemeli. Genel test
verildiyse orada da hiçbir tür 0,03'ten fazla düşmemeli.

## Nasıl çalışır?

Çalışan topluluğun **ilk** modeli (ör. v6) ince ayardan geçirilir. Eğitim verisi firma verisi ile 1.000 şablon
diyaloğudur; şablon diyalogları modelin eski bildiklerini unutmasını azaltır. Ayar düşük öğrenme oranıyla
(2e-5) ve 3 epok yapılır. Topluluğun ikinci modeli (şu an v8c) aynen kalır.

Tür eşikleri çalışan modelden kopyalanır. Küçük veride yeniden seçilen eşikler uç değerlere kaçabiliyor: 16.12'de
v7 için İADE −3,0 seçildi ve İADE 0,90'dan 0,83'e düştü. Aynı model v6'nın eşikleriyle v6'yı geçti. Eşikleri
yine de yeniden seçtirmek isterseniz `--esik-ayarla` kullanın.

Gereken dosya `model.safetensors`'tır, yani PyTorch ağırlığı. Çalışma paketinde yalnız ONNX olduğu için
eğitilebilir paketi kullanın: `python src/modelleri_paketle.py --egitilebilir`.

Yalnız modelin dört temel türü eğitilir: ŞİKAYET, İPTAL, KÜFÜR ve İADE. Firmanın kendi türleri (kelime listesi,
anlamdan bul) arayüzden ayarlanır.

## Güven ölçümü

Arayüzdeki güven yüzdesinin gerçekte ne kadar tuttuğunu ölçer. Örneğin model "%90 eminim" dediğinde flag'lerin
gerçekten ~%90'ı doğru mu?

    # etiketli doğrulama cümlelerinde (model gerekir)
    python src/guven_olc.py modeller/flag-model-kendi-v8b+modeller/flag-model-kendi-v8c+modeller/flag-model-kendi-v8d+modeller/flag-model-kendi-v8e+modeller/flag-model-kendi-v8f+modeller/flag-model-kendi-v8g

    # arayüzde incelenmiş gerçek çağrılarda (kayıtlı güven + insan kararı; model gerekmez)
    python src/guven_olc.py --db

Tablolar nasıl okunur:
- **Fark:** gerçek doğruluk eksi ortalama güven. Eksi değer modelin fazla emin olduğunu gösterir.
- **ECE:** güvenle gerçek doğruluk arasındaki ortalama fark. 0'a yakın olması iyidir.
- **Eşik altı/üstü tablosu:** Flag Arama → İncelenecekler'de hangi güvenin altındaki flag'lerin insana
  gösterilmesi gerektiğini seçmeye yarar.
