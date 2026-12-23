# Ses Flag Tespiti

[![testler](https://github.com/Tugbacevikk/ses-flag-tespiti/actions/workflows/testler.yml/badge.svg)](https://github.com/Tugbacevikk/ses-flag-tespiti/actions/workflows/testler.yml)

Çağrı merkezi kayıtlarını metne çevirip müşteri sözlerinde **şikâyet, iptal isteği, küfür ve iade isteği** geçen yerleri
**kelime düzeyinde** işaretleyen (flag) sistem. Ekran kartı gerekmez; analiz, işlemcide kaydın kendi süresinden kısa sürer.

- **Flag modeli tamamen bizim:** Türkçe dil modeli (60,4 M parametre) sıfırdan eğitildi; flag modeli onun üstüne
  BILOU etiketlemeyle, LLM ile üretilip kurallarla etiketlenmiş çağrı diyaloglarından eğitildi.
- **Ses tanıma:** açık kaynak Whisper large-v3-turbo, telefon hattını taklit eden bozmayla Common Voice Türkçe üzerinde
  ince ayarlı (`whisper-tel`): telefon sesinde hata %63,9 → %43,3; sonra gerçek konuşmayla (YODAS) ikinci tur (`whisper-tel2`, K-030): gerçek konuşma + telefon hattında hata %44,0 → %36,3.
- **Konuşmacı:** stereo kayıtta kanal = kişi; mono kayıtta konuşmacı ayırma + rol modeli (kim müşteri, kim temsilci);
  isteğe bağlı temsilci ses örnekleriyle rol sesten tanınır.
- **Kelime listeleri (yeniden eğitim yok):** şirket arayüzden kendi ifadelerini ve kendi flag türlerini (ör. "Rakip
  firma") ekler; liste modelin üstünde ayrı bir katmandır, değişiklik hemen geçerli.
- **Uygulama:** FastAPI + kuyruk + veritabanı, inceleme arayüzü, flag arama, toplu işleme, Docker ile tek komutta kurulum.

```
ses (wav/mp3/…) → whisper-tel2 (metin + kelime zamanları) → [mono ise] konuşmacı ayırma + rol → kişisel veri maskeleme
                → flag modeli (v8b…v8g altılı topluluk, önceki satırla bağlamlı) → küfür sözlüğü → kelime listeleri
                → veritabanı → arayüz / CSV / API
```

Ölçümler: [docs/olcumler.md](docs/olcumler.md) · Kararlar ve gerekçeleri: [docs/kararlar.md](docs/kararlar.md) ·
Etiketleme kuralları: [etiket_kurallari.md](etiket_kurallari.md) · Kod lisansı: [MIT](LICENSE) · Model, veri ve kütüphane lisansları: [NOTICE.md](NOTICE.md)

## Kurulum (yerel, Windows / Linux)

Python 3.11+ (3.12 önerilir), Node.js 20+ (arayüz) ve mp3/m4a/amr dosyaları için ffmpeg gerekir
(Windows: `winget install Gyan.FFmpeg`; yalnız .wav kullanılacaksa gerekmez). Ekran kartı gerekmez.

Windows PowerShell (her satırı ayrı çalıştır; PowerShell 5.1 `&&` kabul etmez):

```powershell
git clone https://github.com/Tugbacevikk/ses-flag-tespiti
cd ses-flag-tespiti
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe src/modelleri_indir.py      # ~1,3 GB: kendi modellerimiz (GitHub Release) + konuşmacı ayırma
```

Linux / macOS:

```bash
git clone https://github.com/Tugbacevikk/ses-flag-tespiti && cd ses-flag-tespiti
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
python src/modelleri_indir.py
```

`backend/.env` dosyası (yollar `modelleri_indir.py` çıktısında yazar):

```
FLAG_MODEL_DIR=flag-model-kendi-v8b+flag-model-kendi-v8c+flag-model-kendi-v8d+flag-model-kendi-v8e+flag-model-kendi-v8f+flag-model-kendi-v8g
DIARIZASYON_SEGMENT=<kök>/modeller/diarizasyon/sherpa-onnx-pyannote-segmentation-3-0/model.onnx
DIARIZASYON_GOMME=<kök>/modeller/diarizasyon/wespeaker_en_voxceleb_resnet34.onnx
DIARIZASYON_KISI=2
# WHISPER_CIHAZ=cpu   # varsayılan auto: ekran kartı (CUDA) varsa onu kullanır; işlemci hızını ölçmek için cpu
```

Çalıştırma (iki ayrı pencere; Windows'ta komutları satır satır yaz):

```powershell
# 1. pencere: API (8000'i kullanma)
cd backend
..\.venv\Scripts\python.exe -m uvicorn flagapi.api:app --port 8001 --timeout-keep-alive 120

# 2. pencere: arayüz → http://localhost:5173
cd web
npm install
npm run dev
```

API başka bir portta çalışıyorsa (ör. 8002) arayüz için `web/.env` dosyasına `BACKEND_URL=http://localhost:8002` yaz.

Doğrulama: `curl http://localhost:8001/api/saglik` → `model_surumu` içinde `flag-model-kendi-v8b+flag-model-kendi-v8c+flag-model-kendi-v8d+flag-model-kendi-v8e+flag-model-kendi-v8f+flag-model-kendi-v8g`,
`stt_motoru` `whisper:whisper-tel2-ct2` olmalı.

## Kılavuzlar

- [Kullanıcı kılavuzu](docs/kullanici_kilavuzu.md): arayüz, inceleme, flag arama, kelime listeleri, anlamdan bul.
- [Değişiklik günlüğü](CHANGELOG.md): sürüm 1.0.0 içeriği.
- [Yönetici kılavuzu](docs/yonetici_kilavuzu.md): kurulum (internetli / internetsiz), kullanıcılar, güncelleme, yedek, ölçekleme, sorun giderme.

## Docker ile kurulum (sunucu)

alıcı (klasör izler) / web (nginx) → API → Redis Streams kuyruğu → işçi × N → PostgreSQL. Modeller imaja girmez; `MODELLER_DIR` klasörü
salt okunur bağlanır. Yerelde 8001'de uvicorn çalışıyorsa önce onu kapat (aynı port).

```
python src/modelleri_indir.py    # Windows: .\.venv\Scripts\python.exe src\modelleri_indir.py
copy .env.docker.ornek .env      # POSTGRES_SIFRE, MODELLER_DIR (ve sunucuda API_ANAHTARI) yaz
docker compose up -d             # hazır imajlar (ghcr.io); kaynaktan derlemek için: docker compose up -d --build
docker compose exec api python -m flagapi.kontrol   # sistem kontrolü: ✓ / ! / ✗ ve ne yapılacağı
docker compose up -d --scale isci=4 --scale isci-hafif=1   # yük artınca ses işçisi sayısı (WHISPER_IS_PARCACIGI'yı işçi başına çekirdeğe indir)
```

- **İnternetsiz sunucu:** internete bağlı bir makinede `python deploy/paket_hazirla.py` → `dist/kurulum/ses-flag-<sürüm>/`
  (imajlar + modeller + kur betikleri) hedefe kopyalanır, orada `sh kur.sh` ya da `kur.ps1`. Güncelleme aynı yolla;
  betik önce veritabanı yedeği alır. Ayrıntı: [docs/yonetici_kilavuzu.md](docs/yonetici_kilavuzu.md).
- **HTTPS:** sertifikayı `sertifika/`'ya koyup `docker compose -f docker-compose.yml -f docker-compose.https.yml up -d`
  (ayrıntı: yönetici kılavuzu, "HTTPS ve güvenli çalışma"). Backend container'ları uygulamayı kök olmayan kullanıcıyla çalıştırır.
- **Veritabanı sürümü:** açılışta kendiliğinden güncellenir (Alembic, `flagapi/gocler.py`); elle:
  `python -m flagapi.gocler durum | yukselt`.
- **Ayarları taşıma:** Kelime Listeleri → "Ayarları taşı" (özel türler + listeler tek JSON; test → canlı).

Not: PostgreSQL şifresi hacim ilk oluşturulurken kaydedilir. Sonradan `.env`'deki `POSTGRES_SIFRE` değişirse API/işçi
"password authentication failed" verir; hacmi silmeden eşitlemek için:
`docker compose exec postgres psql -U flag -d flag -c "ALTER USER flag WITH PASSWORD '<.env'deki POSTGRES_SIFRE>'"`
(PowerShell ve Linux'ta aynı), ardından `docker compose restart api isci isci-hafif alici yedek`.

Arayüz: http://localhost:8080 · Sağlık: `curl http://localhost:8001/api/saglik` (Redis modunda `ayar` ve `son_analiz`).

## İşletim: yedek, izleme, ölçekleme

- **Yedek:** Docker'da `yedek` servisi her gün PostgreSQL yedeği alır (`./yedekler`, son 14). Elle:
  `python -m flagapi.yedek al | liste | geri-yukle <dosya>` (backend klasöründen; SQLite ve PostgreSQL).
- **İzleme:** `GET /api/metrics` (Prometheus biçimi: çağrı/flag sayıları, kuyruk, canlı işçi, son 100 analizin RTF'si,
  istek sayısı/süresi/hata). Hazır Prometheus + Grafana panosu: `docker compose --profile izleme up -d` →
  http://localhost:3000 (önce `docker/izleme/prometheus.yml`'e "rapor" rolünde bir anahtar yaz).
- **İşçi sağlığı:** Redis modunda her işçi 60 sn'lik canlılık kaydı yeniler; `/api/saglik` ve metrikler canlı işçi
  sayısını gösterir. Çöken işçinin işi 2 dk sonra başka işçiye geçer; başarısız iş 3 kez denenir, sonra ölü mektup akışına.
- **Öncelik:** yüklemede `oncelik=yuksek` (API formu) ya da `toplu_isle.py --oncelik yuksek` → kuyrukta öne geçer.
- **Ölçekleme ve mimari (K-033):** API hiçbir modeli çalıştırmaz; yükleme ve ağır işler Redis kuyruğuna gider.
  İşçiler iki aşamaya ayrıdır: **ses işçisi** (`isci`, `ISCI_ASAMA=stt`: ses → metin, ağır) ve **hafif işçi**
  (`isci-hafif`, `ISCI_ASAMA=hafif`: flag aşaması + arka plan görevleri: yeniden flag'leme, listeleri uygulama, anlam
  önizleme). Ayrı ölçeklenir: `docker compose up -d --scale isci=4 --scale isci-hafif=1` (her ses işçisi
  `STT_IS_PARCACIGI` çekirdek kullanır). Görevlerin durumu `GET /api/gorevler/{id}`; ilerleme veritabanındadır
  (yeniden başlatmaya dayanır, birden çok API kopyası aynı durumu görür). Darboğaz ölçümü:
  `python src/yuk_testi.py <ses klasörü> --adet 40 --esz 8 --arayuz` (yük sırasında arayüz uçlarının cevap süresi).

## Kullanım

- **Arayüz → Ses Analizi:** dosya yükle; transkript, renkli flag'ler, saniyeye tıklayınca ses. Her flag ✓ / ✗ / Tür ile
  işaretlenir, kaçan flag "Flag ekle" ile eklenir (seçilen kelimeler aynı yerden bütün çağrılar için kelime listesine de eklenir), satırın konuşmacısı değiştirilebilir. İncelemeler veritabanına
  yazılır; `python src/gercek_olc.py` gerçek çağrılarda kesinlik/yakalama hesaplar. Modelin emin olmadığı flag'ler
  etikette "?" ile, ses tanımanın emin olmadığı kelimeler noktalı altçizgiyle gösterilir (`DUSUK_GUVEN`, `STT_DUSUK_GUVEN`).
- **İncelemeden eğitime:** `python src/inceleme_aktar.py` tamamen incelenmiş gerçek çağrıları eğitim (%80) ve gerçek
  altın test (%20, çağrı düzeyinde kalıcı ayrım) dosyalarına yazar → `egit.py --ek-egitim`, `karsilastir.py --veri`.
- **Firma içi öğrenme:** `python src/firma_guncelle.py --mevcut <FLAG_MODEL_DIR> --cikti <yeni klasör>` incelenmiş
  çağrılarla modeli firmanın sunucusunda günceller; eskisiyle karşılaştırır, yalnız KABUL çıkarsa geçiş değeri verir.
  Güven yüzdesinin ne kadar tuttuğu: `python src/guven_olc.py`. Ayrıntı: [docs/firma_ici_ogrenme.md](docs/firma_ici_ogrenme.md).
- **Pilot (gerçek çağrılarla ölçme, firma içi flag ve ses tanıma eğitimi):** [docs/pilot_kilavuzu.md](docs/pilot_kilavuzu.md).
  Ses tanımanın yanlış yazdığı satır arayüzde ✎ ile düzeltilir; düzeltmeler firmanın sunucusunda Whisper ince ayarının
  verisidir (`src/whisper_firma_veri.py`, `whisper_egit.py --yerel`).
- **Arayüz → Flag Arama:** bütün çağrılarda tür, sözde geçen metin, dosya adı, konuşmacı, konu, kaynak (model /
  kelime listesi / anlamdan / küfür sözlüğü) ve tarihle flag arar
  ("İncelenecekler" kutusu: modelin güveni düşük ve henüz kimsenin bakmadığı flag'ler, en az emin olunan önce);
  satıra tıklayınca çağrı açılır, sayfa CSV olarak indirilebilir (API: `GET /api/ara`).
- **Arayüz → Kelime Listeleri (yeniden eğitim gerekmez):** her türe "aranacak" ifadeler (geçerse flag eklenir, yalnız
  modelin flag vermediği yere) ve "hariç tutulacak" ifadeler (geçerse o türdeki flag kalkar) eklenir; şirket kendi flag
  türünü de tanımlar (ör. "Rakip firma": ad, renk, müşteride / temsilcide / ikisinde). Değişiklik yeni analizlerde
  hemen geçerli; "Eski çağrılara uygula" bitmiş, incelenmemiş çağrılara uygular (ilerleme çubuğu; atlanan incelenmiş
  çağrılar listelenir ve tek tek yeniden flag'lenebilir). Uzun liste `.txt`/`.csv` dosyasından (her satıra bir ifade) ya
  da virgülle ayrılarak tek seferde eklenir; hazır örnekler [ornek_listeler/](ornek_listeler/). İfade yazarken
  **önizleme** kayıtlı çağrılarda kaç kez geçtiğini ve örnek cümleleri gösterir; her ifadenin yanında eşleşme sayısı,
  türün altında **listeden flag'lenen çağrılar** tablosu (tıklayınca çağrı açılır) vardır. Ses Analizi'nde seçilen
  kelimeler de "Flag ekle" ile listeye eklenir. Listeden gelen flag "· liste" ile görünür. Eşleşme: büyük/küçük
  harf ve Türkçe harf farkı yok, ≥4 harfli kelimeler ekli hâliyle de eşleşir; liste eş anlamlı bulmaz (K-029; bunun
  için aşağıdaki "Anlamdan bul").
  Yazma yalnız yönetici rolüyle. API: `GET/POST /api/flag-turleri`, `PATCH/DELETE /api/flag-turleri/{kod}`,
  `GET/POST /api/listeler`, `POST /api/listeler/toplu`, `GET /api/listeler/onizle`, `GET /api/listeler/sayilar`,
  `DELETE /api/listeler/{id}`, `POST /api/listeler/uygula` (durum: `GET` aynı yol), `GET /api/ara?kaynak=liste`.
- **Anlamdan bul (isteğe bağlı, K-031):** özel türe tek cümlelik bir **tanım** yazılır (ör. "Müşteri başka bir firmaya
  geçmekten söz ediyor"); hazır karar modeli GLiNER2.5-Decide-TR, listede yazmayan söyleyişleri de bulur ("rakibinize
  gidiyorum", "numara taşıma başvurusu yaptım"). Doğrulamada listede olmayan 30 söyleyişin 26–30'unu buldu, liste hiçbirini
  ([docs/gliner_deneme.md](docs/gliner_deneme.md)). Yalnız özel türlerde çalışır (ana dört türde bizim model belirgin
  daha iyi), flag "· anlam" ile görünür, Flag Arama'da kaynak "Anlamdan" ile süzülür; hariç listesi bunlara da uyar.
  **İpucu kelimeleri** (önerilir; virgülle seçenekler, "+" ile gruplar, ör. "başka, rakip, diğer + geç, git, taşı"):
  doluysa anlam flag'i yalnız her gruptan en az bir kelimenin geçtiği cümlede, o kelimelerin olduğu bölüme konur (orada
  model başka bir tür bulduysa o flag kalan kısmıyla sürer).
  **Kaydetmeden ayarlama:** tanım kutusunda **İpucu öner** (kelime listesinden "isim kökleri + fiil kökleri" önerir),
  **Önizle** (son çağrılarda bulunacak cümleleri tamamıyla, ipucu kelimeleri kalın ve olasılıklarıyla; eşiğin biraz
  altında kalanlar ve her eşikte kaç cümle bulunacağı) ve türe özel **eşik**. API: `POST /api/anlam/onizle`,
  `GET /api/flag-turleri/{kod}/ipucu-oner`, türde `anlam_esik` (0 → genel eşik). Hazır model öfkeli/kısa cümleleri ("hadi ya") de gitme niyeti sanıyor; ipucu
  olmadan elle bakılan 46 anlam flag'inin yalnız ~%20'si doğruydu.
  İşlemcide cümle başına ~0,2 sn, yalnız türün arandığı konuşmacının cümlelerinde. Açmak için:
  `pip install torch --index-url https://download.pytorch.org/whl/cpu` + `pip install -r backend/requirements-anlam.txt`,
  modeli indir (`hf download sevket09/GLiNER2.5-Decide-TR --local-dir modeller/gliner-decide-tr`) ve
  `ANLAM_MODELI=modeller/gliner-decide-tr` (Docker: `.env`'de `ANLAM=1` + `ANLAM_MODELI=/modeller/gliner-decide-tr`, imajı
  yeniden kur). Model yerelde çalışır, metin dışarı gitmez.
- **Gelen kayıtlar klasörü (alıcı servis):** santralin/SFTP'nin kayıt bıraktığı klasörü izler, yeni ses dosyalarını
  kendiliğinden yükler; yüklenen dosya silinir (`SES_SAKLA=evet` ise `islendi/<tarih>/` altına taşınır), bozuklar `hatali/`ye gider. Yerelde:
  `cd backend; ..\.venv\Scripts\python.exe -m flagapi.alici --klasor D:\gelen_kayitlar`; Docker'da `alici` servisi (`GELEN_DIR_HOST`).
- **Toplu işleme:** `python src/toplu_isle.py D:\kayitlar` → klasördeki bütün sesleri işler, sonuçlar veritabanında ve
  `D:\kayitlar\flag_sonuclari\cagrilar.csv` + `flagler.csv` (Excel'de açılır).
- **API:** `POST /api/calls` (yükle) · `GET /api/calls/{id}` · `/transcript` · `/flags` · `POST /api/calls/{id}/flagle`
  (yeni modelle yeniden flagle) · `GET /api/ara` (flag arama) · `POST /api/reviews` · `GET /api/reports/summary` · `GET /api/saglik`.

Desteklenen ses: wav, mp3, flac, ogg, opus, m4a, aac, amr, webm, wma, 3gp, mp4 (en çok 200 MB). Stereo kayıtta varsayılan
sol kanal müşteri, sağ kanal temsilci (`KANAL_ROLLERI`); iki kanal birbirinin kopyasıysa mono sayılır.

## Önemli ayarlar (`backend/.env` ya da ortam değişkeni)

| Ayar | Varsayılan | Anlamı |
|---|---|---|
| `FLAG_MODEL_DIR` | `modeller/flag-model` | Flag modeli; `a+b` iki modelin topluluğu; yalnız ad verilirse `modeller/` altında aranır |
| `STT_MOTORU` | `whisper` | `whisper` · `mihu` · `yok` |
| `WHISPER_MODEL` | `modeller/whisper-tel2-ct2` (yoksa `whisper-tel-ct2`, o da yoksa large-v3-turbo) | faster-whisper model klasörü |
| `WHISPER_CIHAZ` | `auto` | `auto` (ekran kartı varsa onu kullanır) · `cpu` · `cuda`. İşlemcide stereo çağrı RTF ~0,4–0,7, ekran kartında ~0,06 |
| `WHISPER_IS_PARCACIGI` | `0` (bütün çekirdekler) | Ses tanımanın kullandığı işlemci çekirdeği; Docker'da işçi sayısı artarsa işçi başına çekirdeğe indir |
| `WHISPER_ISIN` | `2` | beam: 5 biraz daha doğru, daha yavaş |
| `DIARIZASYON_KISI` | `0` | mono kayıtta konuşmacı sayısı; `2` aynı doğrulukta 2 kat hızlı |
| `KANAL_ROLLERI` | `MUSTERI,TEMSILCI` | stereo kanal → rol |
| `ANLAM_MODELI` | boş (kapalı) | anlamdan bul modeli: klasör ya da `sevket09/GLiNER2.5-Decide-TR`; `requirements-anlam.txt` gerekir |
| `ANLAM_ESIK` | `0.9` | anlamdan bulunan flag için en düşük olasılık (düşürünce daha çok bulur, daha çok yanlış alarm; [docs/gliner_rakip.md](docs/gliner_rakip.md)) |
| `ANLAM_YONTEM` | `ayri` | `ayri`: her tür kendi olasılığıyla · `yaris`: türler ve "hiçbiri" yarışır (doğrulamada daha çok alarm verdi) |
| `DB_URL` | SQLite `veri/flagapi.db` | `postgresql+psycopg://…` |
| `REDIS_URL` | — | verilirse ayrı işçi süreçleri (`python -m flagapi.isci`) |
| `OLUMSUZLUK_FILTRESI` | `1` | "iptal etmek istemiyorum", "şikayetim yok" gibi cümlelerden model flag'ini kaldıran kural filtresi (src/olumsuzluk.py); `0` kapatır |
| `ISCI_ASAMA` | `hepsi` | işçinin aşaması: `stt` (ses → metin), `hafif` (flag + görevler), `hepsi` |
| `API_ANAHTARI` / `OKUR_ANAHTARI` | — | tam yetki / yalnız okuma; tanımsızsa API açık (yalnız geliştirme) |
| `KULLANICILAR` | boş | Kullanıcılar ve roller: `ad:sha256:<özet>:rol;...` (rol: `yonetici` / `kalite` / `rapor`). Yeni kullanıcı: `python -m flagapi.yetki yeni ayse kalite` (backend klasöründen). Boşsa `API_ANAHTARI` (yönetici) / `OKUR_ANAHTARI` (rapor) |
| `ISTEK_SINIRI` / `YUKLEME_SINIRI` | `600` / `120` | Dakikada istek sınırı (kullanıcı ya da IP başına; 0 = sınırsız); aşılırsa 429 + `Retry-After` |
| `DUSUK_GUVEN` / `STT_DUSUK_GUVEN` | `0.7` / `0.5` | Bu güvenin altındaki flag "?" ile işaretlenir ve "İncelenecekler"e düşer; STT'de emin olunmayan kelime altçizgili |
| `TEMSILCI_SESLERI` / `TEMSILCI_SES_ESIK` | boş / `0.5` | Mono kayıtta temsilci sesini TANIMA: klasörde temsilci başına ses örneği (`ayse.wav` ya da `ayse/*.wav`, 15–60 sn). Sesi benzeyen küme temsilci, diğeri müşteri; temsilcinin adı çağrıya yazılır. Docker'da `./temsilci_sesleri` klasörü. Ses örneği biyometrik veridir: rıza + şirket onayı, repoya girmez |
| `KUFUR_ESNEK` | `1` | KÜFÜR listesinde bir harf farkla eşleşme (ses tanımanın bozduğu küfür: "sktir", "oruspu"); olağan kelimeler flag modelinin sözlüğüyle ayrılır (K-039). Ayarlar sayfasından da açılır |
| `YENIDEN_BEKLEME_SN` | `5` | Başarısız işin yeniden denenmeden önce beklemesi: 5 → 10 → 20 sn … (en fazla 60). Deneme sayısı `MAX_DENEME` |
| `MAX_SURE_DK` | `120` | En uzun çağrı (dakika). Daha uzun ses yüklemede reddedilir (413); ses çözme de bu süreyle sınırlı. Ayarlar sayfasından da değişir |
| `TEMSILCI_KANALI_ATLA` | `0` | Stereo kayıtta temsilci kanalını yazıya çevirme (işlemcide ölçülen: saatte 126 → 242 çağrı, 1,9 kat; temsilcinin küfrü bulunmaz). Ayarlar sayfasından da açılır |
| `KUFUR_SOZLUK` / `KUFUR_LISTESI` | `1` / `backend/kufur_listesi.txt` | Yerleşik küfür kökleri ilk kurulumda (göç 0002) KÜFÜR türünün kelime listesine eklenir; arayüzden yönetilir (K-035). `KUFUR_SOZLUK=0` ile kurulursa eklenmez. Eski ek dosya varsa açılışta listeye aktarılır, sonra silinebilir |
| `SES_SAKLA` | `hayir` | Ses dosyası saklansın mı: `hayir` → analiz bitince silinir, yalnız sonuç (maskeli metin, flag'ler) kalır |
| `SES_SAKLAMA_GUN` / `METIN_SAKLAMA_GUN` | `30` / `365` | KVKK saklama süresi; ses süresi yalnız `SES_SAKLA=evet` iken (0 = süresiz). Ayarlar sayfasından da değişir |

## Sonuçlar (özet)

| Ölçüm | Sonuç |
|---|---|
| Flag modeli, **son kör test** (altın test3, hiçbir ayarda kullanılmadı, esnek F1; altılı, 21.12) | ŞİKAYET 0,69 · İPTAL 0,83 · KÜFÜR 0,93 · İADE 0,90 · cümle düzeyi %73 |
| Flag modeli, elle etiketli geliştirme testi (altın test2, esnek F1; 10.12 modeli) | ŞİKAYET 0,82 · İPTAL 0,85 · KÜFÜR 1,00 · İADE 0,90 |
| Ses tanıma, gerçek konuşma + telefon hattı (kelime hatası) | hazır Whisper %53,2 → whisper-tel %45,4 → whisper-tel2 %36,3 |
| Flag modeli, Whisper'dan geçmiş metin | ŞİKAYET 0,76 · İPTAL 0,83 · KÜFÜR 0,77 · İADE 0,85 |
| Uçtan uca, yapay ses, 30 görülmemiş çağrı | çağrı düzeyinde şikâyetli 23/23 bulundu; küfür ve iade kaçmadı |
| Mono kayıtta rol (29 yapay çağrı, temsilci sesi tanımayla) | doğru rol %96,7 → %100 · yanlış kişiye yazılan flag 3 → 0 |
| Hız (ekran kartsız) | gerçek mono çağrı RTF 0,31–0,54 (i5-11400H) · yapay stereo çağrı RTF 0,62–0,70 (Docker, 12 çekirdek) · flag modeli 0,15 sn/çağrı · ekran kartıyla (RTX 3050 Ti) stereo RTF ~0,06 |

**Bu sonuçların hepsi yapay ya da herkese açık veriyle ölçüldü; gerçek çağrı performansı henüz bağımsız olarak
doğrulanmadı.** Ölçüm yolu: [docs/pilot_kilavuzu.md](docs/pilot_kilavuzu.md). Ayrıntı ve tablolar:
[docs/olcumler.md](docs/olcumler.md).

## Bilinen sınırlılıklar

| Konu | Durum | Ne yapılır |
|---|---|---|
| **Gerçek çağrıyla ölçüm yok** | Eğitim verisi yapay (LLM şablonları + herkese açık konuşma); bütün başarı sayıları yapay/açık veride | Pilot: 50+ çağrı incelenir, `karsilastir.py` ile firma verisinde ölçülür (pilot kılavuzu 4. adım) |
| Ses tanıma hatası | Gerçek konuşma + telefon hattında kelime hatası ~%36 (whisper-tel2); ağır gürültüde ~%44. Kelime bozulunca flag kaçabilir | Firma içi Whisper ince ayarı (düzeltilmiş satırlarla); gürültü giderme denendi, kazandırmadı |
| Dolaylı / alaycı şikâyet | Kaçırılanların çoğu: "beni kandırıyorsunuz", "sıra uzun" gibi sitem ve alay | İnceleme ekranında "Flag ekle"; firma verisiyle model güncellemesi |
| Övgü bazen ŞİKAYET | Yapay 40 övgü cümlesinin 5'i ŞİKAYET işaretlendi | Övgü örnekleri hazır (şablon v10), sonraki eğitimde |
| Bekleyen iade/iptal | "İadem hâlâ yapılmadı" türü talepler 22 yapay örnekten 15'inde doğru türde | Sonraki eğitim; incelemede "Tür…" |
| KÜFÜR'de yazım bozulması | Liste tek harf farkı yakalar ("sktir"); daha bozuk yazım ve az örnek (test3'te 6) | KÜFÜR listesine firma ifadeleri eklenebilir |
| Aynı küfür iki flag | Liste ve modelin yan yana bulduğu küfür iki ayrı flag sayılabilir ("oruspu" + "çocukları") | Çağrı yine KÜFÜR'lü; sayılar flag düzeyinde biraz şişer |
| Mono kayıtta konuşmacı | 2'den fazla kişi ya da iç içe konuşma ayırmayı şaşırtabilir | Stereo kayıt önerilir; satır başından rol düzeltilir |
| Kelime listesi | Yalnız yazılan ifadeyi bulur; farklı söyleyiş için "anlamdan bul" (tanımlı özel tür) ya da model eğitimi | — |
| Bir kelime tek tür | Her kelimenin tek etiketi var: özel tür (liste / anlamdan bul) model flag'iyle aynı kelimelerde duramaz. Fatura itirazı denemesi (24 yapay konuşma): çağrı düzeyinde 17 çağrının 14'ü, yanlış çağrı 0; cümle düzeyinde kesinlik 0,94, duyarlılık 0,57 — kaçanların çoğu ŞİKAYET olarak görünür (K-052) | v1.1: özel türler için ayrı etiket katmanı (model flag'iyle üst üste binebilir) |
| Özel türler gerçek çağrıda | Fatura itirazı ve Rakip firma yalnız yapay konuşmalarla ölçüldü; gerçek çağrılarda 20'şer örneklik D/X kontrolü teslimden sonra | Flag Arama › tür + kaynak "Anlamdan", D/X; `src/gercek_olc.py` |
| Uzun çağrı | 30 dakikalık çağrı denendi: tek parça işlenir, bellek çağrı boyunca ~0,9 GB yükselip geri döner (sızıntı yok); 120 dakikadan uzun ses reddedilir (`MAX_SURE_DK`) | — |
| İnternetsiz kurulum paketi | 23.12'de Windows + Docker Desktop'ta baştan sona denendi (anlamdan bul dahil, 4,7 GB): kurulum 85 sn, kontrol 16/16, örnek çağrı doğru flag'lendi. Linux'ta (`kur.sh`) yalnız Docker Compose ile denendi | — |
| Kapasite (ekran kartısız) | 6 çekirdekte saatte ~126–147 stereo çağrı (1 dk'lık çağrı ~26 sn; ekran kartıyla ~4 sn); yalnız müşteri kanalı ile ~242 | Kapasite hesabı: yönetici kılavuzu |

Model kararları kuralı: hiçbir karar firma çağrısı olmadan "otomatik yaptırım" olarak kullanılmamalı; flag'ler insan
incelemesi için öneridir.

## Modeller

Kendi modellerimiz GitHub Release'te: flag modelleri ve eğitilebilir Whisper
[modeller-v5](https://github.com/Tugbacevikk/ses-flag-tespiti/releases/tag/modeller-v5), ses tanıma
[modeller-v3](https://github.com/Tugbacevikk/ses-flag-tespiti/releases/tag/modeller-v3), rol/konuşmacı ve dil modeli
[modeller-v2](https://github.com/Tugbacevikk/ses-flag-tespiti/releases/tag/modeller-v2);
`src/modelleri_indir.py` indirir ve sha256 ile doğrular ([docs/modeller_listesi.json](docs/modeller_listesi.json)).

Modeller koda gömülmez: depoda ve Docker imajlarında model dosyası yoktur. Çalışan sistem onları `MODELLER_DIR`
klasöründen okur (Docker'da `/modeller`'e salt okunur bağlanır); yeni model sürümü kodu değiştirmeden klasörle
değişir. Tek istisna internetsiz kurulum paketidir: internete çıkamayan sunucu için modeller paketin içine konur.

| Model | Ne | Boyut |
|---|---|---|
| `flag-model-kendi-v8b` … `v8g` (6 model) | Flag modeli (altılı topluluk), int8 ONNX | 6 × 58 MB |
| `whisper-tel2-ct2` | Telefon + gerçek konuşmaya ince ayarlı Whisper (CTranslate2 int8, `modeller-v3`) | 781 MB (indirme 657 MB) |
| `whisper-tel2` | `whisper-tel2-ct2`'nin eğitilebilir hâli (firma içi Whisper ince ayarı için; `modeller-v5`), yalnız `--yalniz whisper-tel2` ile iner | 1,6 GB |
| `whisper-tel-ct2` | Telefon sesine ince ayarlı Whisper — önceki sürüm, yalnız `--yalniz whisper-tel-ct2` ile iner | 781 MB |
| `rol-modeli`, `konusmaci-metin` | Mono kayıtta sözü kimin söylediği | 2 × 58 MB |
| `kendi-dil-modeli-v2-alan` | Sıfırdan eğitilmiş Türkçe dil modeli (yeni model eğitmek için) | 231 MB |

Hazır modeller kendi kaynağından indirilir: konuşmacı ayırma (pyannote segmentation-3.0 MIT, WeSpeaker Apache-2.0).
Yeni sürüm yayınlamak: `python src/modelleri_paketle.py --dil-modeli` → zip'leri yeni etiketle Release'e yükle →
`docs/modeller_listesi.json`'u commit'le.

## Örnek veri

Sistemi kayıt beklemeden denemek için yapay veri GitHub Release'te
([ornek-veri-v1](https://github.com/Tugbacevikk/ses-flag-tespiti/releases/tag/ornek-veri-v1)):

- `sentetik-cagrilar.zip`: yapay diyalogların yapay zekâ sesiyle (Seslen TTS) okunmuş, telefon hattından geçirilmiş
  çağrı kayıtları. Her `<id>.wav` yanında doğru cevap `<id>.json` (konuşmacı, metin, flag'ler, saniyeler).
  Arayüzde "Ses Analizi"ne sürükleyip sonucu `.json` ile karşılaştırabilirsiniz.
- `diyaloglar.zip`: dil modelleriyle üretilmiş etiketli diyaloglar (eğitim verisi).

Hiçbiri gerçek kişi ya da şirket verisi içermez. Lisans CC BY-SA 4.0 (Seslen sesleri gereği). Elle denetlenmiş test
setleri repoda: [degerlendirme/](degerlendirme/). Paketlemek: `python src/ornek_veri_paketle.py`.

## Modeli yeniden üretmek (özet sıra)

1. Dil modeli: `src/dil_modeli.py` (Vikipedi + altyazı metni, bütün kelime maskeleme).
2. Veri: `src/uret.py` (LLM diyalog + etiket; `--halk-agzi`, `--tur IADE`…) → `src/tekillestir.py` →
   `src/kufur_tamamla.py` → `src/takviye.py` → `src/donustur.py` (BILOU); `src/sablon_veri.py` (yalnız eğitime);
   `src/ses_uret.py` + `src/stt_veri.py` (Whisper biçiminde metin).
3. Flag modeli: `src/kural_v4_duzelt.py` (kötüleme → ŞİKAYET) → `src/kural_v8_duzelt.py` (bekleyen iade/iptal, K-037)
   → `src/egit.py --baglam 15 --ek-egitim <şablon v8>`
   (tam komut model klasöründe `egitim_komutu.json`) → `src/onnx_cevir.py` → `src/esik_ayarla.py`.
4. Whisper: `src/whisper_egit.py --ct2` (Kaggle T4; `--yodas-paket` ile gerçek konuşma).
5. Ölçüm: `src/karsilastir.py` (metin), `src/whisper_olc.py` (STT; `--gercek` ile MediaSpeech gibi bağımsız set,
   `--jiwer` ile çapraz kontrol), `src/uctan_uca.py` (ses), `src/gercek_olc.py` (arayüzde incelenmiş gerçek çağrılar),
   `src/konusmaci_olc.py` (konuşmacı), `src/gliner_dene.py` (hazır karar modeli GLiNER ile doğrulama setinde kıyas;
   `pip install gliner2`).

Her betiğin başında kullanım ve seçenekler yazar (`python src/<betik>.py --help`).

## Güvenlik ve KVKK

- **Kimlik ve roller:** `KULLANICILAR` ile kişi başına anahtar ve rol: **yönetici** (her şey), **kalite uzmanı** (okuma,
  yükleme, inceleme/düzeltme), **rapor görüntüleyici** (yalnız okuma). Anahtarlar `.env`'de yalnız özetiyle (sha256)
  durur. Eski `API_ANAHTARI` / `OKUR_ANAHTARI` da çalışır. Hiçbiri tanımsızsa API açık çalışır (yalnız geliştirme).
- **İşlem geçmişi (audit log):** her değiştirme isteği (yükleme, inceleme, düzeltme, silme…) ve reddedilen her giriş
  kim/ne zaman/hangi çağrı/sonuç olarak `islem_gecmisi` tablosuna yazılır; `GET /api/islem-gecmisi` (yalnız yönetici).
  İnceleme kayıtlarında "inceleyen" giriş yapan kullanıcıdır.
- **İstek sınırı ve sürüm:** kullanıcı/IP başına dakikada istek sınırı (429); bütün uçlar `/api/v1/...` ile de çağrılabilir.
- **Maskeleme:** söylenen numara dizileri (kart, TC, telefon, IBAN) ve e-postalar metne yazılmadan `[NUMARA]`/`[EPOSTA]` olur.
- **Saklama:** ses dosyası varsayılan olarak saklanmaz (analiz bitince silinir; `SES_SAKLA=evet` ile `SES_SAKLAMA_GUN` gün kalır), metin+flag `METIN_SAKLAMA_GUN` (365) gün sonra silinir; silme talebi: `DELETE /api/calls/{id}`.
- Gerçek çağrı kayıtları, veri ve modeller repoya girmez (`.gitignore`).

## Kod yapısı

```
backend/
  cekirdek/          flag modelinin çekirdeği: BILOU, model yükleme/tahmin, toparlama, bağlam, olumsuzluk, rol ve
                     metinden konuşmacı modelleri. Eğitimde ve canlıda aynı kod; flagapi'ye bağımlı değil.
  flagapi/           çalışan sistem (FastAPI)
    rotalar/         API uçları, alan başına bir router: cagrilar, duzeltmeler, arama, listeler, veri, sistem
    isleme.py        ses → metin → flag hattı (Isleyici); kuyruk.py (thread / Redis Streams), isci.py (işçi süreci)
    tur_kurallari.py hangi konuşmacının sözünde hangi tür aranır; sıranın görünen flag'leri
    duzeltme.py      insan düzeltmeleri (flag sil / tür / ekle / rol) ve BILOU onarımı
    listeler/        kelime listeleri ve özel türler: eslesme (Türkçe eşleşme), katman (analizde uygulanan
                     listeler), ipucu (anlamdan bul ipucu ve önerisi), aktarim (ayar dosyası, küfür dosyası)
    anlam.py         anlamdan bul (GLiNER); stt.py, konusmaci.py, ses.py, ses_dogrula.py, maske.py, flag.py …
    goc/             veritabanı göçleri (Alembic)
src/                 eğitim, veri üretimi, ölçüm ve işletim betikleri (çalışan sisteme girmez); gruplar: src/README.md
web/src/
  api/               backend istemcisi, alan başına: istemci (adres, anahtar, istek), cagrilar, listeler, sistem, veri
  pages/             ekranlar; büyük ekranların parçaları alt klasörde (analiz/: Sonuc, FlagListesi, …; kelime-listeleri/)
  lib/               ortak yardımcılar
docker/, deploy/     imajlar, nginx, internetsiz kurulum paketi
```

Bağımlılık yönü tek: `rotalar`/`api` → `isleme`/`gorevler` → `listeler`, `duzeltme`, `tur_kurallari`, `anlam`, `db`.
`flagapi` ve `cekirdek` `src/`'den hiçbir şey içe aktarmaz; alt katmanlar üst katmanı içe aktarmaz
(`backend/tests/test_katmanlar.py` ikisini de denetler). `src/` içindeki `bilou.py`, `tahmin.py` gibi dosyalar
`cekirdek`'e yönlendirir; eski komutlar aynen çalışır.

## Testler

Her gönderimde GitHub Actions üçünü de çalıştırır (`.github/workflows/testler.yml`). Betik testlerinin hepsi için
`requirements-egitim.txt` gerekir (torch işlemci sürümü yeter); yalnız backend için `backend/requirements.txt` yeterli.

```bash
python -m pytest -q tests            # veri, eğitim hattı, ölçüm araçları
cd backend && python -m pytest -q    # API, kuyruk, STT, konuşmacı
cd web && npm test                   # arayüz yardımcıları
```
