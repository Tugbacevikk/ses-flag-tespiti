# Mimari kararlar

Her kararın nedeni ve neyin karşılığında verildiği. Karar değişirse eski kayıt silinmez, "yerini aldı" notu düşülür.

## K-001 · STT: mihu (sherpa-onnx, CPU) — 30.11.2026

**Karar:** Konuşma tanıma `mihuai/turkish-stt-66m-v2` (akışlı Zipformer transducer, int8, ~68 MB) ile yapılır.

**Neden:** Sistem GPU'suz sunucuda çalışmalı. Hedef yük günde 1.000–10.000 çağrı; 10.000 × 5 dk ≈ 833 saat ses,
8 saatlik pencerede bitirmek için toplamda ~104× gerçek zaman gerekir. Ölçümler (sesli-asistan-gateway
`docs/olcumler.md`): mihu CPU'da RTF 0,08–0,10 (~11–13× gerçek zaman, işçi başına); Whisper medium CPU'da gerçek
zamandan yavaş. mihu ile hedef 8–10 paralel işçiyle tek CPU sunucusunda ulaşılabilir.

**Bedeli:** mihu eğitilemiyor (checkpoint yok) ve bazı kayıtlarda Whisper'dan daha çok hata yapıyor. Bu yüzden flag
modeli mihu'nun gerçek hatalarıyla eğitilecek (sentetik ses → mihu → metin). Lisans: mihu Community License v1.0,
"Powered by mihu" atfı gerekli.

## K-002 · Kuyruk: Redis Streams (yerel modda iş parçacıkları) — 30.11.2026

**Karar:** İşler Redis Streams ile dağıtılır (tüketici grubu, XACK, XAUTOCLAIM ile çöken işçinin işini devralma,
ölü mektup akışı). `REDIS_URL` verilmezse API işleri aynı süreçte iş parçacıklarıyla yapar (geliştirme, tek makine).

**Neden:** Vietnamese projesindeki ADR-0001 ile aynı: Celery Windows'ta sorunlu, Redis Streams kodu orada test
edilmiş. Yeniden deneme ve iş durumu takibi (teknik plandaki şart) karşılanıyor.

## K-003 · Konuşmacı: önce stereo kanal ayrımı, diarization yok — 30.11.2026

**Karar:** Stereo kayıtta her kanal bir konuşmacıdır (`KANAL_ROLLERI`, varsayılan sol=MUSTERI, sağ=TEMSILCI).
İki kanal birbirinin kopyasıysa kayıt mono sayılır. Mono kayıtta konuşmacı `BILINMIYOR` olur.

**Neden:** Santraller genelde stereo kaydeder; kanal ayrımı hatasız ve bedava. Vietnamese projesinde pyannote
sistemi çok yavaşlatmıştı, ONNX diarization konuşmacıları tam ayıramamıştı. Diarization ancak mono kayıtlar
gerçekten çoğunluktaysa eklenir.

**Açık soru:** Şirketin kayıtları stereo mu, hangi kanal kimin? (santral ekibine sorulacak)

## K-004 · Temsilci sözleri flag sayılmaz — 30.11.2026

**Karar:** Model temsilci sırasını da etiketler ama sonuçta temsilci kelimelerinin etiketi `O` yapılır, flag tablosuna
yazılmaz; modelin ham etiketi `model_etiket` alanında saklanır (hata analizi için).

**Neden:** "İptal talebinizi anlıyorum" müşterinin iptal istediği anlamına gelmez (etiket_kurallari.md).

## K-005 · Veri: sentetik + gerçek insan yazısı + kendi kayıtlarımız; gerçek çağrı verisi pilotta — 30.11.2026

**Karar:** Eğitim verisi: (1) Gemini ile üretilen etiketli diyaloglar, (2) açık lisanslı gerçek şikâyet/hakaret
metinleri (LLM ile etiketlenip elle kontrol edilir), (3) TTS + telefon kodeği + mihu ile STT hatalı hâlleri.
Test verisi: rol yapma ile kaydedilen gerçek telefon görüşmeleri, elle etiketlenir, eğitime girmez.

**Neden:** Şirket kayıtları paylaşmıyor; açıkta Türkçe çağrı merkezi kaydı yok. Gerçek çağrı verisi pilotta şirket
içinde, kalite ekibinin incelemeleriyle (`POST /api/reviews`) oluşur ve dışarı çıkmaz.

## K-006 · Demo ve gerçek analiz ayrı — 30.11.2026

**Karar:** Arayüz yüklenen dosya için her zaman gerçek API'yi çağırır; backend yoksa hata gösterir. Örnek sonuç
yalnızca "Örnek çağrıyla dene" ile ve "ÖRNEK" uyarısıyla gösterilir. Flag modeli yüklü değilse sonuçta açıkça yazar.

**Neden:** Gerçek analiz yapılmış gibi sahte sonuç göstermek yanıltıcı (teknik plan, madde 5).

## K-007 · Ses → metin bir kez; flag aşaması ayrı ve tekrarlanabilir — 01.12.2026

**Karar:** Analiz iki aşamadır: (1) ses → metin (kelime zamanlarıyla) veritabanına kaydedilir, (2) flag modeli bu
saklı metne uygulanır. `POST /api/calls/{id}/flagle` ve `POST /api/flagle` saklı metni şimdiki modelle yeniden
etiketler; ses tekrar metne çevrilmez. Her flag hangi model sürümüyle bulunduğunu taşır.

**Neden:** Flag modeli sık yeniden eğitilecek (BERTurk → küçük model → gerçek veriyle). Yeni model eski çağrılara
milisaniyede uygulanabilir ve iki modelin aynı çağrılardaki farkı (eklenen/kalkan flag) görülebilir.
**Sonra:** STT metnini elle düzeltme (gerçek çağrılar gelince; düzeltmeler STT hata verisi olur).

## K-008 Ölçüt: esnek eşleşme; çıkarım sonrası toparlama

**Karar:** Ana ölçüt esnek F1'dir (aynı tür + en az bir kelime örtüşmesi); en iyi model buna göre seçilir. Model
çıktısı `src/toparla.py` ile toparlanır: aynı türden öbekler arası ≤2 kelimeyse birleşir, tek kelimelik
ŞİKAYET/İPTAL dolgu kırıntıları ("bu", "zaten", "olsa") atılır, KÜFÜR'e dokunulmaz.

**Neden:** Verideki öbek sınırları tutarsız (LLM etiketi); katı F1 0,3–0,5 iken esnek 0,77–0,80 idi ve hataların
çoğu sınır farkıydı. Ürün için önemli olan flag'in hangi cümlede/saniyede olduğu. Toparlama yanlış alarmı 66→25,
uçtan uca İPTAL fazlalığını 13→9 (7 doğru) indirdi; yakalama düşmedi. Ayrıntı: `docs/olcumler.md`.
**Sonra:** Etiket sınır kuralını netleştirip veriyi yeniden etiketlemek; o zaman katı F1 de anlamlı olur.

## K-009 Etiket kuralı v2 ve flag-model-v2

**Karar:** ŞİKAYET/İPTAL öbeği cümleciktir; art arda aynı tür cümlecikler tek öbektir ve bu birleştirme LLM'e
bırakılmaz, `toparla.bitisikleri_birlestir` ile hem eğitim etiketlerine hem model çıktısına uygulanır.
Backend flag-model-v2 kullanır.
**Neden:** LLM bu kurala tutarlı uymadı (488+81 bitişik parça); kural kodda olunca eğitim ve çıkarım aynı
sınırı görür. v2: yanlış alarm 35→26, kaçırılan 52→27, cümle düzeyi %88. Ayrıntı: `docs/olcumler.md`.

## K-010 Mono kayıtta konuşmacı ayırma

**Karar:** Stereo kayıtta kanal = konuşmacı (K-003) değişmez. Mono kayıtta, modeller verilmişse sherpa-onnx
OfflineSpeakerDiarization (pyannote segmentation-3.0 + WeSpeaker ResNet34, 2 küme) ile bölütlenir; hangi
konuşmacının temsilci olduğu kalıp ifadelerden ("nasıl yardımcı olabilirim", "kaydınızı aldım"…) bulunur,
kanıt yoksa ilk konuşan temsilci sayılır. **Neden:** pyannote/torch gerektirmez, CPU'da ~0,1 RTF (57 sn ses 6 sn).
Konuşmacı sayısı sabit 2 değil, benzerlik eşiğiyle bulunur (DIARIZASYON_ESIK=0.2; örnek 4 kişilik kayıtta 4,
tek kişilik kesitte 1 buldu): tek kişilik kayıt zorla ikiye bölünüp müşteri sözü temsilciye gitmesin.
**Sınır:** üst üste konuşma ve aynı cinsiyetten benzer sesler hataya açık; rol bulma Türkçe kalıplara dayanır.

## K-011 Ses ölçümü metin hizalamasıyla; gerçek ses için rol yapma senaryoları

**Karar:** uctan_uca.py flag'leri saniye ile değil, doğru metin ile sistem metnini kelime kelime hizalayarak eşler
(Levenshtein). Doğru flag'in bir kelimesinin karşılığı sistemde aynı türdense "bulundu"; sistem flag'inin bir
kelimesi doğru cevapta aynı türdense "doğru". Ayrıca çağrı düzeyi (bu çağrıda bu tür var mı) raporlanır.
**Neden:** eski yöntem sıranın tamamının saniye aralığına bakıyordu (aynı sıradaki başka flag'i de doğru sayardı)
ve gerçek kayıtta saniye bilinmez. Hizalama STT hatasına ve zaman kaymasına dayanıklıdır, her kayıtta çalışır.
**Gerçek ses:** `rol_yapma.py` test kümesinden (eğitimde görülmemiş) senaryo + doğru cevap üretir; kayıt aynı
adla klasöre konur, aynı komutla ölçülür. Eski yöntem `--zamanla` ile duruyor.

## Kaynak: teknik plan

`telekom_cagri_analizi_teknik_plani.docx` (sohbetle hazırlanmış taslak, bağlayıcı değil). Alınanlar: API yapısı
(`/api/calls`, `/api/jobs`, `/api/reviews`, `/api/reports/summary`), model sürümü ve inceleme kayıtları, ölçütler
(sınıf başına precision/recall/F1, p50/p95). Farklı karar verilenler: Whisper yerine mihu (K-001), Celery yerine
Redis Streams (K-002), insan inceleme ekranının pilot öncesine alınması (K-005).

## K-012 Sistemde kendi modelimiz (lisans ve bağımsızlık)

Mentor isteği: flag modeli bizim olsun. BERTurk (MIT) yalnız kıyas ve damıtma öğretmeni; sistemde kendi ağırlıklarımız
(rastgele başlangıçtan ön eğitim + alan uyarlaması) çalışır. Etiketler Gemini'den, ek eğitim verisi BERTurk'ten damıtma —
raporda açıkça yazılır. Sisteme kendi-alan girdi: kendi modellerimiz arasında esnek ŞİKAYET ve cümle düzeyi en iyi,
yanlış alarm damıtmadan az. Açık: ŞİKAYET verisini büyütmek (Gemini ile çeşitli şikâyet diyalogları), ön eğitimde
bütün kelime maskeleme + daha zengin metin.

## K-013 Ses tanıma: Whisper varsayılan, telefon sesine ince ayar

Gerçek çağrılarda mihu metni çok bozuk (şive, YouTube'a yüklenmiş telefon kaydı, üst üste konuşma); flag modelinin
hatalarının bir kısmı buradan. `whisper_egit.py`: Whisper large-v3-turbo (MIT) + LoRA, Common Voice Türkçe (CC0,
gerçek insan sesi) her adımda `telefon_boz` ile bozularak (G.711 8 kHz, gürültü, kırpılma, uğultu, arka konuşma).
mihu çıktıları ses modeli eğitiminde KULLANILMAZ (mihu lisansı yasaklar); gerçek çağrılar yalnız yerel ölçümde.
`whisper_olc.py`: mihu / hazır Whisper / ince ayarlı Whisper aynı seslerde WER. 04.12.2026: hazır Whisper bile
gerçek çağrılarda mihu'dan belirgin iyi çıktı → backend varsayılanı `STT_MOTORU=whisper` (ince ayarlı model
`modeller/whisper-tel-ct2` varsa o, yoksa large-v3-turbo); mihu `STT_MOTORU=mihu` ile yedek. Artısı: mihu'nun ticari kullanım sınırı kalkar. Flag modeli yine kendi modelimiz.

## K-017 Beddua = KÜFÜR (09.12.2026)

"Allah belanı versin", "belasını versin", "Allah kahretsin" firmaya/temsilciye yöneldiğinde hakarettir; işaretlenmeli
(proje sahibi kararı). Etiket kuralı değişti (önce "beddua tek başına küfür değil"), kufur_sozluk'e eklendi; mevcut veri
`kufur_tamamla.py` ile güncellenir. Model (v4d+v4f) bunları zaten çoğunlukla KÜFÜR buluyordu.
