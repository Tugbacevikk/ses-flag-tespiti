"""Ortam değişkenlerinden ayarlar. Hepsinin geliştirme için çalışan bir varsayılanı var."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]


def _env_dosyasi_oku(yol: Path) -> None:
    """backend/.env (ANAHTAR=deger satırları) ortam değişkenlerine eklenir; zaten tanımlı olanı ezmez."""
    if not yol.exists():
        return
    for satir in yol.read_text(encoding="utf-8-sig").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#") or "=" not in satir:
            continue
        anahtar, deger = satir.split("=", 1)
        os.environ.setdefault(anahtar.strip(), deger.strip().strip('"').strip("'"))


_env_dosyasi_oku(KOK / "backend" / ".env")


def _liste(ad: str, varsayilan: str) -> list[str]:
    return [x.strip().upper() for x in os.getenv(ad, varsayilan).split(",") if x.strip()]


def modelleri_coz(deger: str) -> str:
    """"a+b" parçalarından var olmayan göreli adları MODELLER_KOK (varsayılan: <kök>/modeller) altına bağlar."""
    kok = Path(os.getenv("MODELLER_KOK", str(KOK / "modeller")))
    return "+".join(x if Path(x).is_absolute() or Path(x).exists() else str(kok / x)
                    for x in (p.strip() for p in deger.split("+")) if x)


@dataclass
class Ayarlar:
    # Veritabanı: SQLite (geliştirme) ya da postgresql+psycopg://kullanici:sifre@sunucu/vt
    db_url: str = field(default_factory=lambda: os.getenv("DB_URL", f"sqlite:///{KOK / 'veri' / 'flagapi.db'}"))
    # Ses dosyalarının saklandığı klasör
    depo: Path = field(default_factory=lambda: Path(os.getenv("DEPO_DIR", str(KOK / "veri" / "sesler"))))
    # Redis verilirse Redis Streams kuyruğu + ayrı worker süreci; verilmezse aynı süreçte iş parçacıkları
    redis_url: str | None = field(default_factory=lambda: os.getenv("REDIS_URL") or None)
    isci_sayisi: int = field(default_factory=lambda: int(os.getenv("ISCI_SAYISI", "2")))
    max_deneme: int = field(default_factory=lambda: int(os.getenv("MAX_DENEME", "3")))
    # başarısız denemeden sonra bekleme (sn): 5 → 10 → 20 … (en fazla 60); 0 = hemen yeniden dene
    yeniden_bekleme_sn: float = field(default_factory=lambda: float(os.getenv("YENIDEN_BEKLEME_SN", "5")))
    # STT: "whisper" (faster-whisper; gerçek çağrılarda mihu'dan çok daha iyi, K-013), "mihu" (sherpa-onnx, CPU)
    # ya da "yok" (yalnız test/geliştirme; metin üretmez)
    stt: str = field(default_factory=lambda: os.getenv("STT_MOTORU", "whisper"))
    # boşsa: modeller/whisper-tel-ct2 (kendi ince ayarımız) varsa o, yoksa hazır "large-v3-turbo"
    whisper_model: str | None = field(default_factory=lambda: os.getenv("WHISPER_MODEL") or None)
    whisper_cihaz: str = field(default_factory=lambda: os.getenv("WHISPER_CIHAZ", "auto"))  # auto | cuda | cpu
    # işlemci çekirdeği (0 = hepsi) ve beam: 5 en doğru, işlemcide 2 hız/doğruluk dengesi (whisper_olc --isin ile ölç)
    whisper_is_parcacigi: int = field(default_factory=lambda: int(os.getenv("WHISPER_IS_PARCACIGI", "0")))
    whisper_isin: int = field(default_factory=lambda: int(os.getenv("WHISPER_ISIN", "2")))
    # alan kelimeleri ipucu (virgülle; boş = kapalı). whisper_olc.py --ipucu ile ölçülmeden açılmaz.
    whisper_ipucu: str | None = field(default_factory=lambda: os.getenv("WHISPER_IPUCU") or None)
    mihu_dir: str = field(default_factory=lambda: os.getenv("MIHU_DIR", str(KOK / "modeller" / "turkish-stt-66m-v2")))
    stt_is_parcacigi: int = field(default_factory=lambda: int(os.getenv("STT_IS_PARCACIGI", "2")))
    # Flag modeli (src/egit.py çıktısı). Yoksa sistem çalışır ama flag üretmez (model_surumu="yok").
    # "a+b" = iki modelin topluluğu. Parça yalnız bir ad ise (ör. flag-model-kendi-v4d) MODELLER_KOK altında aranır.
    flag_model_dir: str = field(default_factory=lambda: modelleri_coz(
        os.getenv("FLAG_MODEL_DIR", str(KOK / "modeller" / "flag-model"))))
    flag_onnx: str | None = field(default_factory=lambda: os.getenv("FLAG_ONNX", "model-int8.onnx") or None)
    # Stereo kayıtta kanal → konuşmacı rolü (santral ayarına göre değişebilir)
    kanal_rolleri: list[str] = field(default_factory=lambda: _liste("KANAL_ROLLERI", "MUSTERI,TEMSILCI"))
    # Tek kanallı kayıtta konuşmacı bilinmez: tüm metin bu rolle etiketlenir
    mono_rol: str = field(default_factory=lambda: os.getenv("MONO_ROL", "BILINMIYOR").upper())
    # Mono kayıtta konuşmacı ayırma (flagapi/konusmaci.py): ikisi de verilirse açılır
    diarizasyon_segment: str | None = field(default_factory=lambda: os.getenv("DIARIZASYON_SEGMENT") or None)
    diarizasyon_gomme: str | None = field(default_factory=lambda: os.getenv("DIARIZASYON_GOMME") or None)
    # 0: konuşmacı sayısını eşikle bul; 2: her kayıtta tam iki kişi varsay
    diarizasyon_kisi: int = field(default_factory=lambda: int(os.getenv("DIARIZASYON_KISI", "0")))
    diarizasyon_esik: float = field(default_factory=lambda: float(os.getenv("DIARIZASYON_ESIK", "0.3")))
    # kısa bölüt yumuşatma (sn; 0 = kapalı) ve "tek küme çıkarsa 2 kişiyle yeniden ayır"
    diarizasyon_yumusat: float = field(default_factory=lambda: float(os.getenv("DIARIZASYON_YUMUSAT", "1.0")))
    # rol modeli (src/rol_egit.py): parçayı kimin söylediğini metinden bulur; yoksa yalnız kalıplar kullanılır
    rol_model_dir: str = field(default_factory=lambda: os.getenv("ROL_MODEL_DIR", str(KOK / "modeller" / "rol-modeli")))
    # metinden konuşmacı modeli (src/konusmaci_metin_egit.py): kelime düzeyinde rol; yoksa kullanılmaz
    konusmaci_metin_dir: str = field(default_factory=lambda: os.getenv(
        "KONUSMACI_METIN_DIR", str(KOK / "modeller" / "konusmaci-metin")))
    konusmaci_metin_agirlik: float = field(default_factory=lambda: float(os.getenv("KONUSMACI_METIN_AGIRLIK", "0.6")))
    # Temsilci sesini tanıma (flagapi/temsilci_ses.py): temsilci ses örnekleri klasörü; boşsa kapalı
    temsilci_sesleri: str | None = field(default_factory=lambda: os.getenv("TEMSILCI_SESLERI") or None)
    temsilci_ses_esik: float = field(default_factory=lambda: float(os.getenv("TEMSILCI_SES_ESIK", "0.5")))
    rol_esik: float = field(default_factory=lambda: float(os.getenv("ROL_ESIK", "0.8")))
    diarizasyon_en_az_iki: bool = field(default_factory=lambda: os.getenv("DIARIZASYON_EN_AZ_IKI", "1") != "0")
    # Veri İnceleme ekranının açıp kaydettiği BILOU dosyaları (src/donustur.py çıktısı)
    veri_dir: Path = field(default_factory=lambda: Path(os.getenv("VERI_DIR", str(KOK / "data" / "bilou"))))
    max_dosya_mb: int = field(default_factory=lambda: int(os.getenv("MAX_DOSYA_MB", "200")))
    # en uzun çağrı (dakika): yüklemede reddedilir; ses çözme de bu süreyle sınırlıdır (flagapi/ses_dogrula.py)
    max_sure_dk: float = field(default_factory=lambda: float(os.getenv("MAX_SURE_DK", "120")))
    # KVKK: söylenen numara dizileri / e-posta metne yazılmadan maskelenir (flagapi/maske.py)
    # Güven eşiği: modelin flag'e güveni bunun altındaysa arayüzde "emin değil" işaretlenir ve inceleme listesine
    # düşer (Flag Arama → "Düşük güvenli"). STT kelime güveni için STT_DUSUK_GUVEN (Whisper kelime olasılığı).
    # Anlamdan bul (K-031, flagapi/anlam.py): tanımı yazılmış özel türleri kelime listesinde olmayan söyleyişlerde de
    # bulur. ANLAM_MODELI boşsa kapalı. Değer: Hugging Face kimliği (sevket09/GLiNER2.5-Decide-TR) ya da klasör yolu.
    # Kurulum: pip install -r backend/requirements-anlam.txt. ANLAM_ESIK: flag eklenecek en düşük olasılık.
    anlam_modeli: str | None = field(default_factory=lambda: os.getenv("ANLAM_MODELI") or None)
    anlam_esik: float = field(default_factory=lambda: float(os.getenv("ANLAM_ESIK", "0.9")))
    # ayri (varsayılan): her tür kendi olasılığıyla; yaris: türler ve "hiçbiri" yarışır. Doğrulamada (683 gerçek müşteri
    # cümlesi) aynı yakalamada ayri daha az alarm verdi; 0,9: yapay 20/30 yakalama, gerçek cümlede %5,1 alarm (K-031)
    anlam_yontem: str = field(default_factory=lambda: os.getenv("ANLAM_YONTEM", "ayri"))
    dusuk_guven: float = field(default_factory=lambda: float(os.getenv("DUSUK_GUVEN", "0.7")))
    stt_dusuk_guven: float = field(default_factory=lambda: float(os.getenv("STT_DUSUK_GUVEN", "0.5")))
    maskeleme: bool = field(default_factory=lambda: os.getenv("MASKELEME", "1") not in ("0", "hayir", "false"))
    # Küfür sözlüğü artık ayrı katman değil, KÜFÜR türünün kelime listesi (K-035, göç 0002 yerleşik kökleri ekler;
    # KUFUR_SOZLUK=0 ile kurulmuşsa eklemez). KUFUR_LISTESI dosyası varsa içindekiler açılışta listeye aktarılır.
    # olumsuzluk filtresi (src/olumsuzluk.py): "iptal etmek istemiyorum", "şikayetim yok" gibi cümlelerden model flag'ini
    # kaldırır. Varsayılan açık (K-034, 16.12 ölçümü); OLUMSUZLUK_FILTRESI=0 ile kapanır.
    olumsuzluk_filtresi: bool = field(default_factory=lambda: os.getenv("OLUMSUZLUK_FILTRESI", "1") in ("1", "evet", "true"))
    # KÜFÜR listesinde esnek eşleşme: ses tanımanın bir harfini bozduğu küfür ("sktir", "siktiğ"). Varsayılan
    # açık (K-039, 21.12): 4 test setinde yanlış alarm 0; modelin kaçırdığı "sktir", "oruspu" gibi bozuk yazımları
    # yakalıyor. Ayarlar sayfasından kapatılabilir. Olağan kelimeleri ayırmak için flag modelinin sözlüğü kullanılır.
    kufur_esnek: bool = field(default_factory=lambda: os.getenv("KUFUR_ESNEK", "1") in ("1", "evet", "true"))
    kufur_listesi: str | None = field(default_factory=lambda: os.getenv("KUFUR_LISTESI") or (
        str(KOK / "backend" / "kufur_listesi.txt") if (KOK / "backend" / "kufur_listesi.txt").exists() else None))
    # Ses dosyası saklansın mı? Varsayılan HAYIR: analiz bitince (ya da son denemede hata olunca) ses silinir,
    # yalnız sonuç (maskeli metin, flag'ler) veritabanında kalır. Arayüzde ses oynatmak için SES_SAKLA=evet.
    # Stereo kayıtta temsilci kanalını yazıya çevirme (işlemcide ölçüm: saatte 126 → 242 çağrı, 1,9 kat; temsilcide küfür ve temsilcide
    # aranan özel türler bulunmaz). Canlı ayar; varsayılan kapalı.
    temsilci_kanali_atla: bool = field(
        default_factory=lambda: os.getenv("TEMSILCI_KANALI_ATLA", "0").lower() in ("1", "evet", "true", "yes"))
    ses_sakla: bool = field(default_factory=lambda: os.getenv("SES_SAKLA", "hayir").lower() in ("1", "evet", "true", "yes"))
    # Saklama süreleri (gün; 0 = süresiz). SES_SAKLA=evet iken sesin kaç gün kalacağı; metin+flag daha uzun kalabilir.
    ses_saklama_gun: int = field(default_factory=lambda: int(os.getenv("SES_SAKLAMA_GUN", "30")))
    metin_saklama_gun: int = field(default_factory=lambda: int(os.getenv("METIN_SAKLAMA_GUN", "365")))
    # Kimlik: API_ANAHTARI tam yetki (yükleme, düzeltme, yeniden flagleme); OKUR_ANAHTARI yalnız okuma (GET).
    # İkisi de boşsa API AÇIK çalışır (yalnız geliştirme için; sağlık ucunda "kimlik": "kapali" görünür).
    api_anahtari: str | None = field(default_factory=lambda: os.getenv("API_ANAHTARI") or None)
    okur_anahtari: str | None = field(default_factory=lambda: os.getenv("OKUR_ANAHTARI") or None)
    # Kullanıcılar ve roller (flagapi/yetki.py): KULLANICILAR="ad:sha256:<özet>:rol;..." ya da KULLANICILAR_DOSYA
    kullanicilar: list = field(default_factory=lambda: _kullanicilar())
    # İstek sınırı (dakikada, kullanıcı ya da IP başına; 0 = sınırsız). Yükleme ayrıca sınırlanır.
    istek_siniri: int = field(default_factory=lambda: int(os.getenv("ISTEK_SINIRI", "600")))
    yukleme_siniri: int = field(default_factory=lambda: int(os.getenv("YUKLEME_SINIRI", "120")))
    cors: list[str] = field(default_factory=lambda: os.getenv("CORS", "http://localhost:5173").split(","))


def _kullanicilar() -> list:
    from .yetki import kullanicilari_oku

    metin = os.getenv("KULLANICILAR", "")
    dosya = os.getenv("KULLANICILAR_DOSYA")
    if dosya:
        metin += "\n" + Path(dosya).read_text(encoding="utf-8")
    return kullanicilari_oku(metin)

