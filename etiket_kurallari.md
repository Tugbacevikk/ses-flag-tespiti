# Etiket Kuralları (v4, 10.12.2026)

Bu kurallar hem diyalog üreten LLM'e hem de elle kontrol yapan kişiye rehberdir.
Model neyi öğreneceğini buradan öğrenir; belirsiz bir durum çıkarsa önce bu dosya güncellenir.

## Genel

- Sadece **müşterinin** sözleri etiketlenir. Temsilcinin söyledikleri her zaman `O`.
- Etiketler: `SIKAYET`, `IPTAL`, `KUFUR`, `IADE` (v3)
- Şema: BILOU (B = başlangıç, I = ara, L = son, U = tek kelimelik flag, O = flag değil)
- Flag sınırı (v2): ŞİKAYET ve İPTAL'de birim **cümleciktir** (aşağıda "Öbek sınırı"); KÜFÜR'de yalnız hakaret sözü.
  Baştaki/sondaki bağlaç, dolgu, hitap ("ama", "yani", "zaten", "ya", "abi", "lütfen", "efendim") ve noktalama dahil edilmez.

## Öbek sınırı (v2)

v1'de "anlamı taşıyan en kısa öbek" deniyordu; bu, aynı türden cümlelerde farklı uzunluklara yol açtı
("1 ay geçti" mi "1 ay geçti ücret hala yatmadı" mı?) ve modelin katı puanını düşürdü (bkz. docs/olcumler.md).

| Kural | Örnek | Öbek |
|---|---|---|
| Cümleciğin tamamı (özne, zarflar, yüklem dahil) | "1 ay geçti ücret hala yatmadı" | tamamı (✗ "1 ay geçti") |
| Zarflar dahil | "kesinlikle aboneliğimi derhal iptal etmek istiyorum" | tamamı |
| Art arda aynı tür cümlecikler tek öbek | "sabahtan beri internetim yok işim gücüm yarıda kaldı" | tek ŞİKAYET |
| Araya talep/soru girerse ayrı | "faturam yanlış gelmiş, lütfen kontrol edin, geçen ay da aynısı olmuştu" | iki ŞİKAYET; talep hariç |
| Tehditte koşul dahil | "böyle devam ederse üyeliği iptal edeceğim" | tamamı İPTAL |
| KÜFÜR yalnız hakaret sözü | "siz gerçekten beceriksizsiniz" | "beceriksizsiniz" |

Flag olmayanlar: sabırsızlık ("uzatmayın"), denenenleri anlatma ("modemi kapattım, fişini çektim"),
olağan işlem ("paketim bitmek üzere, ek paket alacağım"), geçmişte yapılmış iptal ("geçen ay iptal ettim"),
iptal niyeti olmayan ücret sorusu.

## SIKAYET
Müşterinin ürün, hizmet veya personelden memnuniyetsizliğini ya da yaşadığı bir sorunu dile getirmesi.

| Durum | Örnek | Etiket |
|---|---|---|
| Arıza / sorun | "üç gündür internetim çekmiyor" | ✅ SIKAYET |
| Fatura itirazı | "faturama fazladan para yansımış" | ✅ SIKAYET |
| Personel / süreç | "kaç kere aradım kimse ilgilenmedi" | ✅ SIKAYET |
| Gecikmeye sitem | "siparişim 10 gün oldu", "bir haftadır bekliyorum" | ✅ SIKAYET |
| Hizmeti kötüleme | "berbat bir hizmet", "kötü hizmet veriyorsunuz", "rezalet", "iki paralık hizmet" | ✅ SIKAYET (KUFUR değil, K-020) |
| Sorun bildiren açılış (v4) | "fatura konusunda bir sorunum var", "poliçemde bi sıkıntı var", "buzdolabım çalışmıyor" | ✅ SIKAYET (K-018) |
| Çözülmeyen sorun | "denedim hâlâ aynı", "işlem tamamlanamadı diyor" | ✅ SIKAYET |
| Bilgi sorusu | "faturam ne zaman gelir?" | ❌ O |
| Destek talebi (memnuniyetsizlik yok) | "modemi nasıl resetlerim?" | ❌ O |

## IPTAL
Müşterinin bir hizmeti, aboneliği veya siparişi sonlandırma isteği, niyeti, tehdidi ya da iptale yönelik sorusu.

| Durum | Örnek | Etiket |
|---|---|---|
| Doğrudan talep | "aboneliğimi iptal etmek istiyorum" | ✅ IPTAL |
| Kapatma / sonlandırma | "hattımı kapatın" | ✅ IPTAL |
| Tehdit | "böyle giderse başka operatöre geçerim" | ✅ IPTAL |
| Koşullu tehdit (v4) | "bir daha böyle olursa başka yere geçerim", "yoksa kesin iptal ederim" | ✅ IPTAL, koşul dahil (K-019) |
| İptal niyetli soru | "iptal edersem ceza öder miyim?" | ✅ IPTAL |
| Durum sorusu (niyet yok) | "siparişim iptal mi oldu?" | ❌ O |
| Hukuki tehdit | "sizi mahkemeye vereceğim", "tüketici hakem heyetine gideceğim" | ❌ IPTAL değil → ✅ SIKAYET |

## IADE (v3)
Müşterinin **para ya da ürün iadesi talebi veya niyeti**. Öbek cümleciktir (talep fiili dahil).

| Durum | Örnek | Etiket |
|---|---|---|
| Para iadesi talebi | "paramı iade edin", "fazla çekilen ücreti geri istiyorum" | ✅ IADE |
| Ürün iadesi niyeti | "ürünü iade etmek istiyorum" | ✅ IADE |
| İadeye yönelik soru | "iade edersem param ne zaman yatar?" | ✅ IADE |
| Dolaylı talep (v4) | "o da iade edilmeli", "hemen geri ödeyin", "iade yaparsanız bakarım" | ✅ IADE (K-021) |
| Değişim talebi (v4) | "ürünün değiştirilmesini istiyorum", "yenisiyle değiştirin" | ✅ IADE (K-022) |
| İadenin yapılmamasına sitem | "iade ettim param hala yatmadı" | ❌ IADE değil → ✅ SIKAYET |
| Genel bilgi sorusu | "iade politikanız nedir?" | ❌ O |
| Tamamlanmış iade | "geçen ay iade ettim, sorun yok" | ❌ O |
| İptal + iade birlikte | "üyeliğimi iptal edin paramı da iade edin" | "üyeliğimi iptal edin" IPTAL + "paramı da iade edin" IADE |

Öncelik (çakışmada): KUFUR > IPTAL > IADE > SIKAYET.

## KUFUR
Küfür, hakaret ve aşağılayıcı ifadeler (hafif hakaretler dahil). Çoğunlukla tek kelime → `U`.

| Durum | Örnek | Etiket |
|---|---|---|
| Küfür | (küfürlü kelimeler) | ✅ KUFUR |
| Doğrudan hakaret | "salak", "aptal" | ✅ KUFUR |
| Hafif hakaret (kişiye/kuruma) | "beceriksizsiniz", "rezilsiniz", "salak sistem" | ✅ KUFUR |
| Beddua | "Allah belanı versin" | ✅ KUFUR (K-017) |
| Hizmeti/ürünü kötüleme | "berbat bir hizmet", "rezalet", "dandik", "iki paralık" | ❌ → SIKAYET (K-020) |

## Çakışma

Bir kelime tek etiket alabilir. **KUFUR önceliklidir**; içinde küfür geçen şikâyet küfürün etrafında bölünür:

```
bu     salak   internet   yine     çekmiyor
B-SIK  U-KUF   B-SIK      I-SIK    L-SIK
```

(Not: `U-KUF`'tan önceki "bu" tek başına kalan kırıntıdır; dönüştürücü onu `O` yapar.)

SIKAYET ile IPTAL çakışırsa (aynı öbek ikisi birden gibi görünürse) → `IPTAL`.

Öncelik sırası: **KUFUR > IPTAL > SIKAYET**
