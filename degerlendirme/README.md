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
