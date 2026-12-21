# Pilot kılavuzu: gerçek çağrılarla ölçme ve firmaya göre iyileştirme

Bu kılavuz, sistemi firmada ilk kez gerçek çağrılarla denemek isteyen ekip içindir. Pilotun üç amacı var:

1. **Ölçmek:** Sistem firmanın kendi çağrılarında ne kadar doğru? Bütün sayılarımız şimdiye kadar yapay ya da
   herkese açık verilerle ölçüldü.
2. **Flag modelini firmaya uydurmak:** İncelenen çağrılarla flag modeli firmanın sunucusunda güncellenir
   ([firma_ici_ogrenme.md](firma_ici_ogrenme.md)).
3. **Ses tanımayı firmaya uydurmak:** Metni düzeltilen çağrılarla Whisper firmanın sunucusunda ince ayarlanır (K-041).

Hiçbir adımda çağrı sesi ya da metni firmanın dışına çıkmaz. Eğitimler firmanın sunucusunda çalışır; çıkan modeller
de firmada kalır.

## 1. Hazırlık (yönetici)

| Ne | Nerede | Neden |
|---|---|---|
| Sistem kurulu ve çalışıyor | [yonetici_kilavuzu.md](yonetici_kilavuzu.md) | — |
| **Ses dosyalarını sakla: Açık** (yalnız pilot boyunca) | Ayarlar › Veri saklama | Ses tanıma eğitimi sesi ister. Pilot bitince kapatın (bkz. 6. KVKK). |
| Özel türler tanımlı (ör. Rakip firma, Teşekkür) | Kelime Listeleri | Anlamdan bul gerçek çağrıda ölçülecek. Memnuniyet gibi geniş türlerde ipucunu boş bırakın. |
| İnceleyecek kişiler için kullanıcı ("kalite" rolü) | `backend` klasöründe: `..\.venv\Scripts\python.exe -m flagapi.yetki yeni <ad> kalite` | Kim neyi düzeltti kayıtlı kalsın. |

## 2. Çağrı seçimi

- **En az 50 çağrı** (30'u flag modeli güncellemesine yeter; ses tanıma için ~300 düzeltilmiş konuşma sırası gerekir,
  bu da ortalama 40–60 çağrı eder).
- Karışık seçin: şikâyetin yoğun olduğu ve sıradan çağrılar; farklı temsilciler, günler ve saatler; varsa hem stereo
  hem mono kayıt. Yalnız "sorunlu" çağrı seçmek ölçümü yanıltır.
- Çağrıları normal yoldan yükleyin (arayüz ya da toplu klasör).

## 3. İnceleme kuralları (kalite ekibi)

Bir çağrıyı **baştan sona** inceleyin; yarım incelenen çağrı eğitimde kullanılmaz.

| Durum | Ne yapılır |
|---|---|
| Flag doğru | Flag kartında **✓ Doğru** |
| Flag yanlış | **✗ Yanlış** |
| Tür yanlış (şikâyet değil iade) | Kartta **Tür…** |
| Model bir şeyi kaçırmış | **Flag ekle** → metinde ilk ve son kelime → tür |
| Konuşmacı yanlış | Satırın başındaki ad (Müşteri / Temsilci) |
| **Ses tanıma yanlış yazmış** | Satırın solundaki **✎** → duyduğunuzu yazın → Kaydet |

Metin düzeltirken:
- Yalnız **duyduğunuzu** yazın; anlamı düzeltmeyin, cümleyi güzelleştirmeyin ("ya işte şey" de yazılır).
- Duyamadığınız yeri tahmin etmeyin; o satırı düzeltmeyin.
- İsim, numara, adres gibi kişisel bilgiyi yazmanıza gerek yok; yazılan numaralar zaten maskelenir ve o satır
  ses eğitimine alınmaz.
- Kelime sayısı aynı kalırsa satırdaki flag'ler de yeni metne göre güncellenir. Farklıysa flag'ler eski metne göre
  kalır; satırda "Düzeltilmiş" ve "Ses tanıma" iki satır olarak görünür.

## 4. Ölçme (pilotun ilk çıktısı)

> **Komutlar hakkında:** Aşağıdaki komutlar proje klasöründen çalıştırılır ve Windows PowerShell için yazılmıştır
> (`.\.venv\Scripts\python.exe`). Linux'ta `python` ve `/` kullanın. Her komut tek satırdır.

Çalışan sistemin firmadaki gerçek başarısı, incelemeler biter bitmez ölçülür. Eğitim gerektirmez.

    .\.venv\Scripts\python.exe src\guven_olc.py --db
    .\.venv\Scripts\python.exe src\inceleme_aktar.py --cikti data/bilou/firma --test-orani 1.0
    .\.venv\Scripts\python.exe src\karsilastir.py modeller/flag-model-kendi-v8b+modeller/flag-model-kendi-v8c+modeller/flag-model-kendi-v8d+modeller/flag-model-kendi-v8e+modeller/flag-model-kendi-v8f+modeller/flag-model-kendi-v8g --veri data/bilou/firma_test.jsonl --hepsi --olumsuzluk-filtresi

Birinci komut güven yüzdesinin gerçekte ne kadar tuttuğunu, ikincisi tam incelenmiş çağrıları etiketli veriye
çevirir. Üçüncüdeki model yolu çalışan altılı topluluktur (`backend/.env`'deki `FLAG_MODEL_DIR` ile aynı; klasör
yolları tam yazılır).

(`--test-orani 1.0`: incelenen çağrıların hepsi ölçüme; güncelleme için 5. adımda `firma_guncelle.py` kendi
bölmesini yapar.) Sonuçta tür başına F1, cümle düzeyi doğru oranı, yanlış alarm ve kaçırılan sayısı çıkar. Bu sayılar firmaya
"sistem sizde ne kadar doğru" sorusunun cevabıdır; pilot raporuna olduğu gibi girer.

## 5. Firmaya göre iyileştirme

**Flag modeli:** [firma_ici_ogrenme.md](firma_ici_ogrenme.md) adımları (`firma_guncelle.py --kuru`, sonra gerçek
çalıştırma). Rapor KABUL derse yeni model kullanılır; RET derse çalışan model aynen kalır.

**Ses tanıma (Whisper):**

    # 1) düzeltilmiş satırları dışa aktar (%15'i önce/sonra ölçümü için ayrılır)
    .\.venv\Scripts\python.exe src\whisper_firma_veri.py --cikti data/firma_stt
    # 2) ince ayar (ekran kartı gerekir; birkaç saat). Windows'ta --isci 0
    .\.venv\Scripts\python.exe -u src\whisper_egit.py --model modeller/whisper-tel2 --yerel data/firma_stt --adim 800 --cikti modeller/whisper-firma --ct2 --isci 0
    # 3) önce / sonra: ayrılmış çağrılarda kelime hata oranı
    .\.venv\Scripts\python.exe src\whisper_olc.py modeller/whisper-tel2-ct2 modeller/whisper-firma-ct2 --adet 0 --gercek data/firma_stt_olcum --gercek-ad firma

`data/firma*` klasörleri gerçek çağrı sesi içerir; `.gitignore` bunları dışarıda tutar, repoya girmez.

Karar kuralı: yeni model ayrılmış çağrılarda kelime hata oranını **en az 2 puan** düşürüyorsa kullanılır
(`WHISPER_MODEL=whisper-firma-ct2`, backend yeniden başlatılır). Düşürmüyorsa çalışan model kalır; daha çok
düzeltilmiş satırla tekrar denenir.

Başlangıç modeli: ince ayar Whisper'ın eğitilebilir (transformers) biçimini ister; çalışma paketindeki
`whisper-tel2-ct2` yalnız çalıştırma biçimidir.
- Eğitilebilir başlangıç modeli **`modeller/whisper-tel2`** klasörüdür (`model.safetensors`, 1,6 GB): çalışan
  `whisper-tel2-ct2`'nin eğitilebilir hâli. `modeller-v5` sürümünde ayrıca verilir:
  `.\.venv\Scripts\python.exe src\modelleri_indir.py --yalniz whisper-tel2`.
- Yoksa temel Whisper'dan başlanır ve telefon sesine alışma kazancı aynı eğitimde herkese açık gerçek konuşmayla
  (YODAS, CC BY 3.0; whisper-tel2 de böyle eğitildi) yeniden kazanılır:

      .\.venv\Scripts\python.exe -u src\whisper_egit.py --model openai/whisper-large-v3-turbo --yodas-paket 4 --yerel data/firma_stt --adim 2000 --cikti modeller/whisper-firma --ct2 --isci 0

  Önce/sonra karşılaştırması yine çalışan `whisper-tel2-ct2` ile yapılır (aynı karar kuralı).

İlk ölçüm (4. adım) ile iyileştirme sonrası ölçüm aynı tabloda raporlanır: pilotun ikinci çıktısı budur.

## 6. KVKK ve pilotun bitişi

- Pilot bitince **Ses dosyalarını sakla: Kapalı** yapın. Saklama süresi dolan sesler zaten otomatik silinir.
- Eğitim bitince `data/firma_stt` ve `data/firma_stt_olcum` klasörlerini silin; eğitilmiş model sesi içermez.
- Eğitilen modeller (flag ve Whisper) firmanın malıdır ve firmada kalır; ortak modele ya da repoya girmez.

## 7. Pilot raporu şablonu

| Başlık | İçerik |
|---|---|
| Kapsam | Çağrı sayısı, toplam süre, stereo/mono, inceleyen sayısı |
| Çalışan sistemin başarısı | 4. adımın tablosu (tür başına F1, yanlış alarm, kaçırılan); güven ölçümü |
| Ses tanıma | Ayrılmış çağrılarda kelime hata oranı: önce / sonra |
| Flag modeli güncellemesi | `guncelleme_raporu.md` özeti, KABUL / RET |
| Özel türler | Tür başına bulunan / yanlış alarm (inceleme kararlarından) |
| Kapasite | Günlük çağrı hacmi ve [yönetici kılavuzu](yonetici_kilavuzu.md#kapasite-ölçülmüş-18122026) hesabına göre gereken donanım |
| Sonraki adım | Canlıya geçiş, ek inceleme, eşik ayarı |
