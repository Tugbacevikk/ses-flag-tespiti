# Yönetici kılavuzu

Sistemi kuran ve işleten kişi için: kurulum, kullanıcılar, güncelleme, yedek, ölçekleme ve sorun giderme.
Arayüzün kullanımı: [kullanici_kilavuzu.md](kullanici_kilavuzu.md).

## 1. Gereksinimler

| | En az | Önerilen |
|---|---|---|
| İşlemci | 4 çekirdek | 8+ çekirdek (ses → metin işlemciyi kullanır) |
| Bellek | 8 GB | 16 GB (anlamdan bul açıksa +2 GB) |
| Disk | 20 GB + kayıtlar | SSD; ses saklanacaksa günlük kayıt hacmi × saklama günü |
| Ekran kartı | gerekmez | NVIDIA (CUDA 12), 4 GB+: ses → metin ~8–10 kat hızlı |
| Yazılım | Docker 24+ ve Docker Compose (Windows: Docker Desktop) | |

Hız ve kapasite için bkz. 6. Ölçekleme (ölçülmüş kapasite tablosu ve hesap).

## 2. Kurulum

### a) İnternete çıkabilen sunucu

```
git clone https://github.com/Tugbacevikk/ses-flag-tespiti && cd ses-flag-tespiti
python src/modelleri_indir.py            # modeller (GitHub Release; sha256 doğrulanır)
cp .env.docker.ornek .env                # POSTGRES_SIFRE ve MODELLER_DIR'i doldur
docker compose up -d                     # hazır imajlar indirilir
docker compose exec api python -m flagapi.kontrol
```

Arayüz: `http://<sunucu>:8080`. Hazır imajlar GitHub Container Registry'dedir (`ghcr.io/tugbacevikk/ses-flag-*`);
paketler gizliyse önce `docker login ghcr.io`. Kaynaktan derlemek için `docker compose up -d --build`.

### b) İnternetsiz sunucu (kamu, banka)

İnternete bağlı ve Docker'lı bir makinede paket hazırlanır, hedefe kopyalanır:

```
python deploy/paket_hazirla.py            # dist/kurulum/ses-flag-<sürüm>/  (--anlam: anlamdan bul dahil)
```

Hedef sunucuda paket klasöründe:

```
sh kur.sh                                              # Linux
powershell -ExecutionPolicy Bypass -File kur.ps1       # Windows
```

Betik dosyaları doğrular (SHA256SUMS), imajları yükler, ilk kurulumda `.env`'i rastgele veritabanı şifresi ve
yönetici anahtarıyla oluşturur, sistemi başlatır ve sistem kontrolünü çalıştırır.

### c) Geliştirme (tek makine, Docker'sız)

README → "Yerelde çalıştırma": `uvicorn` (8001) + `npm run dev` (5173). Redis yoksa işler API'nin içinde çalışır.

## 3. İlk ayarlar (.env)

| Değişken | Ne için |
|---|---|
| `POSTGRES_SIFRE` | Veritabanı şifresi. **İlk kurulumdan sonra değiştirmeyin** (veritabanı birimi eski şifreyle kalır) |
| `MODELLER_DIR` | Modellerin klasörü (paket kurulumunda `./modeller`) |
| `KULLANICILAR` | Kişi başına anahtar ve rol (bkz. 4) |
| `SES_SAKLA` / `SES_SAKLAMA_GUN` | `hayir`: ses analizden sonra silinir (önerilen); `evet`: arayüzde dinlenebilir, N gün kalır |
| `METIN_SAKLAMA_GUN` | Metin ve flag'ler kaç gün saklansın (varsayılan 365) |
| `MASKELEME` | `1`: telefon, TC kimlik, kart, e-posta, IBAN metinde maskelenir (KVKK; açık kalsın) |
| `KANAL_ROLLERI` | Stereo kayıtta kanal sırası (varsayılan `MUSTERI,TEMSILCI`; santraliniz tersse değiştirin) |
| `GELEN_DIR_HOST` | Santralin kayıt bıraktığı klasör; `alici` servisi buradan otomatik yükler |
| `OLUMSUZLUK_FILTRESI` | `1`: "iptal etmek istemiyorum" gibi cümlelerden flag kalkar (varsayılan açık) |
| `DUSUK_GUVEN` | Bu güvenin altındaki flag'ler "İncelenecekler"e düşer (varsayılan 0,7) |
| `ANLAM_MODELI` | Anlamdan bul (isteğe bağlı): GLiNER klasörü; hazır imajda `.env`'e `IMAJ_EK=-anlam` (backend'in anlamlı sürümü) |

Bütün değişkenler: README → "Ayarlar". Değişiklikten sonra: `docker compose up -d` (yalnız değişen servisler yeniden başlar).

## 4. Kullanıcılar ve roller

| Rol | Yapabildiği |
|---|---|
| `yonetici` | Her şey: kayıt yükleme, inceleme, flag türleri ve listeler, ayar taşıma, sistem kontrolü, işlem geçmişi |
| `kalite` | Kayıt yükleme, inceleme (✓ / ✗ / tür / eksik flag), metin ve konuşmacı düzeltme, yeniden flag'leme |
| `rapor` | Yalnız görüntüleme ve arama (CSV indirme dahil) |

Yeni kullanıcı (anahtar üretir, `.env`'e eklenecek satırı yazar; anahtarın yalnız özeti saklanır):

```
docker compose exec api python -m flagapi.yetki yeni ayse kalite
```

Kim neyi ne zaman değiştirdi: arayüzde yönetici olarak `GET /api/islem-gecmisi` (audit log).

## 4a. HTTPS ve güvenli çalışma

**HTTPS.** Arayüz varsayılan olarak düz HTTP'dir (`WEB_PORT`, 8080). Firma ağında HTTPS için:

1. Sertifikayı proje klasöründe `sertifika/` altına koyun: `sunucu.crt` (zincirle birlikte) ve `sunucu.key`.
   Firmanın kendi sertifika otoritesinden alınır. Yalnız deneme için kendinden imzalı:
   `docker run --rm -v ${PWD}/sertifika:/s alpine/openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=localhost" -keyout /s/sunucu.key -out /s/sunucu.crt`
   (PowerShell ve Linux'ta aynı; tarayıcı kendinden imzalı sertifika için uyarı verir).
2. `docker compose -f docker-compose.yml -f docker-compose.https.yml up -d`
3. Arayüz: `https://<sunucu>:8443` (`.env`'de `HTTPS_PORT=443` yapılabilir). Düz HTTP adresi HTTPS'e yönlendirir;
   tarayıcıya HSTS başlığı gider. `sertifika/` klasörü `.gitignore`'dadır, repoya girmez.

API (8001) ve Prometheus yalnız sunucunun kendisinden (`127.0.0.1`) erişilebilir; dışarıya açık tek kapı arayüzdür.

**Ayrıcalıksız çalışma.** Backend container'ları (API, işçiler, alıcı) uygulamayı kök değil `flag` kullanıcısıyla
(uid/gid 10001) çalıştırır. Açılışta yalnız yazılacak klasörlerin (`sesler` hacmi, `data/bilou`, `gelen`) sahipliği
bu kullanıcıya verilir; eski kurulumdan kalan hacimler için elle bir şey gerekmez. Linux'ta `gelen` klasörünün
sahibi 10001 olur; santral/SFTP kullanıcısı da yazacaksa klasöre grup izni verin (`chmod 2775`, ortak grup).

## 5. Güncelleme

**Docker (internetli):** `git pull` → `docker compose pull` → `docker compose up -d`. Veritabanı yeni sürüme
açılışta kendiliğinden geçer; elle: `docker compose exec api python -m flagapi.gocler durum`.

**İnternetsiz:** yeni paketi ayrı klasöre açın, eski `.env`'i kopyalayın, `kur.sh` / `kur.ps1`. Betik önce
veritabanı yedeğini `yedekler/` altına alır. Proje adı sabittir: veriler (Docker birimleri) klasör değişse de korunur.

Modeller ve imajlar birlikte test edilir: yalnız birini güncellemeyin. Flag modelini firmanın kendi verisiyle
güncellemek ayrı bir akıştır: [firma_ici_ogrenme.md](firma_ici_ogrenme.md).

## 6. Ölçekleme

İşçiler iki türdür: **ses işçisi** (`isci`: ses → metin, ağır) ve **hafif işçi** (`isci-hafif`: flag'leme ve arka
plan görevleri). Ayrı ölçeklenir:

```
docker compose up -d --scale isci=4 --scale isci-hafif=1
```

Ses işçisi başına çekirdek: `WHISPER_IS_PARCACIGI` (örn. 16 çekirdek, 4 işçi → 4). Kuyruk durumu:
`python -m flagapi.kontrol` ("Kuyruk" satırı) ya da Grafana. Yük ölçümü: `python src/yuk_testi.py <klasör> --arayuz`.

### Kapasite (ölçülmüş, 18.12.2026)

Sürenin ~%98'i ses → metin (Whisper); flag modeli ve anlamdan bul ses dakikası başına 1 sn'nin altında. Kapasite
bu yüzden yalnız ses → metne ayrılan işlemci / ekran kartıyla belirlenir. RTF = işlem süresi / ses süresi.

| Donanım (tek makine) | Kayıt | RTF | Saatte işlenen ses | Saatte çağrı (1 dk'lık) |
|---|---|---|---|---|
| İşlemci 6 çekirdek (i5-11400H), 1 işçi | stereo | 0,45 | ~1,9 saat | ~113 |
| İşlemci 6 çekirdek, 1 işçi | mono (konuşmacı ayırmalı) | 0,54 | ~1,8 saat | ~102 |
| İşlemci 6 çekirdek, 4 çağrı aynı anda | stereo | 0,96 / çağrı | ~2,1 saat | ~127 |
| Ekran kartı (RTX 3050 Ti dizüstü) | stereo | 0,06–0,07 | ~14 saat | — |

- Aynı makinede aynı anda daha çok çağrı işlemek işlemcide az kazandırır (Whisper bütün çekirdekleri kullanıyor);
  kapasite **çekirdek sayısıyla** artar. Kabaca: işlemcide çekirdek başına saatte ~0,3 saat ses.
- **Stereo kayıtta yalnız müşteri:** Ayarlar › Kapasite'deki "Stereo kayıtta yalnız müşteriyi yazıya çevir" ayarı
  (`TEMSILCI_KANALI_ATLA`) temsilci kanalını atlar; ses → metin süresi yarıya iner (ölçüm, 6 çekirdekli i5, 56 sn'lik
  stereo çağrı: saatte 126 → **242** çağrı, 1,9 kat; RTF 0,48 → 0,25). Bedeli: temsilcinin
  küfrü ve temsilcide aranan özel türler bulunmaz.
- Hesap: günlük ses saati = günlük çağrı × ortalama dakika / 60. Gereken makine = günlük ses saati ÷ (makinenin
  saatte işlediği ses × günlük çalışma saati). Örnek: günde 2000 çağrı × 3 dk = 100 saat ses; 6 çekirdekli işlemci
  (~2 saat/saat) 24 saat çalışırsa ~48 saat işler → **3 makine** (ya da 12+ çekirdekli 2 makine); tek ekran kartlı
  makine ~14 saat/saat → **1 makine** (~7 saatte biter).
- Kendi donanımınızda ölçmek için: `python src/yuk_testi.py <ses klasörü> --adet 20 --esz 1` (aşama süreleri ve
  "bir işçi saatte ~N saat ses işler" satırı). Bellek ve işlemci için `--kaynak` ekleyin (başlangıç/tepe/son RAM,
  ortalama/tepe işlemci, bellek sürekli artıyor mu). Uzun çağrı ölçümü: `--uzunluk 30` her yüklemeyi klasördeki
  seslerden birleştirilmiş 30 dakikalık tek çağrı yapar (1, 5, 15, 30 dk ayrı ayrı denenir).

## 7. Yedek ve geri yükleme

`yedek` servisi her gün veritabanını `YEDEK_DIR_HOST`'a (varsayılan `./yedekler`) alır, son `YEDEK_SAKLA` (14)
adedi tutar. Geri yükleme:

```
docker compose exec yedek sh -c 'pg_restore --clean --if-exists --no-owner -h postgres -U flag -d flag /yedekler/<dosya>'
```

Ayarların (flag türleri, listeler) ayrıca dosya olarak yedeği: arayüz → Sistem → "Ayarları taşı" →
"Ayarları indir".

Canlı ayarlar (eşikler, olumsuzluk filtresi, ses saklama) arayüzde Ayarlar sayfasından değişir ve `sistem_ayarlari`
tablosunda tutulur; ortam değişkenindeki değeri ezer (K-036). Veritabanı yedeğiyle birlikte yedeklenir.

## 8. KVKK

- Ses ve metin sunucudan çıkmaz; modeller yereldir (internet yalnız kurulumda, model indirmek için).
- Maskeleme açık kalmalı (`MASKELEME=1`). Saklama süreleri `SES_SAKLAMA_GUN`, `METIN_SAKLAMA_GUN`; süre dolanlar
  her gün silinir.
- Silme talebi: arayüzde çağrıyı açıp "Çağrıyı sil" (ses, metin, flag'ler kalıcı silinir; işlem geçmişine yazılır).
- Temsilci ses örnekleri (`TEMSILCI_SESLERI`) biyometrik veridir: yalnız açık rıza ve onayla.

## 9. İzleme

`docker compose --profile izleme up -d` → Grafana `http://<sunucu>:3000` (admin / `GRAFANA_SIFRE`): işlenen çağrı,
kuyruk uzunluğu, hata ve süre panoları. Ham metrikler: `GET /api/metrics`.

## 10. Sorun giderme

İlk adım her zaman: `docker compose exec api python -m flagapi.kontrol` — her ✗ satırının altında ne yapılacağı yazar.

| Belirti | Olası neden | Ne yapmalı |
|---|---|---|
| Arayüz açılıyor ama "Sunucuya ulaşılamıyor" | API açılmadı | `docker compose logs api`; çoğunlukla eksik model ya da veritabanı şifresi |
| "ses tanıma modeli bulunamadı" | modeller indirilmemiş / `MODELLER_DIR` yanlış | `python src/modelleri_indir.py`; `.env`'de `MODELLER_DIR` |
| Çağrılar "sırada" kalıyor | ses işçisi çalışmıyor | `docker compose ps`; `docker compose up -d isci` |
| Çağrılar "işleniyor"da kalıyor ama ses bitmiş | hafif işçi çalışmıyor | `docker compose up -d isci-hafif` |
| "Uygula" ilerlemiyor | hafif işçi yok ya da meşgul | kontrol → "İşçiler"; 6 saattir bitmeyen uygulama yenisini engellemez |
| Stereo kayıtta müşteri / temsilci ters | santral kanal sırası farklı | `KANAL_ROLLERI=TEMSILCI,MUSTERI` |
| Veritabanına bağlanamıyor (şifre) | `.env`'de şifre ilk kurulumdan sonra değişmiş | eski şifreye dönün (birim eski şifreyle kuruldu) |
| Disk doluyor | ses saklanıyor | `SES_SAKLA=hayir` ya da `SES_SAKLAMA_GUN`'ü kısaltın |
