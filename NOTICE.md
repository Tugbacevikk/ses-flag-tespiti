# Atıflar ve lisanslar

Bu deponun kendi kodu MIT lisanslıdır ([LICENSE](LICENSE)). Aşağıdaki bileşenler kendi lisanslarına tabidir.

Bu proje aşağıdaki model, veri ve yazılımları kullanır. Lisansları kaynak belirtmeyi şart koşanlar burada listelenir;
ürün arayüzünde de kısa atıf gösterilir.

## Çalışma anında kullanılan modeller

| Bileşen | Kaynak | Lisans | Not |
|---|---|---|---|
| Ses tanıma (yedek, STT_MOTORU=mihu): mihu turkish-stt-66m-v2 | https://huggingface.co/mihuai/turkish-stt-66m-v2 | mihu Community License | **Powered by mihu.** Yıllık geliri 500.000 USD üzerindeki kuruluşlarda ticari kullanım için ayrı anlaşma gerekir; çıktıları rakip ses modeli eğitmek için kullanılamaz. |
| Konuşmacı bölütleme: pyannote segmentation-3.0 | https://huggingface.co/pyannote/segmentation-3.0 | MIT | sherpa-onnx dönüşümü |
| Konuşmacı gömmesi: WeSpeaker ResNet34 (VoxCeleb) | https://github.com/wenet-e2e/wespeaker | CC BY 4.0 (VoxCeleb verisinden) | |
| Flag modeli (v1–v3) temeli: BERTurk | https://huggingface.co/dbmdz/bert-base-turkish-cased | MIT | kendi dil modelimiz bunun yerine geçecek |
| Ses tanıma (varsayılan, STT_MOTORU=whisper): Whisper large-v3-turbo + kendi telefon ince ayarımız | https://huggingface.co/openai/whisper-large-v3-turbo | MIT | `src/whisper_egit.py`; faster-whisper (MIT) ile çalışır |
| Anlamdan bul (isteğe bağlı, ANLAM_MODELI): GLiNER2.5-Decide-TR | https://huggingface.co/sevket09/GLiNER2.5-Decide-TR | Apache-2.0 | fastino/GLiNER2.5-multi-Decide (mDeBERTa-v3-base, Apache-2.0) üzerine Türkçe ince ayar; model sayfasına göre eğitim verisinde paylaşım-aynı ya da ticari olmayan lisanslı veri yok; kurulum paketinde ağırlıklarıyla (548 MB) dağıtılır |
| sherpa-onnx, ONNX Runtime, Transformers, FastAPI | ilgili depolar | Apache-2.0 / MIT | |

## Eğitim verileri

| Veri | Kaynak | Lisans |
|---|---|---|
| Common Voice 17 Türkçe (düzeltilmiş sürüm) — Whisper telefon ince ayarı | https://huggingface.co/datasets/ysdede/commonvoice_17_tr_fixed (Mozilla Common Voice) | CC0-1.0 · veri yeniden paylaşılmaz, konuşmacı kimliği aranmaz |
| YODAS (Türkçe altyazı + ses) | https://huggingface.co/datasets/espnet/yodas | CC BY 3.0 |
| ISSAI Turkish Speech Corpus (TSC) — Whisper ince ayarında gerçek insan sesi (`--issai-saat`) | https://huggingface.co/datasets/issai/Turkish_Speech_Corpus · Mussakhojayeva vd., "Multilingual Speech Recognition for Turkic Languages", Information 2023 | MIT (Hugging Face) / CC BY 4.0 (ISSAI) |
| Türkçe Vikipedi (dil modeli ön eğitim metni) | https://huggingface.co/datasets/wikimedia/wikipedia | CC BY-SA 4.0 |
| nanelimon şikâyet metinleri | https://huggingface.co/datasets/nanelimon/complaint-classification-dataset | Apache-2.0 |
| OffensEval-TR 2020 | https://huggingface.co/datasets/stefan-it/offenseval2020_tr | CC BY 2.0 |
| Yapay diyaloglar ve etiketler | Gemini API ile üretildi | Google Gemini API kullanım şartları |
| Ek küfür listesi (`backend/kufur_listesi.txt`, uyarlanmış) | https://github.com/ooguz/turkce-kufur-karaliste | CC BY-SA 4.0 (uyarlanan dosya da) |
| Örnek veri sesleri (Release ornek-veri-v1) | Seslen TTS sesleri, https://huggingface.co/seslen-tr | CC BY-SA 4.0 |

## Yalnız ölçümde kullanılan veriler (eğitime girmez)

| Veri | Kaynak | Lisans |
|---|---|---|
| MediaSpeech Türkçe — bağımsız ses tanıma testi (`whisper_olc.py --gercek`) | https://www.openslr.org/108/ (NTR Lab) | CC BY 4.0 |
| FLEURS Türkçe (tr_tr test) — bağımsız ses tanıma testi (`fleurs_hazirla.py`) | https://huggingface.co/datasets/google/fleurs (Google) | CC BY 4.0 |
| lavoir-dialogues-tr — bağımsız metin testi (`lavoir_olc.py`; eğitime girmez) | https://huggingface.co/datasets/moganai/lavoir-dialogues-tr | CC BY 4.0 |

Kendi dil modelimiz (`modeller/kendi-dil-modeli`) yukarıdaki verilerin metinleriyle sıfırdan eğitilmiştir; hazır model
ağırlığı içermez.
