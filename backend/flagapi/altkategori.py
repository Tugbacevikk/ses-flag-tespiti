"""Flag alt kategorisi (KURAL TABANLI, ilk sürüm): şikâyetin/iptalin/iadenin konusu.

  ŞİKAYET : urun · hizmet · personel · fiyat · gecikme · kalite        (bulunamazsa: diger)
  İPTAL   : abonelik · siparis · uyelik · hizmet                          (bulunamazsa: diger)
  İADE    : ucret_iadesi · urun_iadesi · geri_odeme                       (bulunamazsa: diger)
  KÜFÜR   : alt kategori yok

Nasıl: önce flag'in kendi kelimelerinde, yoksa aynı sıranın tamamında, sonra bir önceki sırada anahtar kök aranır;
en çok kökü geçen kategori seçilir, eşitlikte listedeki sıra (ör. "kargo geç geldi" → gecikme, ürün değil). Model değildir:
etiketli alt kategori verisi olmadığı için kelime köküyle çalışır ve yanılabilir; arayüzde "konu" olarak gösterilir,
asıl karar (flag'in türü) modelindir. Gerçek kayıtlar incelendikçe bu kökler yerini eğitilmiş bir modele bırakmalı.
"""
from __future__ import annotations

_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def _katla(k: str) -> str:
    return k.replace("I", "ı").replace("İ", "i").lower().translate(_KATLA).strip(".,!?;:'\"")


# (kategori, kökler) — öncelik sırasıyla; kök kelime BAŞINA eşleşir ("gecik" → gecikti, gecikme)
KURALLAR: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "SIKAYET": [
        ("personel", ("temsilci", "personel", "calisan", "gorevli", "kurye", "teknisyen", "operator", "kaba", "saygisiz",
                      "ilgisiz", "azarla", "yuz vermedi", "suratsiz", "terbiyesiz", "kapattilar", "telefonu kapat",
                      "yuzume kapat", "kimse ilgilen", "muhatap", "dinleyen yok", "ilgilenmedi", "kandir", "yalan")),
        ("gecikme", ("gecik", "gec geldi", "gec kal", "hala gelmedi", "gelmedi", "ulasmadi", "teslim edilmedi",
                     "bekliyorum", "bekledim", "bekleme", "gundur", "haftadir", "aydir", "saattir", "sira", "randevu",
                     "zamaninda", "yavas", "suruyor", "surdu", "oyalan", "dondurmedi", "donus yapmadi")),
        ("kalite", ("bozuk", "bozul", "ariza", "kirik", "cizik", "curuk", "calismiyor", "calismadi",
                    "kopuyor", "kesiliyor", "cekmiyor", "dandik", "kalitesiz", "berbat", "rezalet", "iki paralik",
                    "zirt pirt", "hata", "yanlis urun", "eksik", "defolu", "hasarli", "sorunlu")),
        ("fiyat", ("fiyat", "ucret", "fatura", "zam", "zamli", "zamla", "pahali", "para", "lira", "tl", "cekildi", "kesildi", "kesinti yap",
                   "borc", "tahsil", "odeme", "prim", "aidat", "faiz", "komisyon", "fazla geldi", "fazla cik", "yuksek gel")),
        ("urun", ("urun", "paket", "siparis", "kargo", "cihaz", "telefon", "modem", "televizyon", "kiyafet", "beden",
                  "renk", "reng", "model", "kutu", "malzeme", "yemek", "yemeg", "pizza")),
        ("hizmet", ("hizmet", "servis", "internet", "hat", "baglanti", "uygulama", "sistem", "site", "musteri hizmet",
                    "cagri merkezi", "destek", "abonelik", "uyelik", "kart", "hesap", "police", "hasar dosya", "elektrik",
                    "su", "dogalgaz", "kesinti")),
    ],
    "IPTAL": [
        ("uyelik", ("uyeli", "uye", "kulub", "kulup", "spor salon", "premium", "platform")),
        ("abonelik", ("abone", "taahh", "hat", "hatti", "hattim", "paket", "tarife", "internet", "fatura", "police", "sozlesme", "hesab",
                      "kart", "hesap")),
        ("siparis", ("siparis", "urun", "kargo", "alisveris", "satin al", "rezervasyon", "bilet", "randevu")),
        ("hizmet", ("hizmet", "servis", "firma", "sirket", "banka", "baska firma", "baska sirket", "baska yere",
                    "rakip", "gecece", "gidece", "tasinacag")),
    ],
    "IADE": [
        ("urun_iadesi", ("urun", "kargo", "paket", "kutu", "degisim", "degistir", "kiyafet",
                         "beden", "cihaz", "orijinal ambalaj")),
        ("geri_odeme", ("depozito", "teminat", "hasar", "tazminat", "sigorta", "geri odeme", "kesinti", "prim",
                        "yatirim", "kredi")),
        ("ucret_iadesi", ("ucret", "para", "fatura", "cekilen", "cekildi", "kesilen", "kesildi", "fazla", "lira", "tl",
                          "odeme", "tutar", "abonelik bedel", "bedel")),
    ],
}


def _bul(tur: str, metin: str) -> str | None:
    """En çok kökü geçen kategori (eşitlikte listedeki sıra). Kök kelime başına eşleşir; 3 harf ve kısası
    ("hat", "tl", "zam", "su") yalnız tam kelime ("hata", "zaman" değil)."""
    m = " " + metin + " "
    en, en_sayi = None, 0
    for kategori, kokler in KURALLAR.get(tur, []):
        n = sum((" " + k + " " if len(k) <= 3 else " " + k) in m for k in kokler)
        if n > en_sayi:
            en, en_sayi = kategori, n
    return en


def alt_kategori(tur: str, flag_kelimeleri: list[str], sira_kelimeleri: list[str],
                 onceki_kelimeler: list[str] | None = None) -> str | None:
    """Flag'in konusu; KÜFÜR'de None. Sırayla: flag'in kendi sözü → aynı sıra → bir önceki sıra → "diger"."""
    if tur not in KURALLAR:
        return None
    for parca in (flag_kelimeleri, sira_kelimeleri, onceki_kelimeler or []):
        k = _bul(tur, " ".join(_katla(w) for w in parca))
        if k:
            return k
    return "diger"


AD = {"urun": "Ürün", "hizmet": "Hizmet", "personel": "Personel", "fiyat": "Fiyat / ücret", "gecikme": "Gecikme",
      "kalite": "Kalite / arıza", "abonelik": "Abonelik", "siparis": "Sipariş", "uyelik": "Üyelik",
      "ucret_iadesi": "Ücret iadesi", "urun_iadesi": "Ürün iadesi", "geri_odeme": "Geri ödeme", "diger": "Diğer"}
