# Altın test setleri

Elle, `etiket_kurallari.md` v4 kurallarına göre etiketlenmiş **yapay** test diyalogları (LLM ile üretildi, gerçek
kişi/şirket verisi yok). Hiçbiri eğitimde kullanılmaz. test2 model seçiminde kullanıldı (artık geliştirme seti sayılır); test3 son kör testtir.

| Dosya | İçerik |
|---|---|
| `diyaloglar_test2_altin.jsonl` | 30 diyalog (10.12.2026, Groq gpt-oss-120b; normal, halk ağzı, iade ve iptal ağırlıklı). 1 diyalog kişisel veri içerdiği için donustur.py'de atlanır. Müşteri sözlerinde ŞİKAYET 97 · İPTAL 42 · İADE 17 · KÜFÜR 12 öbek |
| `diyaloglar_test3_altin.jsonl` | 30 diyalog (10.12.2026, Groq gpt-oss-20b + qwen; normal, halk ağzı, iade ve iptal ağırlıklı). **Son kör test**: hiçbir model seçiminde/ayarında kullanılmaz, tek sefer ölçülür. 2 diyalog kişisel veri içerdiği için atlanır. Müşteri sözlerinde ŞİKAYET 117 · İPTAL 44 · İADE 24 · KÜFÜR 7 öbek |

Kullanım:

    python src/donustur.py --girdi degerlendirme/diyaloglar_test2_altin.jsonl --cikti data/bilou/test2_altin.jsonl --sorunlu data/bilou/test2_altin_sorunlu.jsonl
    python src/karsilastir.py <model> <model> --veri data/bilou/test2_altin.jsonl --hepsi --hatalar 30

## Gerçek çağrılardan altın test (kayıtlar gelince)

Hedef: 1.000–3.000 elle doğrulanmış müşteri cümlesi, eğitimden bağımsız. Kayıtlar repoya ve eğitim verisine
GİRMEZ; yalnız yerel veritabanında kalır, metin KVKK maskelidir.

1. Kayıtları yükle (`toplu_isle.py <klasör>` ya da alıcı klasörü).
2. Arayüzde her çağrıyı baştan sona incele: her flag'e ✓ / ✗ / Tür, kaçanlara "Eksik flag ekle", yanlış konuşmacıyı
   düzelt. "Flag Arama → İncelenecekler" modelin emin olmadığı flag'leri öne getirir; ama altın set için çağrının
   tamamı incelenmeli (kaçırmalar ancak böyle bulunur).
3. `python src/gercek_olc.py` → incelenmiş çağrılarda tür başına kesinlik / yakalama (gerçek veride başarı).
4. `python src/inceleme_aktar.py` → tamamen incelenmiş çağrılar %80 eğitim / %20 **gerçek altın test**
   (`data/bilou/gercek_incelenmis_test.jsonl`; ayrım çağrı düzeyinde ve kalıcı). Test tarafı yalnız ölçümde
   kullanılır: `python src/karsilastir.py <model> --veri data/bilou/gercek_incelenmis_test.jsonl`.
5. Raporlarda yapay (test2, test3) ve gerçek sonuçlar ayrı tablolarda verilir.

