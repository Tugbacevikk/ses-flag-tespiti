# Backend (FastAPI)

```bash
cd backend
pip install -r requirements.txt
uvicorn flagapi.api:app --port 8000          # http://localhost:8000/docs
python -m pytest -q tests
```

Arayüz geliştirme sunucusu (`web/`, `npm run dev`) `/api` isteklerini otomatik olarak buraya aktarır.

## Modeller

| Ortam değişkeni | Varsayılan | Açıklama |
|---|---|---|
| `MIHU_DIR` | `modeller/turkish-stt-66m-v2` | mihu STT (encoder/decoder/joiner .onnx + tokens.txt). Gateway'deki kopya kullanılabilir |
| `STT_MOTORU` | `mihu` | `yok`: model olmadan (metin üretmez, test için) |
| `FLAG_MODEL_DIR` | `modeller/flag-model` | `src/egit.py` çıktısı. Yoksa sistem çalışır ama flag üretmez |
| `FLAG_ONNX` | `model-int8.onnx` | boş: PyTorch ile çalışır |

## Diğer ayarlar

| Değişken | Varsayılan | |
|---|---|---|
| `DB_URL` | `sqlite:///veri/flagapi.db` | PostgreSQL: `postgresql+psycopg://...` |
| `DEPO_DIR` | `veri/sesler` | yüklenen ses dosyaları |
| `REDIS_URL` | (boş) | verilirse Redis Streams + ayrı worker (`python -m flagapi.isci`) |
| `ISCI_SAYISI` | 2 | Redis'siz modda aynı anda işlenen çağrı |
| `STT_IS_PARCACIGI` | 2 | mihu'nun kullandığı çekirdek |
| `KANAL_ROLLERI` | `MUSTERI,TEMSILCI` | stereo kayıtta sol, sağ kanal |
| `MONO_ROL` | `BILINMIYOR` | tek kanallı kayıtta konuşmacı |
| `MAX_DOSYA_MB` | 200 | |

## Akış

```
POST /api/calls → dosya diske + çağrı/iş kaydı → kuyruk
   worker: ses oku (kanallar ayrı) → stereo mu? → kanal başına enerji VAD → mihu (kelime + zaman)
           → sıralar zamana göre → flag modeli (BILOU) → temsilci etiketleri O → flag'ler → veritabanı
GET /api/jobs/{id} ile durum, bitince GET /api/calls/{id}/transcript
```

Kararlar ve gerekçeleri: [../docs/kararlar.md](../docs/kararlar.md)
