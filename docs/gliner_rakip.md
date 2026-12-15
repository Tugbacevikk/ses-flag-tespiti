# Anlamdan bul: "rakip firma" karar yöntemi ve eşik (doğrulama, işlemci) — 15.12.2026

`python src/gliner_dene.py modeller/flag-model-kendi-v6+modeller/flag-model-kendi-v4f --gliner modeller/gliner-decide-tr --yalniz-rakip`

- GLiNER: `modeller/gliner-decide-tr` (sevket09/GLiNER2.5-Decide-TR) · calibration.json sıcaklığı: 1.00 · cümle başına ~120 ms
- Yapay: 30 gitme + 30 ilgisiz cümle. Gerçek: doğrulamadaki 683 müşteri cümlesi (276 diyalog); bunların çok azında
  rakip firmadan söz edilir, alarmın çoğu yanlış alarmdır.
- **ayri**: tür kendi olasılığıyla · **yaris**: tür ile "hiçbiri" yarışır (model sayfasının önerisi)

| Yöntem | Eşik | Yakalanan gitme | Yanlış alarm (ilgisiz) | Gerçek cümlede alarm | Oran |
| --- | --- | --- | --- | --- | --- |
| ayri | 0.5 | 30 / 30 | 5 / 30 | 125 / 683 | %18,3 |
| ayri | 0.6 | 29 / 30 | 4 / 30 | 109 / 683 | %16,0 |
| ayri | 0.7 | 27 / 30 | 4 / 30 | 88 / 683 | %12,9 |
| ayri | 0.8 | 26 / 30 | 3 / 30 | 60 / 683 | %8,8 |
| ayri | 0.85 | 22 / 30 | 3 / 30 | 48 / 683 | %7,0 |
| **ayri** | **0.9** | **20 / 30** | **1 / 30** | **35 / 683** | **%5,1** |
| ayri | 0.95 | 16 / 30 | 0 / 30 | 25 / 683 | %3,7 |
| yaris | 0.5 | 30 / 30 | 5 / 30 | 156 / 683 | %22,8 |
| yaris | 0.6 | 30 / 30 | 5 / 30 | 133 / 683 | %19,5 |
| yaris | 0.7 | 30 / 30 | 5 / 30 | 120 / 683 | %17,6 |
| yaris | 0.8 | 28 / 30 | 4 / 30 | 97 / 683 | %14,2 |
| yaris | 0.85 | 27 / 30 | 4 / 30 | 83 / 683 | %12,2 |
| yaris | 0.9 | 26 / 30 | 3 / 30 | 71 / 683 | %10,4 |
| yaris | 0.95 | 24 / 30 | 3 / 30 | 52 / 683 | %7,6 |

Seçim: `ayri`, eşik 0,9 (varsayılan). Gerekçe K-031'de.
