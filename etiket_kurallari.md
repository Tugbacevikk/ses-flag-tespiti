# Etiket Kuralları (v1)

Bu kurallar hem diyalog üreten LLM'e hem de elle kontrol yapan kişiye rehberdir.
Model neyi öğreneceğini buradan öğrenir; belirsiz bir durum çıkarsa önce bu dosya güncellenir.

## Genel

- Sadece **müşterinin** sözleri etiketlenir. Temsilcinin söyledikleri her zaman `O`.
- Etiketler: `SIKAYET`, `IPTAL`, `KUFUR`
- Şema: BILOU (B = başlangıç, I = ara, L = son, U = tek kelimelik flag, O = flag değil)
- Flag sınırı: anlamı taşıyan en kısa öbek. Baştaki/sondaki "yani", "ya", "abi", noktalama dahil edilmez.

## SIKAYET
Müşterinin ürün, hizmet veya personelden memnuniyetsizliğini ya da yaşadığı bir sorunu dile getirmesi.

| Durum | Örnek | Etiket |
|---|---|---|
| Arıza / sorun | "üç gündür internetim çekmiyor" | ✅ SIKAYET |
| Fatura itirazı | "faturama fazladan para yansımış" | ✅ SIKAYET |
| Personel / süreç | "kaç kere aradım kimse ilgilenmedi" | ✅ SIKAYET |
| Gecikmeye sitem | "siparişim 10 gün oldu", "bir haftadır bekliyorum" | ✅ SIKAYET |
| Hizmeti kötüleme | "berbat bir hizmet", "kötü hizmet veriyorsunuz" | ✅ SIKAYET (KUFUR değil) |
| Bilgi sorusu | "faturam ne zaman gelir?" | ❌ O |
| Destek talebi (memnuniyetsizlik yok) | "modemi nasıl resetlerim?" | ❌ O |

## IPTAL
Müşterinin bir hizmeti, aboneliği veya siparişi sonlandırma isteği, niyeti, tehdidi ya da iptale yönelik sorusu.

| Durum | Örnek | Etiket |
|---|---|---|
| Doğrudan talep | "aboneliğimi iptal etmek istiyorum" | ✅ IPTAL |
| Kapatma / sonlandırma | "hattımı kapatın" | ✅ IPTAL |
| Tehdit | "böyle giderse başka operatöre geçerim" | ✅ IPTAL |
| İptal niyetli soru | "iptal edersem ceza öder miyim?" | ✅ IPTAL |
| Durum sorusu (niyet yok) | "siparişim iptal mi oldu?" | ❌ O |

## KUFUR
Küfür, hakaret ve aşağılayıcı ifadeler (hafif hakaretler dahil). Çoğunlukla tek kelime → `U`.

| Durum | Örnek | Etiket |
|---|---|---|
| Küfür | (küfürlü kelimeler) | ✅ KUFUR |
| Doğrudan hakaret | "salak", "aptal" | ✅ KUFUR |
| Hafif hakaret | "beceriksizsiniz", "rezalet" | ✅ KUFUR |
| Sert ama hakaret değil | "berbat bir hizmet" | ❌ → SIKAYET |

## Çakışma

Bir kelime tek etiket alabilir. **KUFUR önceliklidir**; içinde küfür geçen şikâyet küfürün etrafında bölünür:

```
bu     salak   internet   yine     çekmiyor
B-SIK  U-KUF   B-SIK      I-SIK    L-SIK
```

(Not: `U-KUF`'tan önceki "bu" tek başına kaldığı için aslında `U-SIKAYET` olur; dönüştürücü bunu otomatik yapar.)

SIKAYET ile IPTAL çakışırsa (aynı öbek ikisi birden gibi görünürse) → `IPTAL`.

Öncelik sırası: **KUFUR > IPTAL > SIKAYET**
