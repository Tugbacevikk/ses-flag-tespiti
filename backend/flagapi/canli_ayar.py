"""Canlı ayarlar: arayüzden (Ayarlar sayfası) değiştirilen, yeniden başlatma gerektirmeyen ayarlar.

Değer önceliği: veritabanındaki kayıt (sistem_ayarlari) > ortam değişkeni > varsayılan. Kayıt silinince ("varsayılana
dön") ortam değişkenindeki değere dönülür. API ve işçiler kendi Ayarlar nesnelerini `tazele` ile günceller; işçi en çok
TAZELEME_SN saniyede bir okur, yani değişiklik birkaç saniye içinde bütün işçilerde geçerli olur.

Yalnız güvenle canlı değişebilen ayarlar burada (arayüzde Ayarlar sayfası). Model yolları, veritabanı, kuyruk, kimlik ve maskeleme (KVKK) ortam
değişkeniyle kalır: arayüzde salt okunur gösterilir.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass

from sqlalchemy import delete, select

from .db import SistemAyari

TAZELEME_SN = 10.0


@dataclass(frozen=True)
class Alan:
    baslik: str
    aciklama: str
    tur: str  # "oran" (0-1 arası sayı) | "acik_kapali" | "sayi" (birimli tam sayı: dakika, gün)
    grup: str
    en_az: float = 0.0
    en_cok: float = 1.0
    adim: float = 0.05
    ipucu: str = ""
    etki: str = "Yeni analizlerde ve yeniden flag'lemede geçerli."
    birim: str = ""


ALANLAR: dict[str, Alan] = {
    "dusuk_guven": Alan(
        "Düşük güven sınırı", "Modelin bu değerin altında emin olduğu flag'ler “kontrol edilmeli” diye işaretlenir; "
        "Flag Arama'daki “düşük güvenli, incelenmemiş” süzgeci bunları getirir.", "oran", "Flag'ler",
        0.3, 0.95, 0.05, "Ölçüm (doğrulama seti): %70 altındaki flag'lerin yaklaşık yarısı doğru (%52), üstündekilerin "
        "%92'si. Yükseltirseniz daha çok flag incelemeye düşer.", "Arayüzde hemen geçerli; eski çağrılar da etkilenir."),
    "olumsuzluk_filtresi": Alan(
        "Olumsuz cümle filtresi", "“İptal etmek istemiyorum”, “şikayetim yok” gibi cümlelerde modelin koyduğu İPTAL, "
        "İADE ya da ŞİKAYET flag'ini kaldırır.", "acik_kapali", "Flag'ler",
        ipucu="Ölçüm: olumsuz cümlelerde yanlış flag 44 → 6; gerçek iptallerde kayıp yok (test2)."),
    "kufur_esnek": Alan(
        "Bozuk yazılmış küfürü de bul", "Ses tanıma küfrün bir harfini yanlış yazdığında (“sktir”, “siktiğ”, "
        "“oruspu”) Küfür listesindeki kelimeyle yine eşleştirir. Olağan kelimeler (“iptal”, “şekerim”) eşleşmez.",
        "acik_kapali", "Flag'ler",
        ipucu="Yalnız Küfür listesindeki 5+ harfli tek kelimelerde, en çok 1 harf farkla. Hariç ifadeler yine geçerli."),
    "anlam_esik": Alan(
        "Anlamdan bul eşiği", "Özel türlerde (ör. Rakip firma) anlamdan bulunan bir cümlenin flag'lenmesi için gereken "
        "en düşük güven. Türün kendi eşiği varsa o kullanılır.", "oran", "Anlamdan bul",
        0.5, 0.99, 0.01, "Düşürürseniz daha çok cümle bulunur ama yanlış alarm artar. Önce Kelime Listeleri'nde "
        "“Önizle” ile deneyin."),
    "stt_dusuk_guven": Alan(
        "Ses tanıma şüphe sınırı", "Ses tanımanın bu değerin altında emin olduğu kelimelerin altı çizilir: "
        "dinleyip kontrol edilmesi gerekir.", "oran", "Ses tanıma",
        0.1, 0.9, 0.05, "Yükseltirseniz daha çok kelime şüpheli görünür.", "Arayüzde hemen geçerli."),
    "temsilci_kanali_atla": Alan(
        "Stereo kayıtta yalnız müşteriyi yazıya çevir", "Temsilci kanalı yazıya çevrilmez; işlemcide saatte işlenen "
        "çağrı yaklaşık iki katına çıkar (ölçüm: 6 çekirdekte saatte 126 → 242 çağrı). Bedeli: temsilcinin küfrü ve temsilcide aranan özel türler bulunmaz, "
        "transkriptte temsilci satırları görünmez.", "acik_kapali", "Kapasite",
        ipucu="Ekran kartı yoksa ve çağrı sayısı yetişmiyorsa açın. Mono kayıtları etkilemez (orada konuşmacılar sesten "
              "ayrılır).",
        etki="Bundan sonra analiz edilen çağrılarda geçerli."),
    "ses_sakla": Alan(
        "Ses dosyalarını sakla", "Kapalıyken analiz bitince ses dosyası silinir; yalnız maskelenmiş metin ve flag'ler "
        "kalır. Açıkken arayüzde ses dinlenebilir.", "acik_kapali", "Veri saklama",
        ipucu="Kişisel veri açısından kapalı tutulması önerilir; yalnız gerçekten gerekiyorsa açın.",
        etki="Bundan sonra analiz edilen çağrılarda geçerli."),
    "max_sure_dk": Alan(
        "En uzun çağrı", "Bundan uzun ses dosyaları yüklenirken reddedilir; çözülen ses de bu süreyle sınırlanır "
        "(bozuk ya da yanıltıcı dosya belleği dolduramaz).", "sayi", "Yükleme",
        5, 240, 5, "Ölçüm: 30 dakikalık çağrı tek parça işlenir, bellek çağrı boyunca ~0,9 GB yükselip geri döner.",
        "Bundan sonra yüklenen dosyalarda geçerli.", "dakika"),
    "ses_saklama_gun": Alan(
        "Ses saklama süresi", "“Ses dosyalarını sakla” açıksa sesler bu kadar gün sonra silinir. Gece çalışan "
        "temizlik uygular.", "sayi", "Veri saklama",
        1, 3650, 1, "KVKK: amaç için gereken en kısa süre. Ses kişisel veri içerir; metin maskelenir, ses maskelenmez.",
        "Bir sonraki temizlikte geçerli (eski çağrılar da).", "gün"),
    "metin_saklama_gun": Alan(
        "Metin ve flag saklama süresi", "Çağrının maskelenmiş metni, flag'leri ve incelemeleri bu kadar gün sonra "
        "silinir.", "sayi", "Veri saklama",
        7, 3650, 1, "İncelemeler model güncellemesinde kullanılır; çok kısa tutmak öğrenmeyi azaltır.",
        "Bir sonraki temizlikte geçerli (eski çağrılar da).", "gün"),
}

_kilit = threading.Lock()


def _ortam(a) -> dict:
    """Ayarlar nesnesinin ortam değişkeninden gelen ilk değerleri (ilk çağrıda saklanır)."""
    if "_ortam_degerleri" not in a.__dict__:
        a.__dict__["_ortam_degerleri"] = {k: getattr(a, k) for k in ALANLAR}
    return a.__dict__["_ortam_degerleri"]


def _coz(anahtar: str, deger):
    alan = ALANLAR[anahtar]
    if alan.tur == "acik_kapali":
        if not isinstance(deger, bool):
            raise ValueError(f"{alan.baslik}: açık/kapalı (true/false) olmalı")
        return deger
    if isinstance(deger, bool) or not isinstance(deger, (int, float)):
        raise ValueError(f"{alan.baslik}: sayı olmalı")
    if not alan.en_az <= float(deger) <= alan.en_cok:
        sinir = f"{alan.en_az:g} ile {alan.en_cok:g}{' ' + alan.birim if alan.birim else ''}"
        raise ValueError(f"{alan.baslik}: {sinir} arasında olmalı")
    if alan.tur == "sayi":
        return int(round(float(deger)))
    return round(float(deger), 3)


def tazele(a, oturum_fabrikasi, ttl: float = TAZELEME_SN) -> None:
    """Veritabanındaki canlı ayarları Ayarlar nesnesine uygular (en çok ttl saniyede bir okur)."""
    simdi = time.monotonic()
    with _kilit:
        if ttl and simdi - a.__dict__.get("_canli_okuma", -1e9) < ttl:
            return
        a.__dict__["_canli_okuma"] = simdi
    ortam = _ortam(a)
    try:
        with oturum_fabrikasi() as s:
            kayit = {x.anahtar: x.deger for x in s.scalars(select(SistemAyari))}
    except Exception:  # tablo henüz yok ya da veritabanı geçici yok: eldeki değerlerle devam
        return
    for k in ALANLAR:
        deger = ortam[k]
        if k in kayit:
            try:
                deger = _coz(k, json.loads(kayit[k]))
            except (ValueError, json.JSONDecodeError):
                pass
        setattr(a, k, deger)


def listele(a, oturum_fabrikasi) -> list[dict]:
    tazele(a, oturum_fabrikasi, ttl=0)
    ortam = _ortam(a)
    with oturum_fabrikasi() as s:
        kayit = {x.anahtar: x for x in s.scalars(select(SistemAyari))}
    out = []
    for k, alan in ALANLAR.items():
        x = kayit.get(k)
        out.append({"anahtar": k, "baslik": alan.baslik, "aciklama": alan.aciklama, "tur": alan.tur,
                    "grup": alan.grup, "en_az": alan.en_az, "en_cok": alan.en_cok, "adim": alan.adim,
                    "ipucu": alan.ipucu, "etki": alan.etki, "birim": alan.birim, "deger": getattr(a, k), "varsayilan": ortam[k],
                    "degisti": x is not None and getattr(a, k) != ortam[k], "degistiren": x.degistiren if x else None,
                    "zaman": x.zaman.isoformat() if x else None})
    return out


def kaydet(a, oturum_fabrikasi, degerler: dict, kullanici: str | None) -> list[str]:
    """{anahtar: değer} kaydeder; değer None ise kayıt silinir (ortam değişkenine döner). Önce hepsini doğrular
    (biri hatalıysa hiçbiri kaydedilmez). Döner: değişen anahtarlar."""
    bilinmeyen = [k for k in degerler if k not in ALANLAR]
    if bilinmeyen:
        raise ValueError("bilinmeyen ayar: " + ", ".join(bilinmeyen))
    cozulmus = {k: (None if v is None else _coz(k, v)) for k, v in degerler.items()}
    from .db import simdi

    ortam = _ortam(a)
    with oturum_fabrikasi() as s:
        for k, v in cozulmus.items():
            if v is None or v == ortam[k]:  # varsayılana eşit değer kayıt tutmaz ("varsayılan değil" görünmesin)
                s.execute(delete(SistemAyari).where(SistemAyari.anahtar == k))
                continue
            x = s.get(SistemAyari, k)
            if x is None:
                s.add(SistemAyari(anahtar=k, deger=json.dumps(v), degistiren=kullanici))
            else:
                x.deger, x.degistiren, x.zaman = json.dumps(v), kullanici, simdi()
        s.commit()
    tazele(a, oturum_fabrikasi, ttl=0)
    return list(cozulmus)
