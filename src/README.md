# src/ — eğitim, veri, ölçüm ve işletim araçları

Bu klasör **çalışan sisteme girmez**: Docker imajı yalnız `backend/flagapi`, `backend/cekirdek` ve küfür listesini
içerir; `flagapi` buradan hiçbir şey içe aktarmaz (`backend/tests/test_katmanlar.py` denetler). Betikler komut
satırından çalışır (`python src/<ad>.py --help`) ve birbirini düz adla içe aktarır; bu yüzden dosyalar alt klasöre
taşınmadı, gruplar aşağıda.

## Yönlendiriciler (asıl kod `backend/cekirdek/`)
`bilou`, `tahmin`, `toparla`, `baglam`, `stt_bicimi`, `olumsuzluk`, `rol_modeli`, `konusmaci_metin`: eski
içe aktarmalar ve komutlar çalışsın diye kendini çekirdekteki modülle değiştirir. Kod değişikliği çekirdekte yapılır.

## İşletim ve kurulum (yöneticinin kullandıkları)

| Betik | Ne yapar |
|---|---|
| `modelleri_indir.py` | Çalışmak için gereken modelleri GitHub Release / Hugging Face bağlantılarından `modeller/`e indirir |
| `toplu_isle.py` | Bir klasördeki sesleri backend'e yükler, sonuçları Excel'in açtığı dosyaya yazar |
| `klasor_analiz.py` | Klasördeki sesleri yükler; metni, flag'leri ve (varsa) altyazıyla farkı yazar |
| `vt_kurtar.py` | SQLite'tan silinmiş satırları kurtarır (K-051) |
| `inceleme_aktar.py` | Arayüzde düzeltilen gerçek çağrıları eğitim/test verisine aktarır |
| `firma_guncelle.py` | Onaylanmış çağrılarla flag modelini firmanın kendi sunucusunda günceller |
| `whisper_firma_veri.py` | Metni düzeltilmiş sıralardan firma içi ses tanıma verisi hazırlar (K-041) |

## Ölçüm

| Betik | Ne ölçer |
|---|---|
| `uctan_uca.py` | Seslendirilmiş çağrılarda sistemin bütün hattı (ses tanıma + flag); `--tur` ile özel türler |
| `yuk_testi.py` | Saatte işlenen çağrı, aşama süreleri, bellek/işlemci (`--kaynak`, `--uzunluk`) |
| `gercek_olc.py` | Arayüzde incelenmiş gerçek çağrılarda kesinlik/duyarlılık |
| `tur_olc.py`, `anlam_olc.py` | Yeni bir özel türün liste / anlamdan bul ile başarısı (yapay cümleler) |
| `degerlendir.py`, `karsilastir.py`, `esik_ayarla.py`, `guven_olc.py` | Flag modeli: test, model karşılaştırma, tür başına eşik, güven kalibrasyonu |
| `olumsuzluk_olc.py`, `lavoir_olc.py`, `benchmark.py`, `gliner_dene.py` | Olumsuz cümleler, bağımsız metin testi, GLiNER ile karşılaştırma |
| `whisper_olc.py`, `konusmaci_olc.py`, `konusmaci_dene.py`, `hiz_testi.py` | Ses tanıma WER'i, konuşmacı ayırma, model hızı |

## Eğitim ve model hazırlama

| Betik | Ne yapar |
|---|---|
| `egit.py`, `etiketler.py` | Flag modelini BILOU verisiyle eğitir |
| `onnx_cevir.py` | Modeli ONNX'e çevirir, int8'e sıkıştırır |
| `modelleri_paketle.py` | Modelleri GitHub Release'e yüklenecek zip'lere paketler |
| `dil_modeli.py`, `damit.py`, `sabah_hatti.py` | Kendi Türkçe dil modelimiz, damıtma, gece eğitimi sonrası adımlar |
| `rol_egit.py`, `konusmaci_metin_egit.py` | Rol modeli ve metinden konuşmacı modeli |
| `whisper_egit.py` | Whisper'ın telefon sesine ince ayarı |

## Veri üretimi ve hazırlama

| Betik | Ne yapar |
|---|---|
| `uret.py`, `prompts.py`, `senaryo.py`, `sablon_veri.py` | LLM'le ve şablonla etiketli yapay diyalog |
| `donustur.py`, `tekillestir.py`, `yeniden_etiketle.py` | Ham diyalog → BILOU; tekrar ayıklama; güncel kurallarla yeniden etiketleme |
| `kural_v4_duzelt.py`, `kural_v8_duzelt.py`, `kufur_sozluk.py`, `kufur_tamamla.py`, `takviye.py`, `on_etiketle.py` | Etiket düzeltme ve tamamlama |
| `ses_uret.py`, `stt_veri.py`, `stt_bozma.py` | Seslendirme ve ses tanıma hatası taklidi |
| `gercek_indir.py`, `gercek_etiketle.py`, `yodas_ara.py`, `yodas_metin.py`, `youtube_indir.py`, `fleurs_hazirla.py`, `stt_gercek_hazirla.py`, `gercek_olcum_seti.py`, `rol_yapma.py` | Açık gerçek veriden metin ve ses ölçüm setleri |
| `ornek_veri_paketle.py`, `gemini_modeller.py` | Örnek veri paketi; erişilebilen LLM'leri listeleme |
