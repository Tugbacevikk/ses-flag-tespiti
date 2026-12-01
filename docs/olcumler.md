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
