# Ses Flag Tespiti

Çağrı kayıtlarını metne çevirip içinde **şikâyet, iptal ve küfür** tespit eden sistem.
Flag tespiti için BILOU etiketleme ile kendi modelimizi (BERTurk) eğitiyoruz.
Eğitim verisi LLM ile sentetik olarak üretiliyor.

## Akış

```
LLM → etiketli diyalog (data/raw)  →  BILOU (data/bilou)  →  BERTurk eğitimi
                     ↓ (sonraki adım)
                Piper TTS → ses → Whisper → STT hatalı metin
```

## Backend

`backend/` klasöründe (FastAPI + SQLite/PostgreSQL + Redis Streams, STT: mihu). Ayrıntılar: [backend/README.md](backend/README.md), kararlar: [docs/kararlar.md](docs/kararlar.md)

```bash
cd backend && pip install -r requirements.txt && uvicorn flagapi.api:app --port 8001
```

## Arayüz

`web/` klasöründe (React + Vite + TS). Ayrıntılar: [web/README.md](web/README.md)

```bash
cd web && npm install && npm run dev
```

## Aşama 1: Veri üretimi

```bash
pip install -r requirements.txt
python -m pytest -q tests

# LLM ayarı (OpenAI uyumlu her API olur; varsayılan yerel Ollama)
export LLM_BASE_URL=http://localhost:11434/v1
export LLM_MODEL=qwen2.5:14b
export LLM_API_KEY=ollama

python src/uret.py --adet 20                 # data/raw/diyaloglar.jsonl
python src/donustur.py                       # data/bilou/veri.jsonl + sorunlu.jsonl
```

- `uret.py` kaldığı yerden devam eder; tekrar çalıştırınca yeni diyalogları dosyanın sonuna ekler.
- `sorunlu.jsonl`: LLM'in verdiği flag metni konuşmada birebir bulunamayan sıralar. Eğitime girmez, elle bakılır.

## Aşama 2: Model eğitimi

```bash
pip install torch --index-url https://download.pytorch.org/whl/cu126   # GPU için
pip install -r requirements-egitim.txt

python src/egit.py --veri data/bilou/veri_kontrollu.jsonl --cikti modeller/berturk-v1
python src/onnx_cevir.py modeller/berturk-v1          # model.onnx + model-int8.onnx
python src/hiz_testi.py modeller/berturk-v1 --veri data/bilou/veri_kontrollu.jsonl
python src/tahmin.py modeller/berturk-v1 "aboneliğimi iptal edin" --onnx model-int8.onnx
```

- Veri diyalog bazında bölünür (%80 eğitim, %10 doğrulama, %10 test); aynı diyalog iki kümeye düşmez.
- Ölçüt: `seqeval` ile BILOU şemasında, öbek bazında (strict) F1. Sonuçlar `metrikler.json` içinde.
- Daha küçük bir model denemek için: `--model <huggingface-adı>`.
- `hiz_testi.py`: PyTorch / ONNX fp32 / ONNX int8 için tek cümle gecikmesi, toplu verim ve F1.

## Dosyalar

| Dosya | Görev |
|---|---|
| `etiket_kurallari.md` | Neye SIKAYET / IPTAL / KUFUR denir |
| `src/senaryo.py` | Sektör, müşteri tipi, flag kombinasyonu seçer (tuzak diyaloglar dahil) |
| `src/prompts.py` | LLM prompt'ları |
| `src/uret.py` | LLM'den diyalog üretir |
| `src/bilou.py` | Flag öbeklerini BILOU'ya ve geri çevirir |
| `src/donustur.py` | Ham veriyi eğitim verisine çevirir, rapor verir |
| `src/etiketler.py` | Modelin 13 etiketi (O + B/I/L/U × 3 tür) |
| `src/egit.py` | Flag modelini eğitir ve test eder |
| `src/onnx_cevir.py` | Modeli ONNX'e çevirir, int8'e sıkıştırır, doğrular |
| `src/tahmin.py` | Modeli çalıştırır (`FlagModeli`, backend de bunu kullanacak) |
| `src/hiz_testi.py` | Hız ve doğruluk karşılaştırması |
| `src/degerlendir.py` | Katı + esnek ölçüm, kaçırılan / yanlış alarm / sınır farkı örnekleri |
| `src/uctan_uca.py` | Seslendirilmiş çağrılarla sistemin uçtan uca ölçümü (WER + flag) |
| `src/stt_bicimi.py` | Etiketli metni mihu çıktısı biçimine çevirir |
| `src/ses_uret.py` | Diyalogları çağrı kaydı gibi seslendirir (Seslen TTS, stereo, G.711) + doğru cevap |
| `web/` | Arayüz: Ses Analizi + Veri İnceleme |
| `backend/` | API, kuyruk, ses → kanal → mihu → flag modeli hattı |
| `docs/kararlar.md` | Mimari kararlar ve gerekçeleri |
| `src/gercek_indir.py` | Gerçek insan yazısı veri setlerini indirir |
