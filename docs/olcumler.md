# Ölçüm sonuçları

## 2026-12-01 — BERTurk int8 (flag-model:model-int8.onnx:77ed046042)

Eğitim: gerçek cümleler (nanelimon + offenseval, Gemini etiketli) + Gemini diyalogları. Eski qwen diyalogları ve
öbek kırıntıları çıkarıldı. Test kümesi diyalog kimliğine göre ayrılmış (eğitimde görülmemiş).

### Model (293 müşteri cümlesi, STT biçimi)

| Tür | Esnek F1 ham | Esnek F1 toparlanmış | Katı F1 toparlanmış |
|---|---|---|---|
| ŞİKAYET | 0,77 | 0,81 | 0,31 |
| İPTAL | 0,80 | 0,87 | 0,25 |
| KÜFÜR | 0,78 | 0,80 | 0,59 |

Cümle düzeyi (türler tam doğru): %86. Toparlama: yanlış alarm 66→25, sınır farkı 108→72, kaçırılan 39→40.
Katı F1'in düşüklüğü sınır tutarsızlığından (bkz. K-008).

### Uçtan uca (ses → mihu → flag), test kümesinden 10 çağrı, Seslen TTS, G.711 8 kHz

| | Temiz | Gürültü (SNR 15 dB) |
|---|---|---|
| WER müşteri / temsilci | %4,5 / %2,8 | %8,2 / %16,6 |
| ŞİKAYET kesinlik / duyarlılık | 0,90 / 0,81 | 0,87 / 0,85 |
| İPTAL | 0,89 / 1,00 | 0,89 / 1,00 |
| KÜFÜR | 1,00 / 1,00 | 1,00 / 1,00 |

Not: ilk uçtan uca ölçümdeki 10 diyaloğun 8'i eğitim kümesindeydi (skor şişkindi); artık
`ses_uret.py --bolum modeller/flag-model/bolum.json` ile yalnız test kümesi seslendirilir.
Sınırlar: sesler yapay (TTS); gerçek insan sesiyle ölçülmedi. Az örnek (İPTAL 7, KÜFÜR 5).

## 2026-12-01 (öğleden sonra) — flag-model-v2 (etiket kuralı v2, kod ile bitişik birleştirme)

Veri: aynı metinler Gemini ile v2 kurallarıyla yeniden etiketlendi (gerçek 188/797, diyalog 564/1502 cümle değişti);
"art arda aynı tür tek öbek" kuralı donustur.py'de kodla uygulandı (569 birleştirme). Test: v2 etiketli, 289 müşteri cümlesi.

| | v1 model (ham) | v2 model (toparlanmış) |
|---|---|---|
| Esnek F1 ŞİKAYET / İPTAL / KÜFÜR | 0,79 / 0,88 / 0,88 | 0,82 / 0,90 / 0,81 |
| Cümle düzeyi | %87 | %88 |
| Yanlış alarm / kaçırılan | 35 / 52 | 26 / 27 |

(v1 sütunu, bitişik birleştirmeden önceki v2 test etiketleriyle ölçüldü; yaklaşık karşılaştırma.)
Katı F1 v2'de 0,37 / 0,35 / 0,76: cümlecik öbekleri uzun, sınır farklarının çoğu tartışmalı
(«sürekli hata veriyor» / «sürekli hata veriyor açılmıyor»). Bu yüzden katı F1 ana ölçüt değil (K-008).
Backend v2'ye geçti: flag-model-v2:model-int8.onnx:7169f30d4c. int8 token uyumu %96,6 (v1'de %100).

Gerçek insan sesi (YODAS, 8 kesit, etiketsiz gözlem): STT normal konuşmada altyazıya yakın; «ben mağdur oldum»
doğru ŞİKAYET; v1'in «dolandırabilirler» KÜFÜR alarmı v2'de yok; TürkNet vlog'unda gecikme sitemi
(«iki gün sonra kuruluma … bir oldu iki oldu üç») kaçırıldı — günlük dille anlatılan şikâyet zayıf nokta.

## 2026-12-03 — kendi modelimiz (sıfırdan ön eğitim) ve BERTurk v3

Veri v3 + İADE: gercek_v3 727, diyaloglar_v3 3134, yodas_v3 1489, diyaloglar_iade 1314 sıra. Test: diyaloğa göre
ayrılmış 498 müşteri cümlesi (STT biçimi, int8 ONNX, toparlanmış), örnek: ŞİKAYET 147, İPTAL 46, KÜFÜR 109, İADE 21.

Kendi dil modeli: 8 katman × 640, 60,4 M parametre, 4,44 M satır derlem, 137 bin adım (~4 tur, 7,2 saat, bf16);
doğrulama MLM kaybı 8,07 → 5,675. Alan uyarlaması: konuşma cümleleri × 5 + 3 kat genel derlem, 6000 adım.
Damıtma: öğretmen BERTurk v3, derlemden 131 bin cümle (8686 flag'li), flag'siz 1,5 katına dengelendi → 21715.

| | BERTurk v3 | kendi | kendi-alan | kendi-damıtma |
|---|---|---|---|---|
| Esnek F1 ŞİKAYET / İPTAL / KÜFÜR / İADE | 0,75 / 0,86 / 0,94 / 0,91 | 0,63 / 0,81 / 0,89 / 0,88 | 0,64 / 0,81 / 0,92 / 0,91 | 0,62 / 0,81 / 0,91 / 0,95 |
| Katı F1 (egit testi, toparlamasız) | 0,58 | 0,48 | 0,48 | 0,54 |
| Cümle düzeyi doğru | %85 | %78 | %78 | %76 |
| Yanlış alarm / kaçırılan | 58 / 48 | 57 / 89 | 79 / 70 | 88 / 73 |
| ms / cümle (CPU, int8) | 6,4 | 3,0 | 3,6 | 3,1 |
| int8 dosya | 111 MB | 60 MB | 60 MB | 60 MB |

Kendi modelimiz BERTurk'ün ~7 puan gerisinde (cümle düzeyi), yarı boyutta ve ~2 kat hızlı. Açığın çoğu ŞİKAYET'te
(günlük dille anlatılan, kalıpsız şikâyet). Damıtma katı sınırları iyileştirdi (0,48 → 0,54; İPTAL/İADE BERTurk'ü geçti)
ama yanlış alarmı artırdı. Yüksek öğrenme oranı (3e-4, 25 tur) ezberletti: katı 0,44.

### 2026-12-03 öğleden sonra — çeşitli şikâyet diyaloglarıyla (flag-model-kendi-sik)

`uret --tur SIKAYET --sikayet-cesitle` ile 150 diyalog (1630 sıra; ŞİKAYET 509, İPTAL 127, KÜFÜR 81, İADE 52).
Aynı 498 test cümlesinde (yeni dosya teste girmedi):

| | kendi-alan | BERTurk v3 | kendi-sik |
|---|---|---|---|
| Esnek F1 ŞİKAYET / İPTAL / KÜFÜR / İADE | 0,64 / 0,81 / 0,92 / 0,91 | 0,75 / 0,86 / 0,94 / 0,91 | 0,67 / 0,82 / 0,92 / 0,95 |
| Cümle düzeyi doğru | %78 | %85 | %79 |
| Yanlış alarm / kaçırılan | 79 / 70 | 58 / 48 | 74 / 64 |

Backend kendi-sik'e geçirilir. ŞİKAYET açığı 11 → 8 puan.

## 2026-12-03 — konuşmacı: söz sırası bölme + rol modeli

Rol modeli (kendi-dil-modeli-alan üstünde, MUSTERI/TEMSILCI/SISTEM; veri: üretilen diyalogların konuşmacıları +
parçalar + kalıptan anonslar). Görülmemiş diyaloglarda doğruluk %98,1 (≤3 kelimelik parça %95,4; MÜŞTERİ %97,0,
TEMSİLCİ %98,4, ANONS %99,5). Sentetik veride; gerçek çağrıda ölçüm konusmaci_olc ile (elle düzeltilmiş çağrılar).

İlyas bey çağrısı (YouTube, mono, 8,6 dk), aynı STT ve flag modeli (kendi-sik):

| | önce (küme düzeyi rol) | sonra (söz sırası bölme + rol modeli + anons kuralı) |
|---|---|---|
| İki kişinin karıştığı satırlar (ilk 3 dk) | 01:22, 01:49 … | ayrıldı |
| Anons parçası «bağlayın bağımına kodumu» | Temsilci/Müşteri, sahte KÜFÜR | SISTEM, flag yok |
| Flag'lerin konuşmacısı | 11 müşteri / 17 temsilci | 46'sı müşteri |

## 2026-12-04 — kendi-dil-modeli-v2 (Vikipedi + bütün kelime maskeleme) ve sabah hattı

Ön eğitim v2: kendi-dil-modeli'nden sürdürüldü, derlem 7,42 M satır (+3 M Vikipedi cümlesi), bütün kelime maskeleme,
95 bin adım (10,3 saat). Doğrulama kaybı 5,43 → 4,55. Alan uyarlaması (v2-alan): 4,06.

| (aynı 498 test cümlesi) | kendi-alan | BERTurk v3 | kendi-sik | kendi-v2 |
|---|---|---|---|---|
| Esnek F1 ŞİKAYET / İPTAL / KÜFÜR / İADE | 0,64 / 0,81 / 0,92 / 0,91 | 0,75 / 0,86 / 0,94 / 0,91 | 0,67 / 0,82 / 0,92 / 0,95 | 0,70 / 0,84 / 0,91 / 0,90 |
| Cümle düzeyi doğru | %78 | %85 | %79 | %80 |
| Yanlış alarm / kaçırılan | 79 / 70 | 58 / 48 | 74 / 64 | 79 / 55 |
| ms / cümle (CPU int8) | 4,2 | 8,5 | 4,0 | 3,9 |

Backend kendi-v2'ye geçti. Rol modeli v2: %98,1 (≤3 kelime %96,4). Metinden konuşmacı (sentetik): kelime %97,4,
konuşmacı değişimi tam yerinde %88,7, ±1 kelime %93,8. İlyas bey çağrısında açık/kapalı: sınır kaymaları ve tek
kelimelik zikzaklar düzeldi, ama bazı uzun müşteri parçaları temsilciye geçti → gerçek çağrıda ölçülene kadar kapalı.
Ayrıca karşılamadan sonra yalnız kesin IVR ifadesi anons sayılıyor (temsilcinin "kayıt altına alınmaktadır" sözü
anons sanılıyordu).

## Ses tanıma (STT) karşılaştırması — 08.12.2026

`python src/whisper_olc.py mihu small large-v3-turbo modeller/whisper-tel-ct2 --adet 50 --cihaz cpu` (Common Voice
Türkçe TEST, 50 ses; "telefon" = aynı sesler `telefon_boz` zor: G.711, SNR 0–12 dB, kırpılma, uğultu, arka konuşma;
dizüstü i5-11400H, int8, beam 5; sn/ses kısa kliplerde — Whisper her çağrıda 30 sn pencere işlediği için kısa klipte
pahalı, uzun çağrıda tek seferde çözüldüğünden oransal olarak daha ucuz).

| Model | WER temiz | WER telefon | sn/ses |
|---|---|---|---|
| mihu (önceki STT) | 12,7 | 58,1 | 0,2 |
| Whisper small (hazır) | 30,6 | 77,3 | 1,7–3,2 |
| Whisper large-v3-turbo (hazır) | 20,3 | 63,9 | 6,4 |
| **whisper-tel (kendi telefon ince ayarımız)** | **13,1** | **43,3** | 6,2 |

- İnce ayar telefon sesinde hatayı **%63,9 → %43,3** indirdi (göreli %32); temizde de %20,3 → %13,1.
- Telefon sesinde mihu'dan %15 puan iyi. mihu'nun temizdeki iyi sonucu dikkatle okunmalı: mihu büyük olasılıkla
  Common Voice ile eğitildi (aynı tür ses); gerçek çağrılarda (YouTube, 04.12) mihu belirgin kötüydü.
- small hem yavaş hem kötü → elendi. Hız işi: beam, toplu çözme, akıllı ayırma (yalnız gereken parçalar Whisper'a).

## Bağlamlı flag modeli (kendi-v4b) — 08.12.2026

v4b = kendi-v3a verisi (6 dosya, STT verisi yok) + `--baglam 15` (önceki konuşma sırasının son 15 kelimesi de okunur).
Esnek F1; ms/cümle o anda arka planda üretim varken ölçüldü (göreli karşılaştırma için).

Temiz test (498 müşteri cümlesi):

| | kendi-v2 | kendi-v3a | **kendi-v4b** | BERTurk v3 |
|---|---|---|---|---|
| ŞİKAYET | 0,70 | 0,72 | 0,68 | 0,75 |
| İPTAL | 0,84 | 0,77 | **0,91** | 0,86 |
| KÜFÜR | 0,91 | 0,89 | **0,94** | 0,94 |
| İADE | 0,90 | 0,89 | **0,95** | 0,91 |
| cümle düzeyi doğru | %80 | %79 | %82 | %85 |
| yanlış alarm | 79 | 84 | 67 | 58 |
| kaçırılan | 55 | 58 | 57 | 48 |

Whisper'dan geçmiş test (516 cümle; bağlam asıl diyalogdan):

| | kendi-v2 | kendi-v3a | **kendi-v4b** | BERTurk v3 |
|---|---|---|---|---|
| ŞİKAYET | 0,72 | 0,72 | 0,72 | 0,75 |
| İPTAL | 0,85 | 0,82 | 0,85 | 0,86 |
| KÜFÜR | 0,74 | 0,76 | 0,78 | 0,79 |
| İADE | 0,82 | 0,85 | **0,86** | 0,79 |
| yanlış alarm | 76 | 76 | **67** | 59 |
| kaçırılan | 97 | 95 | 95 | 90 |

- Bağlam yanlış alarmı belirgin azalttı (79 → 67, 76 → 67); İPTAL ve İADE'de öğretmeni (BERTurk, 2× büyük) geçti.
- ŞİKAYET değişmedi: eğitim verisinde bağlama dayalı şikâyet kalıbı ("memnun kaldınız mı?" → "yok, kalmadım")
  yoktu; etiket kuralı 08.12'de eklendi, halk ağzı verisiyle v4'te.
- Karar: arka uçta kendi-v2 → **kendi-v4b**.

## Halk ağzı, şablon verisi ve eşik — kendi-v4d (09.12.2026)

v4 = v4b + halk ağzı (öğretmen takviyeli, 80 diyalog) + Groq (24); v4c = v4 + şablon (600, normal veri gibi — bir kısmı
doğrulamaya girdi, eğitim erken durdu); **v4d** = v4 + şablon yalnız eğitimde (`--ek-egitim`), düz yazım ve
"sorun + argo sıfat" kalıpları; v4e = v4d'nin yarım şablonlusu. `*` = esik_ayarla ile tür eşiği (doğrulamada seçildi;
v4d: ŞİK −0,25 · İPT −3 · KÜF −0,5 · İADE −1,5). Test kümeleri v4b'nin bölümüyle (Whisper testi 648 cümle).

| Temiz (498) | v4b | v4c | v4d | v4d* | v4e* | BERTurk |
|---|---|---|---|---|---|---|
| ŞİK / İPT | 0,68 / 0,91 | 0,69 / 0,77 | 0,64 / 0,86 | 0,65 / 0,90 | 0,69 / 0,79 | 0,75 / 0,86 |
| KÜF / İADE | 0,94 / 0,95 | 0,91 / 0,86 | 0,92 / 0,88 | 0,93 / 0,85 | 0,91 / 0,89 | 0,94 / 0,91 |
| yanlış alarm / kaçırılan | 67 / 57 | 65 / 74 | 95 / 61 | 78 / 67 | 71 / 73 | 58 / 48 |

| Whisper (648) | v4b | v4d* | v4e* | BERTurk |
|---|---|---|---|---|
| ŞİK / İPT | 0,76 / 0,83 | 0,75 / 0,84 | 0,72 / 0,73 | 0,77 / 0,84 |
| KÜF / İADE | 0,77 / 0,85 | 0,80 / 0,79 | 0,76 / 0,72 | 0,79 / 0,84 |
| yanlış alarm / kaçırılan | 76 / 119 | 81 / 120 | 118 / 132 | 64 / 120 |

Gerçek çağrıdan ve şablonda olmayan 8 cümle (v4b → v4d*): "yok kalmadım" ✗→✓, "olmadı abi hiç olmadı" ✗→✓,
"yatak yere yapışıyor öyle dandik bir yatak" KÜFÜR→ŞİKAYET ✓, "şikayetlerde bulundum" ✗→✓ (kısmi),
"evet kaldım sağ olun" flag'siz ✓→✓, "hurda çıktı" ✗→✗, "beceriksiz insanlarsınız" KÜFÜR ✓→✓.

Karar: arka uç **kendi-v4d (eşikli)**. Test kümelerinde v4b ile başa baş (Whisper: KÜFÜR +3, İADE −6, yanlış alarm +5);
gerçek çağrı dilinde açık ara iyi. İADE testinde örnek az (21/32), oynak.

## Küfür tamamlama (v4f) ve topluluk v4d+v4f — 09.12.2026

v4d "ulan"ı unutmuştu (KÜFÜR olasılığı v4b %98 → v4d %30): halk ağzı verisinde Gemini "ulan"ları etiketlememişti.
`kufur_tamamla.py` (sözlüğe "ulan", "lan" eklendi) tüm dosyalarda etiketsiz açık küfürleri işaretledi (YODAS'ta 40
"lan/ulan"; test dosyaları da) → v4f ("ulan" %99,99). Topluluk = v4d ve v4f kelime olasılıklarının ortalaması,
eşikler toplu_esikler.json (ŞİK +0,25 · İPT −0,25 · KÜF 0 · İADE −1).

| Temiz (498) | v4b | v4d* | v4f* | **v4d+v4f*** | BERTurk |
|---|---|---|---|---|---|
| ŞİK / İPT | 0,68 / 0,91 | 0,65 / 0,90 | 0,67 / 0,90 | 0,68 / 0,89 | 0,75 / 0,86 |
| KÜF / İADE | 0,92 / 0,95 | 0,93 / 0,85 | 0,94 / 0,85 | 0,93 / 0,90 | 0,92 / 0,91 |
| yanlış alarm / kaçırılan | 67 / 61 | 79 / 66 | 68 / 64 | 77 / **59** | 57 / 52 |

| Whisper (648) | v4b | v4d* | v4f* | **v4d+v4f*** | BERTurk |
|---|---|---|---|---|---|
| ŞİK / İPT | 0,76 / 0,83 | 0,75 / 0,84 | 0,72 / 0,78 | 0,74 / 0,81 | 0,77 / 0,84 |
| KÜF / İADE | 0,77 / 0,85 | 0,78 / 0,79 | 0,79 / 0,83 | **0,81** / 0,82 | 0,81 / 0,84 |
| yanlış alarm / kaçırılan | 75 / 121 | 83 / 123 | 93 / 133 | 93 / **120** | 61 / 121 |

Gerçek çağrı cümleleri (7): v4b 2 · v4d 6 · v4f 7 · **topluluk 7**. Süre: topluluk cümle başına ~10–12 ms (çağrı başına
<1 sn). Karar: arka uç **v4d+v4f** (K-016 güncellendi): gerçek çağrı dilinde tam, kaçırılan en az, küfürde öğretmen düzeyi;
bedeli Whisper testinde yanlış alarm (75 → 93), arayüzde düzeltilebilir.

## Whisper damıtma denemesi (whisper-tel16) — 10.12.2026

whisper-tel'in kodlayıcısı 32 → 16 katmana budandı, whisper-tel öğretmen olarak bilgi damıtmayla (KL, T=2) Kaggle
T4'te eğitildi. Common Voice test, 50 ses, işlemci:

| Model | WER temiz | WER telefon | sn/ses |
|---|---|---|---|
| whisper-tel-ct2 | **13.1** | **43.3** | 7.1 / 8.6 |
| whisper-tel16-ct2 | 47.1 | 72.5 | 5.5 / 5.5 |

Karar: geçilmedi (kural: en çok 2–3 puan kötüleşme + belirgin hız). %22–36 hız için hata 3,5 kat arttı; telefon
sesinde tekrar sanrısı ("yüzyıldır, yüzyıldır") görüldü. Kodlayıcının yarısını geri kazandırmak çok daha uzun eğitim
ister; mono kayıtta asıl darboğaz konuşmacı ayırma olduğu için (DIARIZASYON_KISI=2 ile yarıya indi) hız orada kazanıldı.

## Etiket kuralları v4, v5 ve altın test seti — 10.12.2026

Yeni üretilen 30 test diyaloğunda (test2) model düştü; hata çözümlemesi LLM etiketlerinin eksik/tutarsız olduğunu
gösterdi (ŞİKAYET'lerin ~¼'ü, İPTAL'lerin ~⅓'ü etiketsiz). Kurallar v4'e güncellendi (K-018…K-022), test2 elle
v4 kurallarıyla etiketlendi (`degerlendirme/diyaloglar_test2_altin.jsonl`; 166 müşteri cümlesi: ŞİK 95 · İPT 40 ·
İADE 17 · KÜF 12). v5 = v4d verisi + kesin düzeltme (kötüleme KÜFÜR→ŞİK, 77 öbek) + şablon v4 (1200), aynı komut
(7,5 dk). Eşikler esik_ayarla ile.

| Altın test2 (esnek F1) | v4d+v4f* | v5* | **v5+v4f*** |
|---|---|---|---|
| ŞİKAYET | 0,77 | 0,79 | **0,82** |
| İPTAL | 0,78 | 0,77 | 0,78 |
| KÜFÜR | 0,93 | 1,00 | **1,00** |
| İADE | 0,79 | 0,79 | 0,79 |
| cümle düzeyi doğru | %72 | %73 | **%75** |
| yanlış alarm / kaçırılan | 18 / 46 | 12 / 46 | 15 / **39** |

Eski testler (v4 düzeltmeli): temiz ŞİK 0,68 → 0,72, İPT 0,89 → 0,84 (eski test eski kurallarla etiketli: sorun
açılışları/koşullu tehditler etiketsiz), Whisper testi başa baş. Karar: arka uç **v5+v4f** (K-023).
Kalan zayıflıklar: «iptal» kelimesi geçmeyen gitme niyeti ("başka bankaya geçmeyi düşünüyorum", "bir daha sizden
almam") ŞİKAYET ya da hiç; sorun açılışlarının bir kısmı ("hata veriyor", "fatura çok yüksek çıkmış"); şikâyet
sonundaki kısa iade talebi. → şablon v6 (2000 diyalog). test2 artık geliştirme seti; nihai ölçüm görülmemiş test3 ile.

## v6 — şablon v6 (gitme niyeti, sorun açılışı, şikâyet+talep, olumsuz kalıplar) — 10.12.2026

v6 = v5 komutu + `--ek-egitim sablon_v6.jsonl` (2000 diyalog); 9,9 dk, 6. epokta erken durdu. Eşikler: v6+v4f
ŞİK +1,0 · İPT +1,25 · KÜF −1,0 · İADE +0,25.

| Esnek F1 | Altın test2: v5+v4f* | **v6+v4f*** | Whisper testi (bağımsız): v5+v4f* | **v6+v4f*** |
|---|---|---|---|---|
| ŞİKAYET | 0,82 | 0,82 | 0,76 | 0,76 |
| İPTAL | 0,78 | **0,85** | 0,75 | **0,83** |
| KÜFÜR | 1,00 | 1,00 | 0,78 | 0,77 |
| İADE | 0,79 | **0,90** | 0,78 | **0,85** |
| cümle / kaçırılan | %75 / 39 | **%77 / 30** | %75 / 134 | %76 / **121** |

Eski temiz test (eski kurallarla etiketli): ŞİK 0,72 → 0,70, İPT 0,84 → 0,88, İADE 0,93 → 0,90. İyileşme altın
setin dışında (Whisper testi model seçiminde kullanılmadı) da görüldüğü için ezber değil. Karar: arka uç **v6+v4f** (K-024).
Kalan: sorun açılışlarının bir kısmı ("poliçemde bi sıkıntı var"), dolaylı gitme ("bir daha bu firmadan hizmet almayacağım").

## Son kör test: test3 (10.12.2026)

30 yeni diyalog (Groq gpt-oss-20b + qwen3.8-27b; test2'den farklı modeller), elle v4 kurallarıyla etiketlendi
(`degerlendirme/diyaloglar_test3_altin.jsonl`). Bu set hiçbir model seçiminde veya eşik ayarında kullanılmadı;
tek sefer ölçüldü. 2 diyalog kişisel veri yüzünden atlandı → 177 müşteri cümlesi (ŞİK 104, İPT 40, İADE 22, KÜF 6).

| (metin, esnek F1) | v6+v4f (sistemde) | v4d+v4f (eski) |
|---|---|---|
| ŞİKAYET | 0,64 | 0,67 |
| İPTAL | 0,79 | 0,67 |
| KÜFÜR | 0,92 | 0,92 |
| İADE | 0,85 | 0,78 |
| Cümle düzeyi doğru | %66 | %66 |
| Yanlış alarm / kaçırılan | 28 / 61 | 26 / 67 |

Yorum: v6 seçimi kör testte de doğrulandı (İPTAL +0,12, İADE +0,07, kaçırılan 67 → 61); ŞİKAYET'te iki model
aynı düzeyde. Puanlar test2'den (ŞİK 0,82) düşük, çünkü test2 ayar sırasında incelendi; gerçekçi beklenti test3'tür.
Kaçırılanların çoğu dolaylı ŞİKAYET: alaycı ya da sitemli cümleler ("beni kandırıyorsunuz", "siz de bir şey
bilmiyorsunuz"), uzunluk/bekleme sitemi ("sıra uzun", "30 dakikada varmalıydı"), fiyat itirazı ("baştan niye
söylemediniz"). Bu set artık incelendiği için bundan sonraki model değişiklikleri için kör sayılmaz.

## Ses tanıma, gerçek konuşma (YODAS, 10.12.2026)

40 gerçek konuşma kesiti (5 dk 11 sn; doğal, devrik, ağızlı konuşma), referans = videoların elle yüklenmiş altyazısı
(kusursuz değil → mutlak WER yaklaşık, karşılaştırma için geçerli). "telefon" = aynı ses telefon_boz "orta".
CPU, int8.

| Model | Temiz | Telefon |
|---|---|---|
| large-v3-turbo (hazır), beam 5 | %42,7 | %53,2 |
| whisper-tel (bizim), beam 5 | **%38,7** | **%45,4** |
| whisper-tel, beam 2 | — | %46,1 |
| whisper-tel, beam 5 + ipucu (alan kelimeleri) | — | **%40,8** |

- whisper-tel gerçek konuşmada da hazır modelden iyi (telefonda 7,8 puan); ince ayar yalnız okunmuş cümleye
  (Common Voice) uymamış.
- beam 2 neredeyse aynı (+0,7 puan) ama bu kısa kesitlerde hız farkı ölçülemedi.
- İpucu (`WHISPER_IPUCU`) telefon WER'ini %45,4 → %40,8 indirdi. Açmadan önce, ipucunun söylenmemiş "iptal",
  "şikayet" gibi kelimeleri yazdırıp yazdırmadığı (yanlış flag riski) ölçülmeli: `whisper_olc.py --ipucu` artık
  "uydurma ipucu kelimesi" sayısını da yazıyor.
- Kısa kesitlerde (ort. 7,8 sn) RTF ~0,9 görünür: Whisper her kesiti 30 sn'lik pencereye tamamlar; tam çağrılarda
  RTF 0,31–0,54 (yukarıda).

İpucu uydurma ölçümü (whisper-tel, beam 5; "uydurma" = söylenmediği hâlde yazılan ipucu kelimesi):

| | CV temiz (100) | CV telefon (100) | Gerçek telefon (40) |
|---|---|---|---|
| ipuçsuz | %11,8 · 0 | %47,2 · 0 | %45,4 · 0 |
| ipuçlu | %11,9 · 0 | %46,9 · 8 | %40,8 · 1 |

→ K-025: ipucu varsayılan kapalı.

## Flag güven skoru ve inceleme eşiği (11.12.2026)

Güven = flag'in kelimelerinde modelin (v6+v4f ortalaması) o türe verdiği olasılığın ortalaması. Etiketler eski yolla
birebir aynı (300 sırada 0 fark, aynı süre). Eşik geliştirme seti test2'de seçildi (test3 kör kalır); 156 müşteri
flag'i:

| Eşik | Altında kalan flag | Yanlış oranı (altında / üstünde) |
|---|---|---|
| 0,4 | %6 | %33 / %7 |
| **0,5** | **%20** | **%19 / %6** |
| 0,6 | %28 | %18 / %4 |

→ `DUSUK_GUVEN=0.5`: inceleme listesi flag'lerin beşte biri, yanlışları ~3 kat yoğunlaştırır. Not: güven yalnız
yanlış alarmı yakalar; modelin hiç flag vermediği kaçırmaları göstermez.
16.12 güncellemesi: güven ölçümü (src/guven_olc.py, v6+v4f, 523 doğrulama flag'i) güvenin iyi ayarlı olduğunu
gösterdi (ortalama güven %81, gerçek doğruluk %81, ECE 0,036). Eşik 0,7'de inceleme listesi flag'lerin %28'i olur ve
yanlışların ~%70'ini toplar (altında doğruluk %52, üstünde %92); 0,5'te listenin %13'ü, yanlışların ~%37'si. Varsayılan
`DUSUK_GUVEN=0.7` yapıldı.

## Mono kayıtta temsilci sesi tanıma (K-028) — 11.12.2026

29 sentetik mono çağrı (ses_test2_mono), ayar "tam 2 kişi + yumuşatma". Temsilci örneği: test dışı bir
diyaloğun (dlg_00013) temsilci kanalından 60 sn. WeSpeaker resnet34 gömmesi, kosinüs eşiği 0.5.

| Yöntem | Kelime düzeyinde doğru rol |
|---|---|
| tam 2 kişi + yumuşatma (rol eşlemesi en iyi seçim — üst sınır) | %100.0 |
| **+ temsilci sesi** | **%100.0** |
| sistem (o anki backend, rol + metin modeli) | %96.7 |
| + rol + metin modeli | %95.2 |
| + rol modeli | %93.6 |

- Temsilci 29/29 çağrıda tanındı. Kümeleme zaten kusursuz; kalan hata yalnızca "hangi küme temsilci"
  sorusundaydı. Ses tanıma bunu tamamen çözüyor.
- O anki sistem: DER %10.3 (kaçan %6.3 · yanlış alarm %0.8 · karışan %3.2), yanlış konuşmacıya yazılmış
  flag 3/144 (%2.1). Üçü de temsilci cümlesinin müşteriye yazılması; ses tanımayla bu tür hata kalkar.
- **Backend içinde açık (TEMSILCI_SESLERI), 29 çağrı yeniden işlendi:** temsilci 29/29 çağrıda tanındı
  (ek_bilgi.temsilci), sistem doğru rol %96.7 → **%100**, DER %10.3 → **%6.4** (karışan %3.2 → **%0.0**,
  yanlış alarm %0.8 → %0.2), yanlış konuşmacıya yazılmış flag 3/144 → **0/144**. Kalan DER yalnız kelime
  zamanlarından gelen "kaçan" kısım (sıra sınırları), ayırma hatası değil.
- **Sonuç iyimser:** sentetik verideki temsilci hep aynı TTS sesi. Gerçek kayıtlarda farklı temsilciler,
  hat gürültüsü ve kısa söz sıraları olacak; eşik gerçek örneklerle yeniden ölçülmeli.

## Hız: ekran kartı mı işlemci mi (11.12.2026)

Aynı iki yapay stereo çağrı (86 ve 69 sn), whisper-tel-ct2 + v6+v4f:

| | STT sn | toplam sn | RTF |
|---|---|---|---|
| Docker (WSL, 12 çekirdek, WHISPER_CIHAZ=cpu, beam 2) | 53,0 / 48,0 | 53,3 / 48,3 | 0,62 / 0,70 |
| Yerel uvicorn (WHISPER_CIHAZ varsayılanı auto → RTX 3050 Ti) | 5,1 / 3,7 | 6,0 / 3,9 | 0,07 / 0,06 |

Fark Docker'ın yavaşlığı değil: yerelde `WHISPER_CIHAZ=auto` ekran kartını buluyor. Daha önce yazılan "stereo RTF
0,04" ekran kartıyla ölçülmüştü; işlemcide stereo çağrıda Whisper iki kanalı ayrı çözdüğü için RTF ~0,6–0,7 (şart
< 1 yine sağlanıyor). Gerçek mono çağrılardaki 0,31–0,54 işlemcide ölçüldü. Sunucuda ekran kartı yoksa işçi başına
çekirdek ve `--scale isci=N` buna göre planlanmalı.

## whisper-tel2: gerçek konuşmayla ikinci tur (14.12.2026)

Kaggle T4 üzerinde, başlangıç ağırlığı `whisper-tel`, `--yodas-paket 4 --adim 1500` ile eğitildi (ölçüm setindeki
9 YODAS videosu dışlandı). Aynı ölçüm koşullarında (`--cihaz auto`, beam 5):

| Koşul | whisper-tel-ct2 | whisper-tel2-ct2 | Fark |
|---|---:|---:|---:|
| CV temiz (100 ses) | %11,8 | %13,3 | +1,5 |
| CV telefon (100 ses) | %47,1 | %45,8 | −1,3 |
| Gerçek konuşma, temiz (40 ses) | %39,0 | %33,7 | −5,3 |
| Gerçek konuşma, telefon (40 ses) | %44,0 | %36,3 | −7,7 |

- Karar kuralı (gerçek konuşmada belirgin düşüş, okunmuş cümlede en çok 2 puan kötüleşme) sağlandı (**K-030**).
- İşlemci hızı (gerçek konuşma telefon hattı, 40 ses, `--cihaz cpu --isin 2`): `whisper-tel-ct2` **%45,9 · 6,7 sn/ses**,
  `whisper-tel2-ct2` **%36,4 · 7,6 sn/ses** (beam 2 ile bile telefon doğruluğu korunuyor).

Temiz kurulum denemesi (14.12.2026, sıfırdan klon, Python 3.11.3, WHISPER_CIHAZ=cpu, whisper-tel2-ct2, i5-11400H yerel):
t2h_00011.wav (86 sn, stereo) STT 35,1 sn, toplam 35,5 sn, **RTF 0,41**; 8 flag. Yani işlemcide stereo RTF yerelde ~0,4,
Docker/WSL'de 0,6–0,7. Kurulumda bulunanlar düzeltildi: Python < 3.11.4'te `tarfile filter` yok (elle güvenli açma),
Windows'ta sertifika zinciri (certifi), PowerShell 5.1'de `&&` (README'de ayrı satırlar), README'ye `WHISPER_CIHAZ`,
`WHISPER_IS_PARCACIGI`, `BACKEND_URL`, ffmpeg kurulum ipucu.

## Bağımsız ses tanıma testi: MediaSpeech Türkçe (15.12.2026)

MediaSpeech TR (OpenSLR 108, CC BY 4.0; haber ve program kesitleri, insanların elle yazdığı metin; 2.513 kesit) Whisper
eğitiminde hiç kullanılmadı, yalnız test içindir. Sabit tohumla seçilen 500 kesit, `--cihaz cpu`, beam 5:

    python src/whisper_olc.py modeller/whisper-tel2-ct2 --adet 0 --gercek data/mediaspeech/TR --gercek-ad mediaspeech \
        --gercek-adet 500 --cihaz cpu --jiwer

| Model | MediaSpeech WER | Hız (işlemci, i5-11400H) |
|---|---:|---:|
| whisper-tel2-ct2 | **%15,4** | 9,2 sn/kesit |

- Kendi WER hesabımız ile standart `jiwer` kütüphanesi aynı sonucu verdi (%15,4 / %15,4).
- Yorum: haber ve program konuşması temiz ve düzgün; sonuç Common Voice temiz okumaya (%13,3) yakın, gerçek gündelik
  konuşmadan (%33,7) çok daha iyi. Yani asıl zorluk ses kalitesi değil, gündelik konuşma ve telefon hattı.
- whisper-tel3 (ISSAI eklenmiş) aynı 500 kesitte bu satırla karşılaştırılacak.

## whisper-tel3: ISSAI Turkish Speech Corpus eklendi (16.12.2026)

Kaggle T4, başlangıç `whisper-tel2`, `--issai-saat 60 --yodas-paket 4 --adim 2000` (7 sa 26 dk; son eval_loss 0,557).
ISSAI'nin dev/test bölümü ve Common Voice doğrulama/test cümleleri dışlandı. Aynı ölçüm koşulları (beam 5):

| Koşul | whisper-tel2-ct2 | whisper-tel3-ct2 | Fark |
|---|---:|---:|---:|
| CV temiz (100 ses) | %13,3 | %12,1 | −1,2 |
| CV telefon (100 ses) | %45,8 | %43,8 | −2,0 |
| Gerçek konuşma, temiz (40 ses) | %33,7 | %33,5 | −0,2 |
| Gerçek konuşma, telefon (40 ses) | %36,3 | %37,5 | +1,2 |
| MediaSpeech (500 kesit) | %15,4 | %15,4 | 0 |
| Gerçek telefon, işlemci, beam 2 | %36,1 · 8,6 sn/ses | %37,3 · 8,6 sn/ses | +1,2 |

- ISSAI okunmuş konuşma: okunmuş cümlede (Common Voice) iyileşti, gerçek gündelik konuşmada ve bağımsız setlerde
  değişmedi. Gerçek konuşma setleri 40'ar ses; ±1–2 puan fark gürültü düzeyinde.
- Karar kuralı (gerçek konuşmada belirgin iyileşme) sağlanmadı: **whisper-tel2 kalır** (K-032).

## Benchmark: flag modeli (v7+v4f) ve GLiNER2.5-Decide-TR (17.12.2026)

`src/benchmark.py`. Bizim: ONNX int8, tür eşikleri, olumsuzluk filtresi. GLiNER: çoklu etiket sorusu, eşikleri
doğrulamada seçildi (ŞİK 0.3, İPT 0.9, KÜF 0.8, İAD 0.4). Doğrulama setinde bizim eşiklerimiz de seçildiği için asıl
karşılaştırma test2 ve sentetik sestir.

| Set | F1 bizim (ŞİK/İPT/KÜF/İAD) | F1 GLiNER | Tam doğru cümle | Yanlış alarm | Kaçırılan |
|---|---|---|---|---|---|
| Doğrulama (683) | 0.83 / 0.84 / 0.90 / 0.93 | 0.70 / 0.64 / 0.64 / 0.82 | %82 – %58 | 79 – 246 | 61 – 95 |
| test2 (166) | 0.87 / 0.89 / 0.91 / 0.90 | 0.77 / 0.70 / 0.64 / 0.87 | %81 – %61 | 14 – 46 | 23 – 33 |
| Olumsuzluk 1–3 (219) | 0.86 / 0.89 / — / 0.89 | 0.75 / 0.73 / — / 0.71 | %88 – %62 | 6 – 81 | 20 – 2 |
| Ses: ses_gurultu (225 parça) | 0.81 / 0.84 / 0.86 / 0.83 | 0.64 / 0.78 / 0.67 / 0.80 | %82 – %63 | 25 – 61 | 17 – 26 |
| Ses: ses_mono (135 parça) | 0.83 / 0.89 / 0.90 / 0.91 | 0.69 / 0.86 / 0.57 / 0.77 | %78 – %55 | 19 – 45 | 12 – 23 |

Parçalanmış metin (646 doğrulama cümlesi): bizim tam doğru %81 → %80 (2 parça) → %79 (3 parça) → %75 (4 kelimelik
pencere); GLiNER %56 → %39 ve yanlış alarmı 246 → 462. Bütün cümlede bulunan türün parçalı hâlde korunması bizde
ŞİK %90–93, İPT %85–89, KÜF %99, İAD %100; GLiNER ~%100 ama bunun bedeli yanlış alarm patlaması. Seste 1–3 kelimelik
parçada bulunan: bizim %83, GLiNER %50.

Hız (işlemci): bizim 9,5 ms/cümle, GLiNER 156,5 ms/cümle (~16 kat).

Sonuç: dört temel türde model her sette ve her türde önde; GLiNER yalnız özel türler için (anlamdan bul) kalır,
temel türlere eklenmez (K-031 doğrulandı). Açık iki nokta: (1) olumsuzluk setlerinde bizim 20 kaçırılan (olumsuz
biçimli gerçek flag'ler, ör. "bir daha almam"); (2) parçalanınca İPTAL'in %11–15'i kayboluyor ("aboneliğimi" |
"iptal edin" ayrı parçalara düşünce).

### Benchmark yenilemesi: v8b+v8c (18.12.2026)

Aynı ayarlar, yalnız bizim model v8b+v8c (K-038). GLiNER sütunları değişmedi (aynı eşikler).

| Set | F1 bizim (ŞİK/İPT/KÜF/İAD) | Tam doğru cümle (v7+v4f → v8b+v8c / GLiNER) | Yanlış alarm | Kaçırılan |
|---|---|---|---|---|
| Doğrulama (683) | 0.85 / 0.83 / 0.91 / 0.93 | %82 → %83 / %58 | 79 → 72 / 246 | 61 → 57 / 95 |
| test2 (166) | 0.88 / 0.92 / 1.00 / 0.90 | %81 → %84 / %61 | 14 → 8 / 46 | 23 → 22 / 33 |
| Olumsuzluk 1–3 (281; önce 219 cümle) | 0.87 / 0.89 / — / 0.88 | %88 → %87 / %64 | 6 → 5 / 86 | 20 → 31 / 14 |
| Ses: ses_gurultu (225 parça) | 0.78 / 0.86 / 0.86 / 1.00 | %82 = %82 / %63 | 25 → 23 / 61 | 17 → 20 / 26 |
| Ses: ses_mono (135 parça) | 0.85 / 0.94 / 0.90 / 1.00 | %78 → %81 / %55 | 19 → 17 / 45 | 12 → 9 / 23 |

Parçalanmış metin: bizim %82 (bütün) → %78 (2 parça) → %77 (3 parça) → %74 (4 kelime); GLiNER %56 → %40. Parçalı
hâlde İPTAL'in korunması %85–89'dan %89–94'e çıktı. Olumsuzluk satırı önceki ölçümle birebir karşılaştırılamaz (set 3
genişledi, 219 → 281 cümle; eklenen bekleyen iade/iptal cümlelerinde kaçanlar var). Hız: bizim 9,1, GLiNER 183,9 ms/cümle.

Sonuç: v8b+v8c sentetik seste ve metinde v7+v4f ile aynı ya da daha iyi; GLiNER'le fark korunuyor (her sette ve her
türde önde, yanlış alarm 3–17 kat az, ~20 kat hızlı).


## Küfür sözlüğünün katkısı (17.12.2026, v7+v4f + olumsuzluk filtresi)

`karsilastir.py --kufur-sozluk ikisi`, yalnız müşteri cümleleri:

| Set | KÜFÜR örneği | KÜFÜR F1 sözlüksüz → sözlüklü | Yanlış alarm | Kaçırılan |
|---|---|---|---|---|
| test2 | 12 | 0.92 → 0.92 | 17 → 17 | 26 → 26 |
| Model test bölümü (512) | 36 | 0.93 → 0.93 | 84 → 84 | 44 → 44 |
| Whisper test (648) | 114 | 0.78 → 0.79 | 91 → 91 | 110 → 109 |

Sözlük müşteri cümlelerinde neredeyse hiçbir şey katmıyor (Whisper'da +1 küfür), ama yanlış alarm da eklemiyor.
Karar (K-035'e ek): yerleşik küfürler KÜFÜR kelime listesinde hazır gelmeye devam eder: maliyeti sıfır, temsilci
küfrü (ölçülmedi, sözlüğün asıl gerekçesi) için güvenlik ağı ve firma arayüzden silebilir. Whisper'da KÜFÜR'ün
asıl sorunu (0.78) sözlükle çözülmüyor: kaçırılan küfürler köklerle eşleşmeyecek kadar bozuk yazılıyor.

Ek ölçüm (aynı gün, `--kufur-sozluk uc`, ŞİKAYET öbeği içindeki listedeki küfrü ayırma = "oy"):

| Whisper test | KÜFÜR örneği | KÜFÜR F1 (sözlüksüz / sözlüklü / +oy) | Yanlış alarm | Kaçırılan |
|---|---|---|---|---|
| Hepsi (648) | 114 | 0.78 / 0.79 / 0.79 | 91 / 91 / 91 | 110 / 109 / 108 |
| YouTube parçaları hariç (503, `--id-haric "^yodas_"`) | 35 | 0.79 / 0.81 / 0.81 | 75 / 75 / 75 | 72 / 71 / 71 |

Whisper testindeki 114 KÜFÜR'ün 79'u YouTube (yodas) parçalarında; bunların çoğu anlamsız STT metnindeki sıradan
kelimelere konmuş otomatik etiket ("destek", "ciddi", "anlamı", "kadın"). Bu yüzden Whisper testinin KÜFÜR sayısı
`--id-haric "^yodas_"` ile raporlanır. Ayırma ("oy") 1 küfür kazandırıyor: sisteme eklenmedi (karmaşıklığa değmez).
Gerçek kayıp ses tanımanın bozduğu küfürler ("terefsizlik", "becerikçisiniz"): v8 eğitimindeki STT biçimli veriyle
izlenecek.

## v8 ilk deneme (K-037, 17.12.2026): benimsenmedi

`flag-model-kendi-v8` (aynı ayarlar, `_v8` veri, şablon v8; RTX 3050 Ti 13 dk, en iyi 6. epok). Olumsuzluk + filtre:

| Set | v7+v4f | v8 (eşiksiz) | v8+v4f |
|---|---|---|---|
| test2 cümle / yanlış alarm / kaçırılan | %81 / 17 / 26 | %77 / 12 / 37 | %77 / 18 / 29 |
| Doğrulama (683) | %82 / 107 / 80 | %80 / 87 / 98 | %81 / 101 / 83 |
| Model test bölümü (752) | %82 / 108 / 84 | %83 / 88 / 92 | %83 / 102 / 76 |
| Whisper (648) | %75 / 91 / 110 | %77 / 73 / 115 | %77 / 91 / 107 |
| Set 3+4 bekleyen iade/iptal (bulmalı, 22) | 1 | 17 | 9 |
| Set 4 kibar istek / durum şikâyeti (kontrol, 17) | 9 | 7 | 9 |

v8 hedef kuralı öğrendi (bekleyen iade/iptal 1 → 17) ama test2'de geriledi; v8 tek başına eşiksizdi (esikler.json
yok), daha temkinli. v4f eski kuralla eğitildiği için toplulukta yeni kuralı söndürüyor (17 → 9). Kibar istek ve
durum şikâyeti genellemedi. Dönüştürücünün ilk sürümü fazla geniş çevirmişti (firmanın kendi iptali, "iade ile
uğraşmak istemiyorum", öbeğin başındaki şikâyet); ikinci sürüm yalnız müşterinin talebini çevirir. Sonraki deneme
(v8b/v8c): düzeltilmiş dönüştürücü, kibar istek ve durum şikâyeti payları artırıldı, iki tohumla iki model (v4f yerine
v8b+v8c topluluğu), eşikler doğrulamada seçilir.

## lavoir bağımsız metin testi (17.12.2026, v7+v4f)

`moganai/lavoir-dialogues-tr`, 2400 diyalog, çoğunda yalnız müşterinin açılış mesajı (2417 söz). Zayıf etiket:
yönlendirmesinde "iade" geçen 113 diyalogda İADE %4. Örneklere bakınca iki ayrı neden çıktı:
1. Ölçüm hatası: lavoir/benchmark betikleri uzun mesajı modelin 128 alt-kelime sınırında kırpıyordu (çalışan sistem
   pencerelere böler, `flag.pencereli_etiketle`); iade isteği çoğu zaman uzun mesajın sonunda. Betikler artık çalışan
   sistemin yolunu (`ModelFlagMotoru`) kullanıyor; kısa hâlinde "paranın iadesini tercih ediyorum" İADE bulunuyor.
   Ayrıca yönlendirme ≠ müşteri isteği: "fikrimi değiştirdim", "takip çalışmıyor" iade masasına gidiyor ama İADE değil.
2. Gerçek yanlış alarm: "bu durum canımı sıktı", "beni çok sıktınız" → KÜFÜR ("sık-" kökü; ASCII yazımda "sikti" de).
   Çalışan sistemde hemen: göç 0004 KÜFÜR hariç listesine "canımı sıkt/sıkıyor/sıkma/sıkan" ekler (tek başına "sıktı"
   eklenmez: katlanınca "sikti" ile aynı). Eğitimle: şablon v8 "can sıkıntısı" (ŞİKAYET) ve düz anlamda "sık-" (O);
   olumsuzluk set 4'e "küfür değil" grubu (8 cümle).

Pencereli ölçümle (aynı gün, ikinci koşu): İADE beklenen diyalogda %4 → %12 (para iadesi birimi %12 → %35, garanti
servisi %20 → %50); ŞİKAYET de uzun mesajların sonundaki şikâyetlerle arttı. KÜFÜR yanlış alarmlarının hepsi iki
kaynaktan: (a) Türkçe karaktersiz yazılmış metin ("yardiminizi", "aciklayabilir", "yogun", "yari", "sikti") — çağrıda
Whisper hep Türkçe karakterle yazdığı için çalışan sistemi etkilemez, ama model bu yazımda kırılgan (eğitimde rastgele
karakter düzleştirme ileride denenebilir); (b) "defolu" (kusurlu ürün): hem model hem hazır küfür listesindeki "defol"
kökü (4+ harf ekli eşleşir) yakalıyordu → göç 0005: liste "defol" yerine "defol git/defolun/defolsun/defolup",
hariç listesine "defolu ürün/çıktı/geldi/mal"; şablon v8 ve set 4'e "defolu" cümleleri.

## FLEURS Türkçe test (17.12.2026, whisper-tel2-ct2, beam 5, işlemci)

`src/fleurs_hazirla.py` + `whisper_olc.py --gercek data/fleurs/tr_test --gercek-adet 300 --jiwer`: **WER %8,4**
(jiwer ile aynı), 8,8 sn/ses (kısa kesit, 30 sn pencere). Bağımsız sınamalar yan yana: FLEURS (temiz, okunmuş)
%8,4 · MediaSpeech (haber/medya) %15,4 · gerçek telefon konuşması ~%45. Model dili iyi biliyor; hata payı ses
kanalından (8 kHz telefon, gürültü) ve kendiliğinden konuşmadan geliyor. STT iyileştirmesi bu yüzden telefon
biçimli ve doğal konuşma verisine yönelmeli, okunmuş cümleye değil (ISSAI denemesinin kazanç vermemesiyle tutarlı).

FLEURS telefon hattından geçirilerek (aynı gün, 100 ses, `--gercek-telefon kolay zor`, `ses_uret.telefon_boz`):

| Koşul | WER |
|---|---|
| Temiz okunmuş ses | %7,9 |
| + telefon hattı (G.711, 8 kHz) ve hafif gürültü (12–30 dB) | %16,9 |
| + ağır gürültü (0–12 dB), arka konuşma, kırpılma, uğultu | %43,8 |
| (karşılaştırma) gerçek telefon konuşması, 40 kesit | ~%45 |

Aynı okunmuş cümleler yalnız kanal bozulmasıyla gerçek çağrı düzeyine (%44) iniyor: hatanın büyük kısmı akustik
(hat + gürültü), kendiliğinden konuşmanın payı küçük görünüyor (gerçek çağrıların gürültü düzeyi bilinmediği için
kesin değil). Hat tek başına hatayı ikiye katlıyor, asıl yük gürültü. Sonraki deneme: Whisper'dan önce gürültü
azaltma (ör. DeepFilterNet) "tel-zor" koşulunda ölçülür; kazanç varsa gerçek çağrıda doğrulanır.

## v8b / v8c (17.12.2026): ilk eşiklerle benimsenmedi (v7 eşikleriyle bkz. aşağı)

Düzeltilmiş dönüştürücü (5 öbek), şablon v8 (kibar istek/durum şikâyeti payı ×2; "can sıkıntısı"/"defolu" henüz
yok), iki tohum. Eşikler doğrulamada seçildi (v8b+v8c: ŞİK 1.5, İPT 0.0, KÜF 0.25, İAD 0.0). Olumsuzluk filtresiyle:

| | v7+v4f | v8b | v8b+v8c |
|---|---|---|---|
| test2 cümle / YA / kaçırılan | %81 / 17 / 26 | %78 / 10 / 34 | %81 / 17 / 26 |
| Model test bölümü (752) | %82 / 108 / 84 | %81 / 86 / 103 | %81 / 108 / 82 |
| Whisper (648) | %75 / 91 / 110 | %75 / 72 / 130 | %76 / 92 / 112 |
| Whisper İPTAL / İADE F1 | 0.84 / 0.89 | 0.76 / 0.79 | 0.77 / 0.81 |
| Bekleyen iade/iptal (set 3+4, 22) | 1 | 16 | 12 |
| Set 2 İPTAL kontrol / koşullu | 5/6, 6/6 | 3/6, 4/6 | 2/6, 4/6 |

K-037 hedefi öğrenildi ama İPTAL/İADE genelde geriledi (Whisper'da İPTAL 0.84 → 0.77). Olası nedenler: (1) eşik —
v7+v4f İPTAL'e +1.25 artış veriyor, v8b+v8c 0; (2) şablon v8'in "tamamlanmış iade/iptal → flag yok" örnekleri
("hattım kapandı", "aboneliğim sonlanmış") İPTAL kelimelerini bastırıyor olabilir. Önce (1) denenir (eğitimsiz).
v8b int8 dönüşümünde PyTorch ile token uyumu %96,2 (diğerleri %100).

Gürültü azaltma denemesi (aynı 100 FLEURS sesi, `--gurultu-azalt nr`, noisereduce spektral geçit, GPU):
temiz %7,9 → %7,3; telefon+ağır gürültü %44,7 → %43,8. İki fark da ölçüm oynaklığı içinde (aynı koşul önceki
koşuda %43,8 çıkmıştı; CPU ↔ GPU farkı). Basit gürültü azaltma kazanç vermiyor: Whisper durağan gürültüye zaten
dayanıklı, "zor" koşulundaki asıl zarar arka konuşma, kırpılma ve çok düşük SNR'den geliyor. Sinir ağı tabanlı
DeepFilterNet ayrı bir Python ortamında denenebilir (eğitim ortamının torch sürümünü değiştirmesin).

### v8b+v8c, v7 eşikleriyle (ŞİK 1.0, İPT 1.25, KÜF -1.0, İAD 0.25): benimsendi (K-038)

Olumsuzluk filtresiyle; cümle doğru / yanlış alarm / kaçırılan:

| Set | v7+v4f | v8b+v8c (v7 eşikleri) |
|---|---|---|
| test2 (166) | %81 / 17 / 26 | **%83 / 12 / 23** |
| Model test bölümü (752) | %82 / 108 / 84 | %82 / **103 / 81** |
| Whisper (648) | %75 / 91 / 110 | %76 / 92 / 107 |
| Whisper, yodas hariç (503) | %77 / 75 / 72 | **%79 / 71 / 69** |

Tür bazında (esnek F1): test2 İPTAL 0.89 → 0.92, KÜFÜR 0.92 → 1.00; bölüm İADE 0.90 → 0.93; Whisper ŞİKAYET
0.75 → 0.77, KÜFÜR 0.78 → 0.80. Gerileme yalnız Whisper İPTAL 0.84 → 0.81 ve İADE 0.89 → 0.83 (İADE 32 örnek:
~2 cümle).

Olumsuzluk setleri: bekleyen iade/iptal (set 3+4, 22) 1 → **17**; set 4 kibar istek/durum kontrolü (17) 9 → 10;
set 2 İPTAL kontrol 5/6 = 5/6, koşullu İPTAL 6/6 → 4/6. Hâlâ kaçanlar: kibar/dolaylı istek ("artık hattı
kapattırmak istiyorum", "paketimden çıkmak istiyorum", "beğenmedim geri yollayacağım"), "defolu parçayı
değiştirdiler" → KÜFÜR (modelden; kelime listesindeki hariç ifadeleri bu kalıbı kapsamıyor).

Sonuç: neden (1) eşikti; eğitim verisi değil. Her sette cümle düzeyi eşit ya da daha iyi, K-037 hedefi korunuyor.

## Küfür listesinde esnek eşleşme (17.12.2026, v8b+v8c + olumsuzluk filtresi)

`karsilastir.py --kufur-liste ikisi` (listesiz / tam liste / esnek liste), yalnız müşteri cümleleri:

| Set | KÜFÜR F1 listesiz → tam → esnek | Kaçırılan | Yanlış alarm | Esnek eşleşmenin eklediği |
|---|---|---|---|---|
| test2 (166) | 1.00 → 1.00 → 1.00 | 23 = 23 = 23 | 12 = 12 = 12 | 0 |
| Model test bölümü (752) | 0.93 → 0.94 → 0.94 | 81 → 78 → 78 | 103 = 103 = 103 | 0 |
| Whisper (648) | 0.80 → 0.80 → 0.80 | 107 → 106 → 106 | 92 = 92 = 92 | 0 |
| Whisper, yodas hariç (503) | 0.82 → 0.82 → 0.82 | 69 = 69 = 69 | 71 = 71 = 71 | 0 |

Esnek eşleşme hiçbir sette tek kelime eklemedi: ne kazanç ne yanlış alarm. Modelin kaçırdığı küfürler bir harf
bozulmuş liste kelimeleri değil (çok bozuk, listede olmayan kelime ya da başka bir flag öbeğinin içinde). Tam liste
v8b+v8c'de de küçük katkı veriyor (bölüm −3, Whisper −1 kaçırılan, yanlış alarm yok). Karar: esnek eşleşme kodda
kalır, varsayılan kapalı (K-039); gerçek çağrılarda ses tanıma küfrü tek harfle bozuyorsa Sistem sayfasından açılır.

## DeepFilterNet ile ses tanıma (18.12.2026, Kaggle T4, FLEURS 100 ses, whisper-tel2-ct2)

`notebooks/kaggle_deepfilternet_olc.ipynb` (`whisper_olc.py --gurultu-azalt dfn`, DeepFilterNet3, 16 → 48 → 16 kHz).

| Koşul | DeepFilterNet'siz | DeepFilterNet'li |
|---|---|---|
| Temiz | %7,9 | %26,8 |
| Telefon, kolay | %16,4 | %30,7 |
| Telefon, zor | %44,1 | %55,0 |

DeepFilterNet her koşulda hatayı artırdı; temiz seste bile 3 kat. Gürültüyü bastırırken konuşmada da iz bırakıyor ve
Whisper bu izlere gürültünün kendisinden daha duyarlı (gürültüye karşı zaten eğitilmiş bir model). Önceki noisereduce
ölçümüyle birlikte sonuç: ses tanımadan önce gürültü azaltma eklenmez. Ses tanımayı iyileştirmenin yolu bu değil;
gerekirse telefon kalitesinde gürültülü ses üzerinde Whisper'ın kendisini eğitmek (whisper-tel2 bu yoldan geldi).

## v8d / v8e (18.12.2026, şablon v9, v7 eşikleri): benimsenmedi

Şablon v9 (ayrılma/ettirgen istek, nesneli geri gönderme, edilgen bekleyen, koşullu iptal, defolu), iki tohum; veri ve
ayarlar v8b ile aynı. İkisi de 5. epokta erken durdu (en iyi doğrulama 2. epok); test F1 0.808 / 0.795 (v8b 0.803,
v8c 0.802). Olumsuzluk filtresiyle; cümle doğru / yanlış alarm / kaçırılan:

| Set | v8b+v8c | v8d+v8e |
|---|---|---|
| test2 (166) | **%83 / 12 / 23** | %80 / 15 / 27 |
| Model test bölümü (752) | %82 / 103 / 81 | **%84 / 102 / 81** |
| Whisper (648) | %76 / 92 / 107 | %78 / 89 / 108 |
| Whisper, yodas hariç (503) | %79 / 71 / 69 | %80 / 80 / 67 |

| Olumsuzluk | v8b+v8c | v8d+v8e |
|---|---|---|
| Bekleyen iade/iptal (set 3+4, 22) | **17** | 9 |
| Kibar istek, set 4 İPTAL kontrol (6) | 3 | **6** |
| Koşullu İPTAL / İADE, set 2 (6+6) | 4 + 4 | **6 + 6** |
| "defolu"/"canımı sıktı" KÜFÜR değil (10) | 9 | **10** |
| Durum şikâyeti, set 4 ŞİKAYET kontrol (5) | **3** | 1 |
| Koşullu ŞİKAYET (set 1 + set 4) | **10/11** | 7/11 |

Hedeflenen kalıpları öğrendi (kibar istek, koşullu iptal/iade, defolu) ama K-037'nin asıl kazancını (bekleyen
iade/iptal 17 → 9) ve test2'yi kaybetti. Çalışan model v8b+v8c kalır.

### Dörtlü topluluk v8b+v8c+v8d+v8e (18.12.2026, v7 eşikleri): benimsendi (K-040)

Dört modelin olasılık ortalaması; eğitim yok. Olumsuzluk filtresiyle; cümle doğru / yanlış alarm / kaçırılan:

| Set | v8b+v8c | v8b+v8c+v8d+v8e |
|---|---|---|
| test2 (166) | %83 / 12 / 23 | **%85 / 9 / 21** |
| Model test bölümü (752) | %82 / 103 / 81 | **%83 / 96** / 83 |
| Whisper (648) | %76 / 92 / 107 | **%78 / 81 / 106** |
| Whisper, yodas hariç (503) | %79 / 71 / 69 | **%80 / 66** / 69 |
| İşlemci süresi (ms/cümle) | ~15 | ~30 |

| Olumsuzluk | v8b+v8c | v8d+v8e | dörtlü |
|---|---|---|---|
| Bekleyen iade/iptal (22) | 17 | 9 | 14 |
| Kibar istek, set 4 İPTAL kontrol (6) | 3 | 6 | 6 |
| Koşullu İPTAL + İADE, set 2 (12) | 8 | 12 | 11 |
| Koşullu ŞİKAYET (set 1 + set 4, 11) | 10 | 7 | 10 |
| Set 1 İADE kontrol (10) | 9 | 9 | 7 |
| Set 2 olumsuz İPTAL, bulmamalı (10) | 9 | 9 | 8 |

Dörtlü topluluk dört gerçekçi sette de en iyisi (yanlış alarm her sette düştü) ve iki ikili topluluğun güçlü
yanlarını büyük ölçüde birleştiriyor; bekleyen iade/iptalde 3 cümle geri kalıyor. Bedeli işlemci süresinin iki
katına çıkması (Whisper'ın yanında küçük).

## Anlamdan bul: yeni tür TESEKKUR (18.12.2026, `src/anlam_olc.py`, işlemci i5-11400H)

Tanım: “Müşteri aldığı hizmetten, çözümden ya da temsilciden memnun kaldığını söylüyor veya içtenlikle teşekkür
ediyor”. Kelime listesi 5 ifade. 109 yapay cümle: 40 içten teşekkür (bulmalı), 12 kalıp kapanış ("tamam teşekkürler
iyi günler", tercih), 15 alaycı, 12 olumsuz memnuniyet, 30 şikâyet/nötr (bulmamalı).

| Yöntem | İçten (40) | Kalıp (12) | Alaycı (15) | Olumsuz (12) | Şikâyet+nötr (30) | F1 |
|---|---|---|---|---|---|---|
| Yalnız kelime listesi | 5 | 0 | 2 | 0 | 0 | 0.21 |
| Anlam ≥ 0.8, ipucusuz | 37 | 0 | 6 | 1 | 0 | **0.88** |
| Anlam ≥ 0.9, ipucusuz | 32 | 0 | 3 | 0 | 0 | 0.85 |
| Anlam ≥ 0.9 + otomatik ipucu | 17 | 0 | 1 | 0 | 0 | 0.59 |
| Liste + anlam ≥ 0.9, ipucusuz | 32 | 0 | 5 | 0 | 0 | 0.83 |
| Liste + anlam ≥ 0.9 + ipucu (öneriyle kurulan) | 17 | 0 | 3 | 0 | 0 | 0.57 |

- Kelime listesi çok farklı söylenen bir türde yetmiyor (40'ta 5); anlamdan bul aynı cümlelerin 32–37'sini buluyor,
  kalıp kapanışı (12'de 0) ve şikâyetleri (30'da 0) ayırıyor. Zayıf nokta alaycı teşekkür (15'te 3–6).
- **İpucu bu türde zararlı**: "İpucu öner"in önerdiği kelimeler (memnun, teşekk, sağ, tebrik, harik) "kurulum ekibi
  çok kibardı", "sorunu ilk aramada hallettiniz" gibi doğru cümleleri eliyor (32 → 17). İpucu dar türlerde (rakip
  firma) yararlı, geniş türlerde boş bırakılmalı; Kelime listeleri ekranına bu not eklendi.
- "Hiçbiri" seçeneğinin tanımından "teşekkür" çıkarılınca puanlar yükseliyor (içten 0.92 → 0.96 ama kalıp 0.44 →
  0.67, alaycı 0.54 → 0.62); en iyi F1 0.88 → 0.88, yalnız eşik kayıyor (0.8 yerine 0.95). Kazanç yok: değiştirilmedi
  (rakip firma eşiği bu tanımla seçildi).
- Hız (işlemci): GLiNER toplu 8'de 103 ms/cümle, tek tek 156 ms; yükleme 14 sn. Dörtlü flag modeli toplu 32'de
  9,7 ms/cümle, tek tek 50 ms.

## İşlemcide uçtan uca süre (18.12.2026, i5-11400H 6 çekirdek, ekran kartı kapalı, dörtlü model, anlam açık)

`src/yuk_testi.py`, sentetik çağrılar (ortalama 62 sn), whisper-tel2-ct2.

| | Stereo, tek tek (15) | Mono, tek tek (15) | Stereo, 4 aynı anda (16) |
|---|---|---|---|
| Çağrı başına toplam (ortanca / p95) | 34,3 / 73,6 sn | 33,5 / 77,3 sn | 55,6 / 68,8 sn |
| Ses tanıma | 33,8 sn | 32,1 sn (konuşmacı ayırma 7,4) | 55,2 sn |
| Flag modeli | 0,40 sn | 0,29 sn | 0,36 sn |
| Anlamdan bul (ortanca / p95) | 0 / 15,1 sn | 0 / 9,9 sn | 0 / 0,9 sn |
| RTF (ortanca) | 0,45 | 0,54 | 0,96 |
| Saatte çağrı / saatte ses | 113 / 1,9 saat | 102 / 1,8 saat | 127 / 2,1 saat |

- Sürenin %98'i ses tanıma; flag modeli ve anlam ses dakikası başına 1 sn'nin altında. Darboğaz yalnız Whisper.
- 4 çağrı aynı anda verimi az artırıyor (113 → 127 çağrı/saat): Whisper zaten bütün çekirdekleri kullanıyor. İşlemcide
  kapasite çekirdek sayısıyla ölçeklenir (6 çekirdekte ~2 saat ses/saat); ekran kartında RTF ~0,06 (11.12 ölçümü).
- Anlamdan bul p95 9–15 sn: ilk çağrıda GLiNER'in yüklenmesi (14 sn). Düzeltme: tanımlı özel tür varsa açılışta arka
  planda önceden yüklenir (`Isleyici.anlam_isit`).

## v8f / v8g ve altılı topluluk (21.12.2026, v7 eşikleri): altılı benimsendi (K-043)

v8f/v8g: şablon v10 (bekleyen talep çeşitleri, ikinci kişili koşullu şikâyet, kısa durum şikâyeti; övgü örnekleri
bu eğitimde YOK, şablon 7760 sıra), `--stt-bozma 0.3` (eğitime ~11 bin bozuk kopya), sabır 4. Test F1 0.808 / 0.805;
en iyi epok 3 / 6. Olumsuzluk filtresiyle; cümle doğru / yanlış alarm / kaçırılan:

| Set | A dörtlü (b c d e) | B (b c f g) | C altılı (b c d e f g) |
|---|---|---|---|
| test2 (166) | **%85 / 9 / 21** | %81 / 12 / 26 | %83 / 11 / 24 |
| Model test bölümü (752) | %83 / 96 / 83 | **%84 / 89 / 74** | %84 / 92 / 74 |
| Whisper (648) | %78 / 81 / 106 | %78 / 77 / 102 | **%80 / 80 / 96** |
| Whisper, yodas hariç (503) | %80 / 66 / 69 | %80 / 64 / 64 | **%82 / 65 / 57** |
| Dört set toplamı: yanlış alarm / kaçırılan | 252 / 279 | 242 / 266 | 248 / **251** |
| ms/cümle (işlemci, toplu) | ~27 | ~26 | ~39 |

Whisper İADE F1 0.82 → 0.89 (B ve C). Olumsuzluk (B ve C aynı): koşullu şikâyet 13/17 → **16/17** (set 2 3/6 → 6/6),
set 1 İADE kontrol 7 → 9/10, set 2 ŞİKAYET kontrol 5 → 6/6, bekleyen iade/iptal 14 → 15/22; set 1 olumsuz ŞİKAYET
13 → 12/15. Ses tanıma hatası taklidi Whisper metninde kaçırılanı en çok azaltan değişiklik (C: 106 → 96).

Anlamdan bul TESEKKUR (B ile, çelişen tür kuralıyla): liste + anlam ≥ 0.8 ipucusuz + çelişen tür (Şikâyet, Küfür)
33/40 içten, alaycı 2/15, kalıp 0, olumsuz 0 → kesinlik 0.94, F1 0.88 (kuralsız 0.8: 37/40, alaycı 6/15, kesinlik
0.84). Model 40 övgüden 5'ini hâlâ ŞİKAYET sayıyor (övgü örnekleri sonraki eğitimde).

## Yalnız müşteri kanalı (TEMSILCI_KANALI_ATLA), işlemci (21.12.2026)

i5-11400H (6 çekirdek), ekran kartı kapalı, altılı flag modeli, whisper-tel2-ct2; 20 stereo çağrı (ortalama 56 sn),
`yuk_testi.py --adet 20 --esz 1`, iki ölçümde farklı tohum. 20/20 bitti, hata 0.

| | normal (iki kanal) | yalnız müşteri | oran |
|---|---|---|---|
| saatte çağrı | 126 | 242 | 1,92× |
| saatte ses | 2,0 saat | 3,8 saat | 1,90× |
| RTF ortanca / p95 | 0,478 / 0,755 | 0,251 / 0,416 | 1,90× |
| STT ortalama (sn/çağrı) | 27,6 | 14,0 | 1,97× |
| bekleme p50 / p95 (sn) | 25,1 / 52,8 | 14,5 / 28,5 | |
| flag aşaması ortanca (sn) | 0,55 | 0,36 | |

Süre neredeyse tamamen ses tanımada; temsilci kanalı atlanınca o yarıya iniyor. Bedeli: temsilcinin küfrü ve
temsilcide aranan özel türler bulunmaz.

## Son kör test, altılı (test3, 21.12.2026): sürüm 1.0 raporu

Altılı model seçildikten (K-043) sonra tek sefer ölçüldü; sonuç seçimi değiştirmek için kullanılmadı (K-048).
177 müşteri cümlesi (ŞİK 104, İPT 40, KÜF 6, İADE 22), çalışan sistemdeki gibi: ONNX int8 + tür eşikleri +
olumsuzluk filtresi + KÜFÜR listesi (esnek). v8 kuralı test3'te hiçbir öbeği değiştirmiyor (tek altın).

| esnek F1 | 10.12 (v6+v4f) | dörtlü (b c d e) | **altılı (çalışan)** |
|---|---|---|---|
| ŞİKAYET | 0,64 | 0,71 | 0,69 |
| İPTAL | 0,79 | 0,86 | 0,83 |
| KÜFÜR (6 örnek) | 0,92 | 1,00 | 0,93 |
| İADE | 0,85 | 0,90 | 0,90 |
| Cümle düzeyi doğru | %66 | %74 | %73 |
| Yanlış alarm / kaçırılan | 28 / 61 | 25 / 45 | 26 / 50 |
| ms/cümle (işlemci) | | 63 | 92 |

Yorum: 10.12'deki modele göre her türde ilerleme (ŞİKAYET +0,05, İPTAL +0,04, kaçırılan 61 → 50). Altılı bu sette
dörtlünün biraz gerisinde (5 kaçırılan fark, KÜFÜR'de 6 örnekten 1 hata); seçim setlerinin toplamında ise öndeydi
(4 set toplam kaçırılan 279 → 251, Whisper metninde %78 → %80). Fark iki yönde de küçük ve örnek sayısı az
(177 cümle); kör testi seçim için kullanmama kuralı gereği altılı kalır.

## Uzun çağrı ve bellek (30 dakika, 21.12.2026)

Ekran kartlı yerel backend (altılı + whisper-tel2-ct2), 3 × 30 dakikalık sentetik stereo çağrı (gürültülü sentetik
seslerin art arda eklenmesiyle, `yuk_testi.py --uzunluk 30 --kaynak`), eşzamanlı 1. 3/3 bitti, hata 0, yükleme reddi yok.

| | değer |
|---|---|
| çağrı başına toplam | ortanca 75,7 sn (STT 57,5 · flag aşaması 16,1 · okuma 1,8) |
| RTF | 0,042 (bir işçi saatte ~24 saat ses) |
| backend RAM | başta 2895 MB · tepe 3777 MB · sonda 2145 MB |
| sızıntı göstergesi | ilk çeyrek ortanca 2760 → son çeyrek 2385 MB (−374 MB): **kararlı, artış yok** |
| işlemci | ortalama %247, tepe %995 (12 mantıksal çekirdek) |

30 dakikalık çağrı tek parça işlenir; bellek çağrı sırasında ~0,9 GB yükselir, çağrı bitince geri döner.
Docker (PostgreSQL, ayrıcalıksız kullanıcı uid 10001) ile uçtan uca deneme de aynı gün geçti.

## 1 dakikalık çağrı: ekran kartı ve işlemci (22.12.2026)

i5-11400H (6 çekirdek / 12 iş parçacığı), RTX 3050 Ti Laptop, altılı flag modeli + whisper-tel2-ct2, Fatura itirazı
özel türü (anlamdan bul) tanımlı. `yuk_testi.py data/ses_fatura --adet 5 --esz 1 --uzunluk 1 --kaynak` (yapay stereo
sesler art arda eklenerek 1 dk). Her ölçümde 5/5 bitti, hata 0; test çağrıları sonra silindi.

| | Ekran kartı | Yalnız işlemci | oran |
|---|---|---|---|
| yükleme → sonuç, ortanca / en uzun | **3,6 / 4,1 sn** | **25,8 / 31,9 sn** | ~7× |
| ses tanıma (ortanca) | 1,7 sn | 24,4 sn | ~14× |
| flag modeli | 0,50 sn | 0,42 sn | |
| anlamdan bul | 0,41 sn | 0,59 sn | |
| RTF ortanca / p95 | 0,052 / 0,062 | 0,425 / 0,530 | |
| saatte çağrı / saatte ses | 1042 / 17,4 saat | 147 / 2,4 saat | |
| backend RAM başta / tepe | 3598 / 3665 MB | 3686 / 4188 MB | |
| işlemci ortalama / tepe (12 çekirdek = %1200) | %295 / %684 | %980 / %1142 | |

- Süre neredeyse tamamen ses tanımada; flag modeli + anlamdan bul ikisinde de ~1 sn. Özel tür eklemek işlemeyi
  fark edilir yavaşlatmaz.
- İşlemcide makine neredeyse tamamen dolu (%980): aynı anda ikinci çağrı verimi az artırır (11.12 ölçümü).
- İşlemcide "yalnız müşteriyi yazıya çevir" açıkken ses tanıma yaklaşık yarıya iner (21.12: 126 → 242 çağrı/saat).
