"""Arayüzden yönetilen kelime listeleri ve şirkete özel flag türleri (yeniden eğitim GEREKMEZ).

Model yerinde kalır; liste onun üstünde ayrı bir katmandır ve her analizde veritabanından okunur (backend'i yeniden
başlatmak gerekmez):

  ara    : ifade geçerse o türde flag EKLENİR — yalnız modelin hiç flag vermediği kelimelere (modelin kararı
           değişmez). Kelimeler "kaynak": "liste", flag model_surumu "liste" alır; arayüzde "· liste" görünür.
  haric  : ifade geçerse o türdeki flag KALDIRILIR (modelden, küfür sözlüğünden ya da listeden gelmiş olsun).
           Ör. şirketin ürün adı küfür sanılıyorsa. Kaldırılan etiket kelimede "liste_haric" olarak saklanır.

Türler: yerleşik dört tür (ŞİKAYET, İPTAL, KÜFÜR, İADE — modelden) + şirketin tanımladığı özel türler (yalnız
listeden; ör. "Rakip firma"). Özel türün "kimde" alanı hangi konuşmacıda aranacağını söyler.

Eşleşme (Türkçe ekler için): metin küçük harfe çevrilir, Türkçe harfler katlanır (ç→c, ğ→g, ı→i …), noktalama
atılır. İfadenin 4 harf ve uzun her kelimesi ekli hâliyle de eşleşir ("kampanya" → "kampanyanız"); daha kısa
kelimeler tam eşleşir ("var" → yalnız "var"). Çok kelimeli ifadede kelimeler art arda gelmelidir.

Paket düzeni (23.12.2026'da tek dosyadan bölündü; eski içe aktarmalar `from flagapi.listeler import X` aynen çalışır):
  eslesme  Türkçe katlama, ifade normalleştirme, ekli ve esnek eşleşme, BILOU yardımcıları
  katman   Katman (bir analizde uygulanan listeler), veritabanından yükleme, tür sorguları, tarama
  ipucu    anlamdan bul ipucu kelimeleri: çözümleme, arama, listeden/tanımdan/verilerden öneri
  aktarim  ayarları dışa / içe aktarma
"""
from .aktarim import (  # noqa: F401
    AYAR_BICIMI,
    AYAR_SURUMU,
    ayarlari_disa_aktar,
    ayarlari_ice_aktar,
)
from .eslesme import (  # noqa: F401
    _KATLA,
    _NOKTALAMA,
    _NORMAL_ONBELLEK,
    EK_ALAN_EN_AZ,
    ESNEK_EN_AZ,
    KIMDE,
    TIPLER,
    YERLESIK,
    _bir_fark,
    _kelime_eslesir,
    bilou_etiketleri,
    esnek_eslesir,
    ifade_bul,
    ifade_normal,
    katla,
    normal_kelimeler,
    span_turu,
    tur_kodu,
)
from .ipucu import (  # noqa: F401
    _AD_EKI,
    _DURAK,
    _FIIL_EKI,
    _GENEL_KOK,
    _TANIM_FIIL,
    _YARDIMCI,
    IPUCU_EK_EN_AZ,
    _kelimeler,
    _kok,
    ipucu_bul,
    ipucu_coz,
    ipucu_kapsami,
    ipucu_oner,
    ipucu_veriden,
    ipucu_yaz,
)
from .katman import (  # noqa: F401
    Katman,
    aranir,
    celisen_coz,
    esnek_ayarla,
    katman_yukle,
    tara,
    tur_kimde,
    tur_listesi,
)
