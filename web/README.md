# Ses Flag Tespiti — Arayüz

React + Vite + TypeScript.

```bash
npm install
npm run dev      # http://localhost:5173
npm test         # BILOU yardımcı fonksiyon testleri
npm run build    # dist/
```

## Ekranlar

- **Ses Analizi:** Ses dosyası yükle → transkript, renkli flag'ler, zaman çizelgesi, flag listesi, JSON indir.
  Flag'e tıklayınca ses o saniyeye atlar.
- **Veri İnceleme:** `data/bilou/veri.jsonl` (src/donustur.py çıktısı) aç → LLM etiketlerini kontrol et/düzelt →
  `*_kontrollu.jsonl` olarak indir. Satırlara `"kontrol": true` eklenir.
  Kısayollar: sürükle = seç, `1` Şikâyet, `2` İptal, `3` Küfür, `0` temizle, `Enter` onayla ve sonraki, `←` `→` gez.

## Backend'e bağlama

`VITE_API_URL` tanımlı değilse **demo modu** çalışır (örnek sonuç). Backend hazır olunca `web/.env`:

```
VITE_API_URL=http://localhost:8000
```

## API sözleşmesi

`POST /api/analiz` — `multipart/form-data`, alan adı: `dosya`

Cevap (`src/types.ts > AnalizSonucu`):

```json
{
  "dosya": "musteri_0412.wav",
  "sure": 88.4,
  "siralar": [
    {
      "konusmaci": "MUSTERI",
      "bas": 8.1,
      "bit": 12.6,
      "kelimeler": [
        { "metin": "internetim", "bas": 9.2, "bit": 9.8, "etiket": "I-SIKAYET" }
      ]
    }
  ]
}
```

- `bas`/`bit` saniye cinsinden (Whisper `word_timestamps=True`).
- `etiket` modelin verdiği BILOU etiketi. Flag listesini arayüz bu etiketlerden kendisi çıkarır,
  backend ayrıca flag listesi göndermek zorunda değil.
- `konusmaci`: diarization yoksa `SPEAKER_00` gibi değerler de olur; arayüz `MUSTERI`/`TEMSILCI` dışındakileri olduğu gibi gösterir.
- Backend farklı porttaysa FastAPI'de CORS açılmalı (`CORSMiddleware`, `allow_origins=["http://localhost:5173"]`).
