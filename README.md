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

## Dosyalar

| Dosya | Görev |
|---|---|
| `etiket_kurallari.md` | Neye SIKAYET / IPTAL / KUFUR denir |
| `src/senaryo.py` | Sektör, müşteri tipi, flag kombinasyonu seçer (tuzak diyaloglar dahil) |
| `src/prompts.py` | LLM prompt'ları |
| `src/uret.py` | LLM'den diyalog üretir |
| `src/bilou.py` | Flag öbeklerini BILOU'ya ve geri çevirir |
| `src/donustur.py` | Ham veriyi eğitim verisine çevirir, rapor verir |
| `web/` | Arayüz: Ses Analizi + Veri İnceleme |
