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

## K-018 … K-022 Etiket kuralları v4 (10.12.2026)

Yeni üretilmiş 30 test diyaloğunda (diyaloglar_test2, eğitimde hiç görülmedi) model belirgin düştü (ŞİKAYET esnek F1
0,69, İPTAL 0,74). Hata çözümlemesi (`karsilastir.py --hepsi --hatalar`): yanlış alarmların yaklaşık yarısında
model haklıydı (LLM etiketi eksik), kaçırmaların çoğu da kuralların belirsiz olduğu kalıplardı. Proje sahibi kararları:

- **K-018** Sorun bildiren açılış ("fatura konusunda bir sorunum var", "poliçemde bi sıkıntı var") → ŞİKAYET.
- **K-019** Koşullu iptal tehdidi ("bir daha böyle olursa başka yere geçerim") → İPTAL, koşul öbeğe dahil.
- **K-020** Hizmeti/ürünü kötüleme ("rezalet", "berbat", "iki paralık", "dandik") → ŞİKAYET; KÜFÜR yalnız kişiye/kuruma
  hakaret ve küfür ("beceriksizsiniz", "rezilsiniz", "salak"). Sözlükten "rezil" kökü çıkarıldı ("rezilsiniz" kaldı).
- **K-021** Dolaylı iade isteği ("o da iade edilmeli", "hemen geri ödeyin") → İADE.
- **K-022** Değişim talebi ("ürünün değiştirilmesini istiyorum") → İADE (çağrı merkezinde iade ve değişim aynı süreç).

Uygulama: `etiket_kurallari.md` v4, `prompts.py` (etiketleme), `sablon_veri.py` (kesin etiketli kalıp örnekleri:
1200 diyalog), `toparla.py` (tek kelimelik kırıntı: yalnız kendi başına flag olabilen kelimeler kalır),
`yeniden_etiketle.py` KURAL_SURUMU v4. Eğitim ve test verisi yeni kurallarla yeniden etiketlenir; v5 bunlarla eğitilir.

## K-023 Arka uç flag modeli v5+v4f (10.12.2026)

Altın test2'de (elle, v4 kuralları) v5+v4f, v4d+v4f'yi geçti: ŞİKAYET 0,77 → 0,82, KÜFÜR 0,93 → 1,00, kaçırılan
46 → 39, İPTAL/İADE eşit (docs/olcumler.md). `FLAG_MODEL_DIR=flag-model-kendi-v5+flag-model-kendi-v4f`.
Release `modeller-v1` v5'i içermez; nihai model seçilince `modeller-v2` yayınlanır.

## K-024 Arka uç flag modeli v6+v4f (10.12.2026)

v6+v4f, v5+v4f'yi altın test2'de (İPTAL 0,78 → 0,85, İADE 0,79 → 0,90, kaçırılan 39 → 30) ve seçimde kullanılmayan
Whisper testinde (İPTAL 0,75 → 0,83, İADE 0,78 → 0,85) geçti. `FLAG_MODEL_DIR=flag-model-kendi-v6+flag-model-kendi-v4f`.
Nihai ölçüm görülmemiş test3 ile yapılacak; modeller-v2 release'i bu modelle.

## K-025 Whisper ipucu (WHISPER_IPUCU) varsayılan kapalı kalır (10.12.2026)

İpucu listesi ("şikayet iptal iade fatura abonelik sipariş kargo poliçe hat modem internet") gerçek konuşmada
telefon WER'ini %45,4 → %40,8 indirdi, Common Voice'ta etkisi yok (%11,8 → %11,9 temiz, %47,2 → %46,9 telefon).
Ama söylenmemiş ipucu kelimesi yazdırdı: ipuçsuz 140 seste 0, ipuçlu 9 (8'i gürültülü telefon sesinde, bir seste 4).
Çağrı da gürültülü telefon sesidir; uydurulan "iptal/şikayet/iade" doğrudan yanlış flag olur. Bu yüzden kapalı.
Açılacaksa flag kelimeleri listeden çıkarılıp yeniden ölçülmeli.

## K-026 Küfür listesi çalışan sistemde güvenlik ağı olarak açık (11.12.2026)

Önceden sözlük yalnız eğitim verisini denetliyordu ("kelimeye bağlı kural istemiyoruz"). Gerçek kullanımda modelin
kaçırdığı açık küfür (özellikle temsilcinin ettiği, eğitimde az görülen) kabul edilemez; bu yüzden `KUFUR_SOZLUK=1`:
model bir kelimeye hiçbir etiket vermediyse ve kelime listede ise KÜFÜR eklenir (müşteri + temsilci). Modelin verdiği
etiket asla değişmez ya da silinmez; sözlükten gelen flag `model_surumu="sozluk"`, arayüzde "· liste" işaretli.
Ek kelimeler `backend/kufur_listesi.txt`. Günlük anlamı olan kelimeler ("mal", "ana") listeye girmez (yanlış alarm).

## K-027 Flag alt kategorisi (konu) kural tabanlı ilk sürüm (11.12.2026)

ŞİKAYET (ürün/hizmet/personel/fiyat/gecikme/kalite), İPTAL (abonelik/sipariş/üyelik/hizmet), İADE (ücret iadesi/ürün
iadesi/geri ödeme). Etiketli alt kategori verisi olmadığı için model değil kök kelime kuralı (`flagapi/altkategori.py`):
flag'in sözü → aynı sıra → önceki sıra, en çok kökü geçen kategori. Arayüzde "Konu" olarak, açıkça ilk sürüm diye
gösterilir; flag türü kararı modelindir. Gerçek kayıtlar incelendikçe konu etiketi de toplanıp model eğitilmeli.

## K-028 Mono kayıtta temsilci sesini tanıma (11.12.2026)

Stereo kayıtta rol kanaldan kesindir; zor olan mono. Temsilciler sabit kişiler olduğu için rol TAHMİN yerine TANIMA
ile bulunabilir: `TEMSILCI_SESLERI` klasöründeki örneklerin konuşmacı gömmesi (konuşmacı ayırmadaki WeSpeaker modeli)
her kümenin gömmesiyle karşılaştırılır; eşiği (0,5) geçen küme TEMSİLCİ, diğerleri MÜŞTERİ. Tanıma varsa kalıp, rol
modeli ve metin modeli rolü değiştirmez (anons satırları yine kalıptan SISTEM). Her küme eşiği geçiyorsa ve fark
<0,1 ise ayırt edilemez sayılır, eski yol çalışır. Tanınan temsilcinin adı `ek_bilgi.temsilci`'ye yazılır (temsilci
bazında rapor). Ses örneği biyometrik veri: rıza ve şirket onayı şart, repoya girmez. Gerçek kayıtta ölçülmeli:
`konusmaci_olc.py --temsilci-sesleri`.

## K-029 Arayüzden kelime listesi ve özel flag türü (11.12.2026)

Mentor sorusu: şirket kelime listesi verip flagleme yapabilmeli mi? Evet, ama modelin YERİNE değil ÜSTÜNE bir katman
olarak (`backend/flagapi/listeler/`; tablolar `flag_turleri`, `liste_ifadeleri`). "Aranacak" ifade yalnız modelin
etiketsiz bıraktığı kelimelere flag ekler (modelin kararı değişmez; küfür sözlüğüyle aynı ilke, K-026); "hariç" ifade
o türdeki flag'i kaldırır (modelden gelse de), çünkü şirketin ürün adı gibi yanlış alarmlar ancak böyle kapanır.
Özel türler yalnız listeyle bulunur; konuşmacı kuralı türle birlikte tanımlanır (müşteri / temsilci / ikisi).
Liste her analizde veritabanından okunur: yeniden başlatma yok, Redis'li çok işçide de aynı. Eşleşme Türkçe ekler
için ≥4 harfli kelimede önek, kısa kelimede tam (ör. "var" "varsayalım"ı yakalamasın). Eski çağrılara uygulama
yalnız incelenmemiş çağrılarda (incelenmiş çağrıya toplu işlem dokunmaz). Sınır: liste yalnız yazılan söyleyişi bulur;
farklı söyleyişler için, listeden gelip onaylanan cümleler eğitim verisine dönüp model eğitilir.

## K-030 Ses tanıma whisper-tel2 (14.12.2026)

`whisper-tel` üstüne gerçek konuşmayla (YODAS, ölçüm setindeki 9 video dışlanarak) ikinci tur ince ayar yapıldı.
Aynı ölçüm koşullarında (beam 5) WER sonuçları: CV temiz %11,8 → %13,3 · CV telefon %47,1 → %45,8 · gerçek temiz
%39,0 → %33,7 · gerçek telefon %44,0 → %36,3 (`docs/olcumler.md`). Gerekçe: çağrılar okunmuş cümle değil doğal
konuşmadır; gerçek konuşma ölçümü belirleyicidir ve karar kuralı (gerçek konuşmada belirgin düşüş, okunmuş cümlede
en çok 2 puan kötüleşme) sağlanmıştır. Varsayılan model `whisper-tel2-ct2` (Release `modeller-v3`); yoksa
`whisper-tel-ct2`'ye, o da yoksa `large-v3-turbo`'ya düşer.

## K-031 GLiNER2.5-Decide-TR: ana türlerde hayır, özel türlerde "anlamdan bul" (15.12.2026)

Hazır karar modeli `sevket09/GLiNER2.5-Decide-TR` (Apache-2.0, 0,3B, mDeBERTa) doğrulama setinde (683 müşteri cümlesi,
test3 kullanılmadan) bizim modelle cümle düzeyinde kıyaslandı (`docs/gliner_deneme.md`). Ana dört türde bizim model
her türde daha iyi (ortalama F1 ~0,88'e karşı ~0,64; küfürde yanlış alarm 1'e karşı 81): ana türler bizim modelde kalır.
Kelime listesinde olmayan "başka firmaya geçme" söyleyişlerinde ise liste 0/30, GLiNER (tek soru + "hiçbiri") 26–30/30
yakaladı, ilgisiz 30 cümlede 3–4 yanlış alarm. Karar: GLiNER yalnız **tanımı yazılmış özel türler** için, yalnız
müşteri cümlelerinde, ayrı bir "anlam" kaynağı olarak eklenecek (Aşama 3); bulduğu flag kelime listesi ve modelden
ayrı gösterilir ve eşiğin altında kalanlar incelemeye düşer. Eşik, doğrulama setinin gerçek cümlelerindeki yanlış
alarm oranına göre seçilir. Ayrı evet/hayır sorusu biçimi bu iş için zayıf (6–11/30) ve iki kat yavaş: kullanılmaz.
Uygulama (15.12.2026): `backend/flagapi/anlam.py`; tür tablosunda `tanim` alanı; `ANLAM_MODELI` boşsa ya da gliner2
kurulu değilse kapalı (Docker imajı `ANLAM=1` ile kurulursa torch + gliner2 eklenir, ~1 GB). Flag, cümlenin etiketsiz
en uzun bölümüne konur (diğer türlerin flag'ine dokunmaz), kaynağı `anlam`, güveni modelin olasılığıdır; varsayılan
eşik 0,7 (`ANLAM_ESIK`; sonra 0,9, aşağıya bakın).
Eşik ve karar yöntemi (15.12.2026): ilk denemede (her tür kendi olasılığıyla, eşik 0,7) yerel veritabanındaki 256
çağrının 130'unda "rakip firma" alarmı çıktı (290 flag; liste 4). Doğrulamanın 683 gerçek müşteri cümlesinde ölçüldü
(`docs/gliner_rakip.md`): "hiçbiri"yle yarıştırma (model sayfasının önerisi) aynı yakalamada daha çok alarm verdi
(model "hiçbiri"ye düşük olasılık veriyor). Seçilen: `ayri`, eşik **0,9** → yapay gitme 20/30, ilgisiz 1/30, gerçek
cümlede %5,1 alarm (0,7'de %12,9). Gerçek cümlelerdeki alarmların bir kısmı doğru olabilir (iptal çağrılarında
"başka operatöre geçeceğim" sık); kesinlik arayüzde elle bakılarak ölçülmeli. Sınır: hazır modelle bu iş kesin değil;
anlam flag'leri "kontrol edin" diye gösterilir, onaylananlar zamanla eğitim verisine döner.
İpucu kelimeleri (15.12.2026): eşik 0,9'da yerelde 60 çağrıda 83 anlam flag'i kaldı; elle bakılan 46'sının yalnız 8'i
açıkça doğruydu (2'si kısmen). Yanlışlar öfkeli ya da kısa müşteri cümleleri ("hadi ya", "yok istemiyorum"); doğruların
hepsinde "başka / firma / şirket / geç-" gibi bir kelime vardı. Türe isteğe bağlı **ipucu kelimeleri** eklendi: doluysa
anlam flag'i yalnız ipucu geçen cümlede konur (model yalnız o cümlelerde çalışır: ayrıca hızlanır). Kademeli
özelleştirme: 1) kelime listesi, 2) ipucu + anlam (eğitimsiz, her firma kendi türünü tanımlar), 3) yeterli onaylı
örnek birikince firmaya özel eğitim (ayrı makinede).

## K-032 whisper-tel3 (ISSAI eklenmiş) benimsenmedi, whisper-tel2 kalır (16.12.2026)

ISSAI Turkish Speech Corpus'tan 60 saat okunmuş gerçek ses eklenerek whisper-tel2'den devam eğitildi (whisper-tel3).
Okunmuş cümlede iyileşti (CV temiz −1,2, CV telefon −2,0 puan) ama asıl hedef olan gerçek gündelik konuşmada değişmedi
(temiz −0,2, telefon +1,2) ve bağımsız MediaSpeech'te aynı kaldı (%15,4). K-030'daki kural gerçek konuşmada belirgin
iyileşme ister: sağlanmadı, sistemde whisper-tel2 kalır. Sonuç: okunmuş konuşma verisi eklemek gündelik çağrı
konuşmasına yetmiyor; ilerleme için doğal, kendiliğinden konuşma (YODAS gibi) ya da izinli gerçek çağrı verisi gerekir.
Kod (`--issai-saat`) ileride başka veriyle denemek için kalır; whisper-tel3 dosyaları yalnız yerelde.
Elle kontrol (16.12.2026, eşik 0,9 + ipucu + yalnız müşteri, cümlenin tamamına bakılarak): 46 anlam flag'inin
**41'i doğru** (%89), 5'i yanlış. Doğruların hepsi yapay test çağrılarındaki açık "başka firmaya/bankaya/operatöre
geçeceğim" cümleleri; 5 yanlışın 4'ü gerçek YouTube çağrılarında ses tanıma hatalı ya da "diğer operatörler",
"başka arkadaşınıza devredersiniz" gibi gitme niyeti olmayan cümleler (gerçek çağrıda 4/4 yanlış: veri az, dikkat).
Önceki "46'nın 8'i" sayımı yanlıştı: flag metni cümlenin yalnız bir parçasıydı (ipucu kısmı başka bir türle, çoğu
zaman İPTAL ile flag'liydi). Bu yüzden Flag Arama'ya cümlenin tamamı (`cumle`) eklendi. Ayar olduğu gibi kalır;
anlam flag'leri "kontrol edin" diye gösterilir.
İpucu grupları ve yerleşim (16.12.2026): 5 yanlışın hepsinde ipucunun yalnız bir yarısı vardı ("diğer operatörler",
"geçmesi lazım", "farklı bir departman"); doğruların hepsinde iki yarısı ("başka … geçeceğim"). İpucu "+" ile gruplara
ayrıldı: her gruptan en az biri gerekli (önerilen: "başka, rakip, rakib, diğer, öbür, öteki, farklı + geç, git, gid,
taşı, ayrıl, vazgeç, çalış"); elle bakılan 46 cümlede 5 yanlışın 5'i elenir, doğruların hepsi kalır. Flag artık ipucu
kelimelerinin geçtiği bölüme konur; orada modelin başka bir flag'i (çoğu zaman İPTAL) varsa o flag kalan kısmıyla
sürer ("başka firmaya geçeceğim" → rakip, "iptal edin" → iptal). Başka flag tamamen o bölümün içindeyse (tür
kaybolurdu) eski davranış: yanındaki etiketsiz bölüm.
Kendi kendine ayar (16.12.2026): yeni bir özel türün ayarı (tanım, ipucu, eşik) bir geliştirici olmadan yapılabilsin diye
arayüze **İpucu öner**, **Önizle** ve türe özel **eşik** eklendi. Önizleme kaydetmeden son çağrılarda modeli çalıştırır
(yalnız ipucuna uyan cümlelerde, en çok 300 cümle), bulunacak cümleleri tamamıyla ve eşik dağılımını gösterir. Bugün
"rakip firma" için CSV indirip elle yaptığımız 4–5 turluk ayar döngüsü böylece arayüzde birkaç dakikalık iş olur.

## K-033 Modüler API, ağır işler kuyrukta, iki aşamalı işçi (16.12.2026)

Darboğaz incelemesinde üç sorun bulundu: (1) "Listeleri uygula", "Yeniden flag'le" (toplu dahil) ve "Önizle" API
sürecinin içinde, tek iş parçacığıyla çalışıyordu; bunun için API Redis modunda da flag modelini ve GLiNER'i belleğe
yüklüyordu, ilerleme bellekteydi (yeniden başlatmada kaybolur, ikinci API kopyası göremez). (2) `api.py` tek dosyada
1.100 satır, 37 uç. (3) İşçi her çağrıyı baştan sona işliyordu: ses → metin birkaç dakika, flag birkaç saniye sürdüğü
hâlde ikisi ayrı ölçeklenemiyordu; uzun bir ses kuyruğu arayüz görevlerini de bekletiyordu.

Karar:
- **Görevler** (`gorevler.py`, `gorevler` tablosu): yeniden_flagle, hepsini_flagle, liste_uygula, anlam_onizle. API
  yalnız kayıt açar ve kuyruğa koyar; işçi yürütür ve ilerlemeyi veritabanına yazar. Kısa görevlerde API sonucu
  20–25 sn bekleyip aynı istekte döner (arayüz değişmeden çalışır); uzarsa 202 + görev kimliği, arayüz
  `GET /api/gorevler/{id}` ile izler. Görev yeniden teslim edilirse baştan çalışır (hepsi tekrarlanabilir işler).
- **İki aşama**: ses işçisi metni (maskelenmiş) kaydeder ve flag aşamasını ayrı akışa koyar ("f:<iş>",
  `flag:hafif`); hafif işçi flag'ler. Ses aşaması bitmiş ama flag mesajı kaybolmuşsa iş yeniden teslim edildiğinde
  ses yeniden çevrilmez (`flag_sirada` durumu). Ses işçisi flag modelini, hafif işçi ses/konuşmacı modellerini yüklemez.
  Docker'da `isci` (stt) ve `isci-hafif` ayrı servis, ayrı ölçeklenir. Redis'siz yerel modda aynı akış iş
  parçacıklarında çalışır (hafif işler sıranın önüne geçer).
- **Uçlar alanlara bölündü** (`rotalar/`: cagrilar, arama, listeler, veri, sistem; ortak durum `Baglam`, istek
  gövdeleri `semalar.py`). `api.py` yalnız uygulamayı kurar (ayarlar, kuyruk, kimlik/yetki/sınır ara katmanı). Uç
  adresleri ve cevapları değişmedi; 122 eski test değişmeden geçti (bir testte yalnız işleyiciye erişim yolu), 8 yeni
  test (iki aşama, görevler, yeniden başlatmada kurtarma, Redis'te ayrı akış ve işçiler).
Ölçüm: `src/yuk_testi.py --arayuz` yük sırasında arayüz uçlarının cevap süresini verir; hedef, ses kuyruğu doluyken
çağrı listesi / Flag Arama / yeniden flag'lemenin hızlı kalması.

## K-034 Flag modeli v7+v4f (v6 eşikleriyle); olumsuzluk filtresi (16.12.2026)

Olumsuzluk testi (src/olumsuzluk_olc.py, yapay cümleler) v6+v4f'nin olumsuz cümlelerin ~%36'sına yanlış flag
koyduğunu gösterdi ("iptal etmek istemiyorum", "şikayetim yok"). Şablon v7 (sablon_veri.py --surum 7: geniş olumsuz
kalıplar O, koşullu şikâyet/iade, kısa iade talepleri) ile v7 eğitildi. esik_ayarla'nın seçtiği eşiklerle test2'de
geriledi (İADE eşiği −3,0); eşiksiz karşılaştırmada v6 ile başa baştı. v6'nın eşikleriyle (ŞİK +1,0 · İPT +1,25 ·
KÜF −1,0 · İADE +0,25):

| | v6+v4f* | **v7+v4f*** |
|---|---|---|
| Altın test2: ŞİK / İPT / KÜF / İADE | 0,82 / 0,85 / 1,00 / 0,90 | 0,84 / 0,87 / 0,92 / 0,90 |
| test2 cümle / kaçırılan / yanlış alarm | %77 / 30 / 17 | **%80 / 26** / 19 |
| Whisper testi (bağımsız, 648): ŞİK / İPT / KÜF / İADE | 0,76 / 0,83 / 0,77 / 0,85 | 0,75 / 0,85 / 0,78 / 0,89 |
| Whisper cümle / kaçırılan / yanlış alarm | %76 / 121 / 78 | %75 / **109** / 91 |
| Olumsuzluk set 2: koşullu tehdit bulunan | 11/18 | **15/18** |
| Olumsuzluk set 2: olumsuz cümleye yanlış flag | 13/30 | 13/30 |

Karar: v7+v4f (bağımsız testte başa baş, test2 ve koşullu tehditlerde daha iyi). Olumsuz cümle sorunu modelle
çözülmedi: eşik düşükken olumsuzlarda temiz ama kaçırma artıyor, yüksekken tersi. Bu yüzden ayrı bir **kural filtresi**
(src/olumsuzluk.py, `OLUMSUZLUK_FILTRESI`) eklendi: yalnız müşterinin kendi niyetini olumsuzlayan İPTAL/İADE
("istemiyorum, düşünmüyorum, -mayacağım, gerek yok, talebim yok, ... değilim") ve açık "sorun yok" kalıbındaki
ŞİKAYET; "çalışmıyor, gelmedi, iade edilmedi, neden iptal etmediniz" gibi olumsuz biçimli gerçek flag'lere dokunmaz.
Karar seti set 3 (54 cümle) filtre yazılmadan önce yazıldı (ama aynı kişi tarafından: tam kör değil; asıl kör ölçü
gerçek çağrılardaki ✓/✗ kararlarıdır).
İlk sürüm test2'de 7 gerçek İPTAL'i sildi ("bir daha almam", "hizmetinizi istemiyorum", "kalmayacağım", "ödeme
çekmeyin": devam etmeyi olumsuzlamak iptal niyetidir). Düzeltme: olumsuzluk iptal/iade eyleminin kendisine bağlı olmalı
(test2 doğru etiketlerinde silinen gerçek flag 7 → 0; düzeltme test2'ye bakılarak yapıldı). Ölçüm (v7+v4f, filtresiz →
filtreli):

| | filtresiz | filtreli |
|---|---|---|
| Yapay olumsuz cümlelere yanlış flag (set 1+2+3, 85 cümle) | 44 | **6** |
| Yapay koşullu tehdit / kontrol / olumsuz biçimli gerçek flag | değişmedi | değişmedi |
| test2: İPT F1 · cümle · yanlış alarm · kaçırılan | 0,87 · %80 · 19 · 26 | **0,89 · %81 · 17** · 26 |
| Whisper testi (bağımsız): İPT F1 · kaçırılan · yanlış alarm | 0,85 · 109 · 91 | 0,84 · 110 · 91 |

Bağımsız testte bedel 1 kaçırılan İPTAL (648 cümlede; o testte olumsuz cümle az olduğu için kazanç görünmüyor);
olumsuz cümlelerde yanlış flag ~7 kat azalıyor. Karar: varsayılan **açık** (`OLUMSUZLUK_FILTRESI=1`; 0 kapatır).
Filtrenin kaldırdığı model etiketi kelimede `olumsuz_filtre` alanında kalır (hata analizi). Gerçek çağrılarda
✓/✗ biriktikçe yeniden bakılacak.
Dağıtım: v7 `modeller-v4` Release'inde (`python src/modelleri_paketle.py --yalniz flag-model-kendi-v7 --etiket
modeller-v4`); v7 klasöründeki toplu_esikler.json v6'nın eşiklerini taşır (seçilen eşikler toplu_esikler_secilen.json).
İncelenecekler sınırı: güven ölçümüne göre `DUSUK_GUVEN` 0,5 → 0,7 (olcumler.md).

## K-035 Küfür sözlüğü kelime listesine taşındı (17.12.2026)

Küfür sözlüğü (K-026) ayrı bir katmandı ama yaptığı iş kelime listesinin "aranacaklar" işiyle aynıydı: modelin
etiketsiz bıraktığı yerde listedeki kelime geçerse KÜFÜR ekle. İki ayrı mekanizma vardı ve sözlük kodun içindeydi:
firma göremiyor, silemiyor, çoğaltamıyordu. Artık yerleşik kökler göç 0002 ile KÜFÜR türünün kelime listesine
`ekleyen="sistem"` olarak eklenir; eşleşme kuralı neredeyse aynıdır (4+ harfli kelime ekli hâliyle de eşleşir; sözlükte
5+ idi), "orospu çocuğu" ayrı ifade olarak eklendi. Davranış değişmez (müşteri + temsilci, modelin etiketi değişmez,
hariç listesi kaldırır). Flag kaynağı "liste" olur; eski "sozluk" kayıtları aramada "Kelime listesi" altında görünür.
`KUFUR_SOZLUK=0` ile kurulmuş sistemde göç kelime eklemez. `kufur_listesi.txt` varsa açılışta listeye aktarılır.
Katman sayısı 5 → 4: model → olumsuzluk filtresi → kelime listeleri → anlamdan bul. `src/kufur_sozluk.py` eğitim
verisi araçları (kufur_tamamla, gercek_etiketle) için kalır. Sözlüğün katkısı `karsilastir.py --kufur-sozluk ikisi`
ile ölçülür (yalnız müşteri cümleleri; test verisinin KÜFÜR etiketleri kısmen aynı sözlükle tamamlandığı için kazanç
biraz şişkin çıkar).

## K-036 Canlı ayarlar arayüzden (17.12.2026)

Eşikler ve filtreler önceden yalnız ortam değişkeniydi: değiştirmek için sunucuya girip yeniden başlatmak gerekiyordu.
Artık güvenle canlı değişebilen beş ayar (DUSUK_GUVEN, STT_DUSUK_GUVEN, OLUMSUZLUK_FILTRESI, ANLAM_ESIK, SES_SAKLA)
Sistem sayfasından değişir (`flagapi/canli_ayar.py`, tablo `sistem_ayarlari`, göç 0003). Öncelik: veritabanı > ortam
değişkeni > varsayılan; "varsayılana dön" kaydı siler. İşçiler en çok 10 sn'de bir okur, yeniden başlatma gerekmez.
Hepsi önce doğrulanır, biri hatalıysa hiçbiri kaydedilmez; değiştirme yalnız yönetici (audit log'a düşer). Model
yolları, veritabanı, kuyruk, kimlik ve maskeleme (KVKK) canlı değişmez: arayüzde salt okunur gösterilir. Aynı sayfada
sistem denetimi (`/api/kontrol`) ve ayar taşıma (Kelime Listeleri'nden taşındı) var.

## K-037 Bekleyen iade/iptal: talep IADE/IPTAL, sitem ŞİKAYET (17.12.2026)

Önceki kural "iadenin yapılmadığına sitem → ŞİKAYET" idi; model buna uyuyordu ama "İade" aramasında gecikmiş iadeler
görünmüyordu (olumsuzluk set 3: "iade talebime hala dönüş yapılmadı" → yalnız ŞİKAYET). Proje sahibi kararı (b):
talep IADE/IPTAL, sitem ŞİKAYET. Talep isim öbeğiyse ("iade talebim", "iadem", "iptal başvurum") ya da ayrı
cümlecikse ("iptal etmenizi istemiştim") ayrı öbek; talep fiildeyse ("param hala iade edilmedi", "neden hala iptal
etmediniz") cümleciğin tamamı IADE/IPTAL. Tamamlanmış iade/iptal flag değil. Uygulama: `prompts.py` kuralı,
`sablon_veri.py --surum 8` (ayrıca kibar istek kipi, "iade" kelimesi geçmeyen iade, kısa durum şikâyeti, özneli
koşullu şikâyet: olumsuzluk setlerinde kaçırılanlar), eski eğitim verisi için `kural_v8_duzelt.py` (kelimeyle,
kaba; iade/iptal kuralı ya da ücreti şikâyeti ŞİKAYET kalır). Ölçüm için set 4 (`olumsuzluk_olc.py --set 4`)
şablondan önce ve farklı kelimelerle yazıldı. Değerlendirme setlerinin altın etiketleri eski kurala göre; v8 hem
eski hem dönüştürülmüş (`_v8`) altınla ölçülür, test3'e dokunulmaz.


## K-038 Çalışan flag modeli v8b+v8c, v7 eşikleriyle (17.12.2026)

v8b ve v8c (K-037 kuralıyla, düzeltilmiş dönüştürücü + şablon v8, iki tohum) topluluk olarak v7+v4f'nin yerini
aldı. Doğrulamada seçilen eşiklerle (İPTAL 0.0, İADE 0.0) İPTAL/İADE gerilemişti; v7'nin eşikleriyle (ŞİK 1.0,
İPT 1.25, KÜF −1.0, İAD 0.25) her sette cümle düzeyi eşit ya da daha iyi: test2 %81 → %83 (yanlış alarm 17 → 12),
model test bölümü %82 = %82 (108 → 103), Whisper (yodas hariç) %77 → %79; bekleyen iade/iptal 22'de 1 → 17.
Bedeli Whisper İPTAL 0.84 → 0.81, İADE 0.89 → 0.83 ve set 2 koşullu iptalde 6/6 → 4/6 (ayrıntı `olcumler.md`).
Eşikler `flag-model-kendi-v8b/toplu_esikler.json` içinde; doğrulamada seçilenler kullanıcı makinesinde
`toplu_esikler_secilen.json` yedeğinde. Modeller `modeller-v5` Release'inde; v7 ve v4f geri dönüş için
`--yalniz` ile indirilebilir (`FLAG_MODEL_DIR=flag-model-kendi-v7+flag-model-kendi-v4f`). Açık kalanlar: kibar/dolaylı
istek ("paketimden çıkmak istiyorum"), "defolu parçayı" → KÜFÜR.

## K-039 Küfür listesinde esnek eşleşme (17.12.2026): kodda, varsayılan kapalı

Whisper testinde KÜFÜR F1 0.78–0.80; kaçırılanların bir kısmı ses tanımanın bir harfini bozduğu küfür ("sktir",
"siktiğ", "oruspu"), liste tam eşleşme aradığı için yakalanmıyordu. KÜFÜR listesine esnek eşleşme eklendi
(`listeler.esnek_eslesir`, canlı ayar `kufur_esnek`, ortam `KUFUR_ESNEK`). Yanlış alarmı sınırlayan kurallar: yalnız
5+ harfli tek kelimelik ifadeler; ilk harf aynı; tek harf değişimi ya da yan yana iki harfin yer değiştirmesi (kalanı
ek sayılır), harf düşmesi/eklenmesi yalnız eksiz kelimede; kalıbın yarım hâli ("sıktı" → "siktir") eşleşmez; kelime
flag modelinin sözlüğündeki olağan bir kelimeyle (4+ harf; "iptal" → "aptal", "şekerim" → "sikerim") başlıyorsa
eşleşmez; hariç ifadeler yine geçerli. Önce tam eşleşme denenir. Varsayılan kapalı. Ölçüm (`karsilastir.py --kufur-liste ikisi`, 4 set): esnek eşleşme hiç kelime eklemedi
(kazanç da yanlış alarm da 0); test setlerinde kaçan küfürler tek harf bozulması değil. Kapalı kalır, gerçek çağrıda
ihtiyaç görülürse açılır.

## K-040 Çalışan flag modeli: dörtlü topluluk v8b+v8c+v8d+v8e (18.12.2026)

v8d+v8e (şablon v9) tek başına bekleyen iade/iptali ve test2'yi kaybetti; v8b+v8c ile dörtlü ortalama ise dört
gerçekçi sette de en iyisi: test2 %83 → %85 (yanlış alarm 12 → 9), model test bölümü %82 → %83 (103 → 96), Whisper
%76 → %78 (92 → 81). Olumsuzluk: kibar istek 3 → 6/6, koşullu iptal/iade 8 → 11/12; bekleyen iade/iptal 17 → 14/22
(geri kalan tek nokta). Eşikler K-038 ile aynı, `flag-model-kendi-v8b/toplu_esikler.json` içinde dörtlü anahtar.
İşlemci süresi ~15 → ~30 ms/cümle. Geri dönüş: `FLAG_MODEL_DIR=flag-model-kendi-v8b+flag-model-kendi-v8c`.
Model seçimi test2/doğrulama/olumsuzluk setleriyle yapıldı; test3'e dokunulmadı.

## K-041 Ses tanımayı firmaya uydurma: metin düzeltme + firma içi Whisper ince ayarı (18.12.2026)

Gürültülü telefon sesinde kelime hatası ~%44; gürültü azaltma (noisereduce, DeepFilterNet) işe yaramadı, ses verisi
toplanamıyor. Tek kalıcı yol firmanın kendi sesi: arayüzde konuşma sırasının metni ✎ ile düzeltilir
(`POST /api/calls/{id}/metin`, göç 0007 `siralar.duzeltme`; metin maskelenir; kelime sayısı aynıysa kelimeler ve
flag'ler de güncellenir). `src/whisper_firma_veri.py` düzeltilmiş sıraların sesini (konuşanın kanalı) ve metnini
dışa aktarır (maskeli sıralar alınmaz; çağrıların %15'i önce/sonra ölçümüne ayrılır); `whisper_egit.py --yerel`
bu kesitleri bozmadan (zaten telefon sesi) CV ile karıştırarak ince ayar yapar. Hepsi firmanın sunucusunda; ses ve
metin dışarı çıkmaz, model ortak modele girmez. Karar kuralı: ayrılmış çağrılarda en az 2 puan WER düşüşü.
Adımlar: [pilot_kilavuzu.md](pilot_kilavuzu.md).

## K-042 Özel türlerde çelişen tür kuralı (18.12.2026)

Anlamdan bul alaycı teşekkürü bazen gerçek sanıyor (15'te 3); bu cümlelerin çoğunda model ayrıca ŞİKAYET buluyor.
Özel türe "çelişen türler" eklendi (göç 0006, arayüzde tür ayarı): aynı konuşma sırasında bunlardan birinin görünür
flag'i varsa özel türün flag'i kalkar (hata analizi için kelimede `celiski` alanı kalır). Ölçüm `anlam_olc.py
--flag-model` ile; aynı ölçümde dörtlü modelin 40 övgüden 5'ini ŞİKAYET saydığı görüldü (kural bu cümlelerde
doğru teşekkürü de kaldırır) → şablon v10'a övgü örnekleri (O) eklendi.

## K-043 Çalışan flag modeli: altılı topluluk v8b+v8c+v8d+v8e+v8f+v8g (21.12.2026)

v8f/v8g (şablon v10 + ses tanıma hatası taklidi) dörtlüye eklendi. Altılı topluluk Whisper metninde (%78 → %80,
kaçırılan 106 → 96), model test bölümünde (%83 → %84, kaçırılan 83 → 74) ve dört setin toplamında (kaçırılan 279 →
251) en iyisi; test2'de dörtlünün 2 puan altında (%85 → %83). Koşullu şikâyet 13/17 → 16/17. Bedeli flag modelinin
işlemci süresi (~27 → ~39 ms/cümle; çağrı başına yarım saniyenin altında, ses tanımanın yanında önemsiz) ve 6 × 60 MB
bellek. Eşikler K-038 ile aynı (`flag-model-kendi-v8b/toplu_esikler.json`, altılı anahtar). Geri dönüş: dörtlü
anahtarla `FLAG_MODEL_DIR`. Teşekkür gibi özel türlerde çelişen tür kuralı (K-042) kesinliği 0.84 → 0.94'e çıkarıyor.

## K-039 güncellemesi: esnek küfür eşleşmesi varsayılan AÇIK (21.12.2026)

Altılı toplulukta "siz ne biçim şirketsiniz sktir gidin" ve "oruspu çocukları" model tarafından bulunmuyor (v8f+v8g
tek başına buluyor, dört eski modelle ortalamada kayboluyor). Esnek eşleşme ikisini de yakalıyor; 4 test setinde
yanlış alarm eklemedi ve "iptalimi", "şekerim", "sıktı", "pisikolog" gibi olağan kelimelerde eşleşmiyor. Varsayılan
açık yapıldı (`KUFUR_ESNEK=1`); Sistem sayfasından kapatılabilir.

## K-044 Yükleme güvenliği: tek analiz garantisi ve dosya doğrulaması (21.12.2026)

Gözden geçirmede iki P3 bulgu:
1. **Eşzamanlı aynı dosya → mükerrer analiz.** Önceki "aynı sha + aynı STT var mı" araması ile kayıt arasında
   veritabanı garantisi yoktu. Çağrıya `analiz_anahtari = sha256:STT modeli` eklendi (benzersiz kısıt, göç 0008).
   İkinci istek kısıta takılır (`IntegrityError`), kazanan kaydı `tekrar: true` ile döndürür; iş kuyruğa bir kez girer.
   Hata ile biten çağrıda anahtar boşaltılır, aynı dosya yeniden yüklenebilir. STT modeli değişince anahtar değişir,
   yeni analiz açılır (eski davranış korunur). Kuyruk tarafı zaten idempotent: işçi işin durumuna bakar, bitmiş işi
   yeniden yapmaz.
2. **Uzantıya güvenme.** `flagapi/ses_dogrula.py`: dosya imzası (RIFF/WAVE, fLaC, OggS, ID3/MPEG, ftyp, #!AMR,
   EBML, ASF) uzantıyla uyuşmalı (415); içerik soundfile ya da ffprobe (30 sn zaman aşımı) ile okunmalı ve ses akışı
   olmalı (422); örnekleme 8–192 kHz, kanal 1–8 (422); süre en fazla `MAX_SURE_DK` (varsayılan 120, 413).
   Ses çözme: ffmpeg `-t MAX_SURE_DK`, `-threads 1`, 600 sn zaman aşımı; soundfile da en fazla o kadar kare okur.
   Reddedilen dosya diske kalmaz, kuyruğa girmez.

## K-045 İşletim sağlamlaştırma: yeniden deneme beklemesi, log gizliliği, güvenlik taraması, kaynak ölçümü (21.12.2026)

Dış gözden geçirmedeki SaaS planından tek firmalı, kendi sunucusunda çalışan kuruluma uyan kod maddeleri alındı
(tenant, abonelik, tenant kotası, OIDC bu kuruluma uymuyor):
- **Yeniden deneme beklemesi** (`YENIDEN_BEKLEME_SN`, varsayılan 5): başarısız iş 5 → 10 → 20 sn … (en fazla 60) sonra
  yeniden denenir; önceden hemen deneniyordu, geçici hatada (veritabanı kilidi, bellek, ağ) aynı hatayı tekrar alırdı.
  Thread ve Redis kuyruğunda aynı. Redis'te bekleme sırasında kalp atışı sürer, mesaj başka işçiye geçmez.
- **Log gizliliği:** `tests/test_log_gizlilik.py` bir çağrıyı DEBUG düzeyinde işleyip transkript, arama ve metin
  düzeltme uçlarını çağırır; logda konuşma kelimesi, dosya adı ya da API anahtarı aranır (yok). Bulunan tek açık:
  uvicorn erişim logu adresin sorgu kısmını (`/api/ara?q=...`) yazıyordu; `SorguGizle` filtresi sorguyu atar.
- **CI güvenlik işi:** pip-audit (backend + eğitim), npm audit (yalnız üretim, yüksek ve üstü), gitleaks.
  21.12 yerel tarama: Python ve web bağımlılıklarında bilinen açık yok.
- **Kaynak ölçümü:** `yuk_testi.py --kaynak` (RAM, işlemci, bellek artışı) ve `--uzunluk DK` (1/5/15/30 dk çağrı).

## K-046 Kod yapısı: çalışan sistem araştırma betiklerinden ayrıldı (21.12.2026)

Tarama bulguları ve yapılanlar:
- **backend `src/`'ye bağımlıydı:** `flag.py` ve `isleme.py` `sys.path`'e `src/` ekleyip 8 modül alıyordu (bilou, tahmin,
  toparla, baglam, stt_bicimi, olumsuzluk, rol_modeli, konusmaci_metin); Docker imajı bu yüzden 68 betiğin hepsini
  taşıyordu. Bu 8 modül `backend/cekirdek/` paketine taşındı (göreli içe aktarmalar, `sys.path` hilesi yok). İmaj
  artık yalnız `flagapi` + `cekirdek` içerir. `src/` aynı adlı ince yönlendiriciler tutar (`sys.modules` ile gerçek
  modülü verir), 60+ betik ve testler değişmeden çalışır. `test_katmanlar.py`: flagapi/cekirdek `src/` modülü içe
  aktarmaz, cekirdek flagapi'ye bağımlı değildir, backend yalnız kendi klasörüyle açılır.
- **Rotalar:** 404 satırlık `cagrilar.py` ikiye bölündü: `cagrilar.py` (yükleme, liste, transkript, ses, silme, iş
  durumu) ve `duzeltmeler.py` (konuşmacı/rol, satır, metin, flag düzeltme, inceleme, yeniden flag'leme). Transkript
  oluşturma `Baglam.transkript`'e alındı (iki router da kullanır). Uç adresleri değişmedi.
- **Modüller arası "özel" fonksiyonlar** (`_kelimeleri_onar`, `_bilou`, `_span_tur`, `_aranir`) başka modüllerden
  çağrılıyordu; açık adlarla yeniden adlandırıldı (`kelimeleri_onar`, `bilou_etiketleri`, `span_turu`, `aranir`).
- **Web:** 800 satırlık `Analiz.tsx` ve 740 satırlık `KelimeListeleri.tsx` bileşen dosyalarına bölündü
  (`pages/analiz/`, `pages/kelime-listeleri/`). Davranış aynı; tip denetimi, testler ve derleme geçiyor, lint uyarı
  sayısı değişmedi.
- Değiştirilmeyen (bilinçli): `isleme.py` (640 satır) tek bir hattın aşamalarıdır, testleri sıkı; teslim öncesi
  bölmek risk/fayda açısından ertelendi. `Sonuc` bileşeni (540 satır) ortak durum paylaştığı için bölünmedi.

## K-047 PostgreSQL'e özgü iki hata ve PostgreSQL testleri (21.12.2026)

Docker temiz kurulum denemesi (PostgreSQL) iki hatayı ortaya çıkardı; ikisi de SQLite'ta görünmüyordu:
1. **model_surumu taşması (kritik):** altılı topluluğun sürüm adı 207 karakter, `cagrilar.model_surumu` ve
   `flagler.model_surumu` `String(128)`'di. PostgreSQL'de her çağrı "value too long" ile hata veriyordu. İki sütun
   `Text` yapıldı (göç 0009, mevcut veri korunur; PostgreSQL 16'da 0008 → 0009 denendi).
2. **Saat dilimi kayması:** sunucunun saat dilimi UTC değilse (ör. Europe/Istanbul) zamanlar TIMESTAMP sütununa yerel
   saat olarak yazılıyor, yaş hesapları (6 saatte bitmeyen görevin bırakılması, saklama süresi) 3 saat kayıyordu.
   PostgreSQL bağlantısında oturum saat dilimi UTC'ye sabitlendi.
Önlem: backend testleri `TEST_DB_URL` verilince gerçek PostgreSQL'de koşar (her testten önce şema sıfırlanır); CI'da
`postgres` işi PostgreSQL 16 + Europe/Istanbul saat dilimiyle 179 testi çalıştırır. Uzun sürüm adı için ayrı test var.
Ayrıca: `.gitignore` `data/firma*/` (firma içi Whisper verisi `data/firma_stt*` artık kesin dışarıda), pilot kılavuzu
ve README komutları Windows PowerShell'e göre düzeltildi.

## K-048 Sürüm 1.0: test3 son raporu, altılı kalır (21.12.2026)

test3 (kör, 177 cümle) altılı ile tek sefer ölçüldü: ŞİK 0,69 · İPT 0,83 · KÜF 0,93 · İADE 0,90, cümle düzeyi %73
(10.12 modeline göre her türde ilerleme). Aynı sette dörtlü biraz önde (ŞİK 0,71, İPT 0,86, kaçırılan 45 / 50).
Karar: altılı kalır. Gerekçe: kör test model seçiminde kullanılmaz (aksi hâlde "kör" olmaz ve rapor iyimser olur);
seçim setlerinin toplamında altılı öndeydi, fark iki yönde de küçük ve örnek sayısı az. Dörtlü modeller sürümde
kalır (`FLAG_MODEL_DIR` ile dönülebilir). Asıl karar gerçek çağrı ölçümüyle (pilot) verilecek.
Bilinen sınırlılıklar README'de tablo hâlinde.

## K-049 Docker: ayrıcalıksız çalışma ve HTTPS (21.12.2026)

- Backend imajı `flag` kullanıcısını (uid/gid 10001) içerir. Giriş betiği `docker/giris.sh` kök olarak başlar, yalnız
  yazılacak klasörlerin (`/veri/sesler`, `/veri/bilou`, `/gelen`) sahipliğini düzeltir ve uygulamayı `setpriv` ile
  10001 olarak çalıştırır (postgres imajının izlediği yol). Neden doğrudan `USER` değil: eski kurulumlarda kök sahipli
  `sesler` hacmi ve Linux'ta bağlanan klasörler yazılamaz olurdu; elle chown gerektirmeden geçiş için.
- HTTPS: `docker-compose.https.yml` + `docker/sablonlar/https.conf.template` (nginx 1.27 şablon mekanizması; HTTP →
  HTTPS 301, TLS 1.2/1.3, HSTS, nosniff, X-Frame-Options). Sertifika `sertifika/` klasöründen salt okunur bağlanır.
  Yapılandırma nginx ile denendi (yönlendirme 301, HTTPS 200, HSTS başlığı).
- `.gitattributes`: `*.sh`, nginx yapılandırmaları ve `docker/` LF; Windows'ta klonlanıp derlenen imajda betik CRLF
  yüzünden bozulmasın.
- Bilinçli olarak yapılmayan: nginx (web) imajı resmi imajın varsayılanıyla kalır (ana süreç kök, işçi süreçleri
  `nginx` kullanıcısı); ayrı migration işi (göçler açılışta veritabanı kilidiyle bir kez çalışıyor).

## K-050 Arayüz yenilemesi ve Ayarlar sayfası (21.12.2026)

- **Görsel dil:** renk yalnız bulgulara (flag türlerine) ait; arayüzün geri kalanı grafit ve çelik tonlarında, panel
  gölgeleri yerine ince çizgiler. Seçili/değişmiş/odak için flag renklerinden ayrı tek vurgu rengi (çelik mavisi).
  Yazı tipi IBM Plex Sans (Türkçe tam), `@fontsource` ile gömülü: internetsiz sunucuda da yüklenir. Açık ve koyu tema.
  Stiller `web/src/tema.css`'te (index.css'in üstüne).
- **Ses Analizi girişi:** çağrı listesi ana alan (arama + Flag'li / Flag'siz / türe göre süzgeç), yükleme sağda.
- **Çağrı ekranı:** transkript satırı = konuşmacı kenar çizgisi + tek bilgi satırı + metin (satır eylemleri üzerine
  gelince); flag kartının üzerine gelince metindeki işaret de vurgulanır; kısayollar J/K (flag gez), D (doğru, sonrakine
  geç), X (yanlış), boşluk (oynat/durdur).
- **Ayarlar sayfası (yeni sekme):** canlı ayarlar Sistem'den ayrıldı; bölümler (Flag'ler, Anlamdan bul, Ses tanıma,
  Kapasite, Yükleme, Veri saklama, Ayar dosyası), solda bölüm menüsü, kaydedilmemiş değişiklik çubuğu (Ctrl+S / Esc).
  Yeni canlı ayarlar (sayı türü, birimli): **en uzun çağrı** (5–240 dk), **ses saklama süresi** (1–3650 gün),
  **metin ve flag saklama süresi** (7–3650 gün). Saklama temizliği her çalışmada güncel ayarı okur; zamanlayıcı artık
  her zaman başlar (süre sonradan açılabilsin). Sistem sayfasında durum denetimi ve kurulum (salt okunur) ayarları kaldı.
- Ekran görüntüleriyle denetlendi (sentetik çağrılar, açık/koyu tema); işlev değişmedi, testler geçiyor.

## K-051 Olay: 0008 göçü SQLite'ta bağlı satırları sildi; düzeltme, koruma ve kurtarma (21.12.2026)

**Ne oldu:** 0008'in (K-044) ilk hâli `op.batch_alter_table("cagrilar")` ile benzersiz kısıt ekliyordu. SQLite'ta bu,
tabloyu yeniden kurmak (yeni tablo → kopyala → eskisini DROP → ad değiştir) demektir. Uygulama SQLite'ı
`PRAGMA foreign_keys=ON` ile açtığı için eski `cagrilar`'ın DROP edilmesi `ON DELETE CASCADE` ile bütün `siralar`,
`flagler`, `incelemeler` ve `isler` satırlarını sildi. Çağrı kayıtları kaldı, içleri boşaldı. Yerel SQLite kurulumu
etkilendi; PostgreSQL (Docker) etkilenmedi (orada ALTER TABLE ile yapılır, tablo yeniden kurulmaz). Testler bunu
yakalamadı: göç testleri boş veritabanıyla çalışıyordu.

**Düzeltme:**
- 0008: tablo yeniden kurulmaz; `ADD COLUMN` + ayrı benzersiz index (`uq_cagrilar_analiz_anahtari`; model de aynı
  indexi tanımlar). 0009: SQLite'ta atlanır (metin uzunluğu uygulanmaz).
- `goc_uygula`: SQLite'ta göç süresince `foreign_keys=OFF`, sonra `foreign_key_check` ve tekrar ON.
- **Her göçten önce kendiliğinden yedek** (SQLite yedek API'si, WAL dahil): `<veritabanı klasörü>/yedek/goc_oncesi_*.db`.
- `test_goc_veri_korunur.py`: her eski sürümden, içinde veri olan (yabancı anahtarları açık) veritabanını güncele taşır,
  satır sayısının aynı kaldığını ve yedeğin alındığını denetler. Eski kodla çalıştırıldığında kaybı yakalıyor.

**Kurtarma:** `src/vt_kurtar.py` (kopyadan çalışır, kaynağa yazmaz, yalnız sayı yazar). SQLite silinen sayfaları hemen
yok etmez: (1) tablo yaprak sayfalarındaki hücreler okunur, (2) hücre başı ezilmiş kayıtlar dosyada geçen bilinen
çağrı kimliklerinden geriye kayıt başlığı aranarak "kazılır" (taşma zinciri izlenir), (3) çağrısı var olan ve tabloda
olmayan satırlar yeni dosyaya yazılır, (4) flag'i kalmayan çağrılarda flag'ler kelime etiketlerinden (BILOU,
`sira_flaglari`) model yeniden çalıştırılmadan üretilir. Canlandırılan kazada konuşma satırlarının %95'i geri geldi;
incelemeler ve iş kayıtlarının sayfaları göç sırasında yeniden kullanıldığından çoğu geri gelmez. Kazadan sonraki her
yazma kurtarılabilecek payı azaltır. WAL günlüğündeki bütün çerçeveler de taranır (sayfaların kazadan önceki hâlleri;
eski sayfaların WAL'da kaldığı canlandırmada kayıpların tamamı geri geldi).

**Gerçek sonuç (geliştirme makinesi, 21.12):** 342 çağrının 315'inde metin geri geldi (son 50 çağrının 45'i), 4142
konuşma satırı, 675 flag + 425 etiketten yeniden üretilen flag, 131 inceleme; 26 çağrı boş kaldı (çoğu 2–9 sn'lik
deneme kaydı). Kurtarma öncesi ve ilk kurtarma dosyaları `veri/` altında yedek olarak tutuldu. Boş kalan ve önemli
olan çağrılar orijinal sesten silinip yeniden yüklenir.

### K-051 ek (22.12.2026): Windows'ta göç öncesi yedek alınmıyordu

- **Bulgu:** Windows'ta `test_goc_veri_korunur` 8 durumda yedek bulamadı. `str(motor.url)` yolu kaçışlı yazıyor
  (`D:\...` → `D%3A%5C...`); `yedek_al` bu metinden dosya yolu çıkarınca dosyayı bulamıyor ve sessizce `None`
  dönüyordu. K-051'deki otomatik yedek Windows'ta hiç çalışmamıştı (Linux yollarında `:` ve `\` olmadığı için
  CI'da görünmedi).
- **Düzeltme:** `yedek_al` URL nesnesi ya da metin alır, yolu `make_url(...).database`'ten okur; dosya
  bulunamazsa uyarı yazar. Test klasörü artık boşluk ve `:` içeriyor, hata Linux'ta da yakalanıyor.
- **İkinci bulgu:** `with sqlite3.connect(...)` bağlantıyı kapatmaz (yalnız commit eder); Windows'ta açık dosya
  silinemiyordu (`test_yedek_al`, WinError 32). `gocler.yedek_al` ve `flagapi/yedek.py` (al / geri_yukle)
  `contextlib.closing` kullanıyor.

## K-052 Özel tür ve model flag'i aynı cümlede: model flag'i kalır (Fatura itirazı denemesi, 22–23.12.2026)

- **Bağlam:** "Fatura itirazı" özel türü (anlamdan bul + ipucu) 24 yapay konuşmayla ölçüldü
  (`data/sentetik/fatura_test.jsonl`, `uctan_uca.py --tur FATURA_ITIRAZ`). İtiraz cümlelerinin çoğunu flag modeli
  bütünüyle ŞİKAYET işaretliyor; bir kelimenin tek etiketi olabildiği için iki tür aynı kelimede duramıyor.
- **Ölçümler:** temsilcide de aranırken kesinlik 0,49 / duyarlılık 0,76 → yalnız müşteri + genel eşik 0,9 + geniş
  ipucu: 0,64 / 0,92 → tek kelimelik oyma kapatılınca: **0,80 / 0,57** (çağrı düzeyi: 17 çağrının 14'ü, yanlış çağrı 0).
  0,92'nin büyük kısmı ŞİKAYET içinden tek kelime ("faturama") oyularak geliyordu; aynı oyma İADE'den "paramı"
  kesip anlamsız flag'ler de üretiyordu.
- **Karar (kullanıcı):** model flag'i (ŞİKAYET) kalır; özel tür yalnız etiketsiz bölüme ya da çok kelimeli ipucu
  bölümüne konur. Tek ipucu kelimesi başka flag'in içindeyse oyulmaz. Fatura itirazı çağrı düzeyinde bulunur;
  ŞİKAYET içinde kalan itirazlar için ŞİKAYET'in "fiyat" konusu (alt kategori) kullanılır.
- **Düşünülüp seçilmeyen:** özel türün ŞİKAYET'in yerine geçmesi (duyarlılık ~0,9'a döner, ama o cümlelerde
  ŞİKAYET sayısı düşer ve raporlar değişir).
- **Ayar:** İADE ile aynı cümlede yanlış alarm verdiği için Fatura itirazına çelişen tür İADE tanımlandı.

## K-053 Son yapı düzenlemesi (23.12.2026)

- **Bölünen:** `flagapi/listeler.py` (665 satır) → `flagapi/listeler/` paketi (eslesme, katman, ipucu, aktarim);
  `isleme.py`'den `tur_kurallari.py` ve `duzeltme.py` ayrıldı (648 → 500 satır); arayüzde `api.ts` → `api/`
  (istemci, cagrilar, listeler, sistem, veri) ve çağrı ekranından `FlagListesi` bileşeni.
- **Korunan:** eski içe aktarmalar (`from flagapi.listeler import X`, `from flagapi.isleme import duzeltme_uygula`,
  `from '../api'`) aynen çalışır; davranış değişmedi (196 backend, 159 betik, 18 arayüz testi; tarayıcıda çağrı
  ekranı, D kararı ve metin arama denendi).
- **Yeni kural (test):** alt katmanlar (`listeler`, `duzeltme`, `tur_kurallari`, `anlam`, `db`) üst katmanları
  (`api`, `rotalar`, `isleme`, `gorevler`, `kuyruk`, `isci`, `alici`) içe aktarmaz.
- **Bilerek taşınmayan:** `src/` betikleri alt klasöre konmadı: birbirini düz adla içe aktarıyorlar ve belgelerde,
  kılavuzlarda yüzlerce komutta yolları geçiyor; teslimden iki gün önce kırılma riski kazançtan büyük. Gruplar
  `src/README.md`'de. Çalışan sistem src/'ye bağımlı değil, imajda da yok.
- **Modeller:** depoda ve imajlarda model yok (bağlantı: GitHub Release + `modelleri_indir.py`); yalnız internetsiz
  kurulum paketi modelleri içerir.
