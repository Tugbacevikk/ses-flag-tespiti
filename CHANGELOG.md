# Değişiklik günlüğü

## 1.0.0 (25.12.2026)

İlk teslim sürümü. Ayrıntılı gerekçeler `docs/kararlar.md` (K-001 … K-048), ölçümler `docs/olcumler.md`.

### Hat
- Ses → ses tanıma (Whisper, telefon sesine ince ayarlı `whisper-tel2`, işlemcide int8) → konuşmacı/rol (stereo:
  kanal; mono: konuşmacı ayırma + metinden rol modeli + isteğe bağlı temsilci sesi tanıma) → KVKK maskeleme → flag
  modeli (ŞİKAYET, İPTAL, KÜFÜR, İADE; BILOU, kendi eğittiğimiz altılı topluluk, int8 ONNX) → olumsuzluk filtresi →
  kelime listeleri → anlamdan bul (isteğe bağlı, özel türler) → veritabanı.
- Özel flag türleri, aranacak/hariç kelime listeleri (yeniden eğitim gerekmez), çelişen tür kuralı, esnek küfür
  eşleşmesi (tek harf farkı).

### Arayüz
- Ses Analizi: transkript, renkli flag'ler, ses oynatma, ✓ / ✗ / Tür / Flag ekle, konuşmacı ve satır düzeltme, metin
  düzeltme (✎), flag gerekçesi (kaynak · güven).
- Flag Arama (süzgeçler, İncelenecekler, CSV), Kelime Listeleri (önizleme, anlamdan bul ayarı, eski çağrılara uygula),
  Veri İnceleme, Sistem (canlı ayarlar, sağlık, işlem geçmişi).

### İşletim
- FastAPI + Redis Streams kuyruğu + ayrı ses ve flag işçileri + PostgreSQL; Docker Compose, internetsiz kurulum paketi,
  günlük yedek, veritabanı göçleri (Alembic, 0001–0009), Prometheus/Grafana izleme.
- Roller (yönetici, kalite, rapor), işlem geçmişi (denetim), KVKK maskeleme, saklama süreleri, silme talebi.
- Yükleme güvenliği: dosya imzası/içerik/süre/kanal/örnekleme doğrulaması, aynı dosyanın tek analizi (benzersiz
  analiz anahtarı), yeniden deneme beklemesi, erişim logunda sorgu gizleme.
- Firma içi öğrenme: incelenen çağrılarla flag modeli güncelleme (KABUL/RET raporu) ve düzeltilmiş satırlarla
  Whisper ince ayarı; pilot kılavuzu.

### Kalite güvencesi
- 179 backend + 153 betik + 18 arayüz testi; CI'da SQLite ve PostgreSQL üzerinde, bağımlılık açığı ve gizli anahtar
  taraması; log gizlilik testi; katman testi (çalışan sistem eğitim betiklerine bağımlı değil).

### Ölçümler (yapay / herkese açık veri; gerçek çağrı performansı henüz doğrulanmadı)
- Kör test (test3): ŞİKAYET 0,69 · İPTAL 0,83 · KÜFÜR 0,93 · İADE 0,90 (esnek F1), cümle düzeyi %73.
- Ses tanıma, gerçek konuşma + telefon: kelime hatası %36,3 (hazır Whisper %53,2).
- İşlemci (6 çekirdek): saatte ~126 stereo çağrı; yalnız müşteri kanalı ile ~242.

Bilinen sınırlılıklar: README → "Bilinen sınırlılıklar".
