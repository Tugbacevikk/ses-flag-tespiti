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

`npm run dev` sırasında `/api` istekleri `http://localhost:8001`e aktarılır (vite.config.ts; 8000 sesli-asistan-gateway için boş bırakıldı, değiştirmek için web/.env: `BACKEND_URL=...`); backend'i
`backend/README.md`'deki gibi başlatman yeterli. Başka sunucu için `web/.env`: `VITE_API_URL=http://sunucu:8000`.

- Yüklenen dosya her zaman gerçek API'ye gider. Backend yoksa hata gösterilir, sahte sonuç gösterilmez.
- "Örnek çağrıyla dene" backend'siz çalışır ve sonucun üstünde "ÖRNEK" uyarısı çıkar.
- Sağ üstteki rozet backend'in durumunu (ve flag modelinin yüklü olup olmadığını) gösterir.

## API

Uçların listesi `backend/flagapi/api.py` başında; çalışan sunucuda `http://localhost:8001/docs`.
Arayüzün kullandığı akış: `POST /api/calls` → `GET /api/jobs/{is_id}` (bitene kadar) → `GET /api/calls/{id}/transcript`.
Transkriptte her kelime `{metin, bas, bit, etiket}`; flag listesini arayüz BILOU etiketlerinden çıkarır
(temsilci sıraları hariç).
