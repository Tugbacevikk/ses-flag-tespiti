"""Çeşitli çağrı senaryoları üretir. Her diyalog farklı bir kombinasyondan doğar."""
from __future__ import annotations

import random

SEKTORLER = {
    "GSM operatörü": ["hat", "paket", "fatura", "çekim gücü", "roaming"],
    "internet servis sağlayıcı": ["fiber internet", "modem", "kesinti", "taahhüt", "hız"],
    "banka": ["kredi kartı", "aidat", "havale", "hesap", "mobil uygulama"],
    "kargo firması": ["gönderi", "teslimat", "kayıp paket", "kurye", "şube"],
    "e-ticaret sitesi": ["sipariş", "iade", "ürün", "üyelik", "kampanya"],
    "elektrik dağıtım şirketi": ["kesinti", "sayaç", "fatura", "abonelik"],
    "dijital platform (dizi/müzik)": ["üyelik", "abonelik ücreti", "yayın", "uygulama"],
    "sigorta şirketi": ["poliçe", "hasar dosyası", "prim", "kasko"],
}

MUSTERI_TIPLERI = [
    "sakin ve kibar", "sinirli ve sabırsız", "çok sinirli, bağırıyor", "yaşlı, nazik ama bıkkın",
    "genç, sokak ağzıyla konuşan", "kibar ama kararlı", "alaycı", "yorgun ve bıkmış",
    "aceleci", "kafası karışık",
]

# Hangi flag'lerin geçeceği. Hiç flag olmayan ve "tuzak" diyaloglar da önemli.
FLAG_KOMBINASYONLARI = [
    (["SIKAYET"], 15),
    (["IPTAL"], 10),
    (["SIKAYET", "IPTAL"], 20),
    (["SIKAYET", "KUFUR"], 10),
    (["SIKAYET", "IPTAL", "KUFUR"], 10),
    (["KUFUR"], 5),
    (["SIKAYET", "IADE"], 12),
    (["IADE"], 6),
    (["SIKAYET", "IPTAL", "IADE"], 8),
    ([], 15),          # hiç flag yok — sıradan bilgi/işlem çağrısı
    (["TUZAK"], 15),   # flag'e benzeyen ama flag olmayan ifadeler
]

KONUSMA_TARZLARI = [
    # Not: "kesik", "yavaş", "dolgu kelimeli" gibi tarzlar küçük modellerde "Mer... hem..." kekelemesine
    # yol açtığı için çıkarıldı. STT çıktısında zaten "..." olmaz.
    "resmi", "günlük", "devrik cümleli", "arada 'yani', 'şey' diyen", "kısa cevaplar veren", "uzun açıklamalı",
]


# --sikayet-cesitle: modelin en çok kaçırdığı şikâyetler kalıp kelimesiz, günlük dille anlatılanlar.
# Bu ekler yalnız o seçenekle kullanılır (eski üretimler kaldığı yerden aynı senaryolarla devam etsin diye).
EK_SEKTORLER = {
    "yemek sipariş uygulaması": ["geç gelen sipariş", "eksik ürün", "soğuk yemek", "kurye"],
    "beyaz eşya teknik servisi": ["randevu", "tamir", "yedek parça", "garanti"],
    "havayolu": ["rötar", "kayıp bagaj", "bilet değişikliği", "check-in"],
    "hastane randevu hattı": ["randevu", "sıra", "sonuç", "doktor"],
    "belediye çağrı merkezi": ["su kesintisi", "çöp", "yol", "fatura"],
    "araç kiralama": ["depozito", "hasar", "teslim", "rezervasyon"],
}
SIKAYET_BICIMLERI = [
    "şikâyetini 'şikâyet', 'rezalet', 'berbat' gibi kelimeler KULLANMADAN, başından geçenleri anlatarak dile getirsin "
    "(ör. 'iki gün dediniz, bir oldu iki oldu bugün beşinci gün')",
    "kaçıncı kez aradığını vurgulasın, her seferinde başka şey söylendiğini anlatsın",
    "kibar ama açıkça memnuniyetsiz olsun (ör. 'açıkçası hiç beklemezdim sizden', 'bu olmamalıydı')",
    "alaycı, iğneleyici konuşsun (ör. 'ne güzel hizmet ama, aferin size')",
    "sorunu bir örnekle, tarih ve sayılar vererek anlatsın (ör. 'üç faturadır fazladan 40 lira çekiliyor')",
    "kendisine söz verilip tutulmadığını anlatsın (ör. 'beni arayacaktınız, arayan olmadı')",
    "temsilcinin ya da çalışanın davranışından yakınsın (ör. 'kuryeniz kapıda bana bağırdı')",
    "başkasıyla kıyaslasın (ör. 'komşumunki aynı gün geldi, benimki hâlâ yok')",
    "sorunun hayatını nasıl etkilediğini anlatsın (ör. 'evden çalışıyorum, iki gündür iş yapamıyorum')",
    "kısa ve kesik cümlelerle, bıkkın bir sesle sorunu tekrar tekrar söylesin",
]


# --giden: şirketin müşteriyi aradığı çağrılar (rol ve konuşmacı modelleri hep gelen aramayla eğitiliyordu;
# giden aramada telefonu ilk açan müşteri olduğundan roller ters bulunuyordu)
GIDEN_KONULAR = ["memnuniyet anketi", "kurulum / servis sonrası takip", "kampanya ve tarife teklifi",
                 "gecikmiş ödeme hatırlatma", "randevu teyidi", "teslimat bilgilendirme", "sözleşme yenileme",
                 "arıza kaydı sonrası geri dönüş", "kimlik / adres bilgisi güncelleme", "anket sonrası şikâyet takibi"]


# --halk-agzi: gerçek çağrıda kaçan şikâyetler (08.12, YouTube anket çağrısı): şiveli, hikâye anlatır gibi, yemin
# eden ("vallahi"), ürünü argo sıfatla kötüleyen ("dandik" küfür DEĞİL), daha önce şikâyet ettiğini anlatan,
# anket sorusuna kısa olumsuz cevap veren ("yok, kalmadım") müşteriler. Modelimiz bu dili hiç görmemişti.
HALK_AGZI_TIPLERI = [
    "Anadolu'dan yaşlı bir amca; şiveli, yöresel kelimelerle konuşuyor ('hele', 'bacım', 'evladım', 'gardaş')",
    "köyden arayan orta yaşlı bir teyze; olayı baştan sona uzun uzun anlatıyor, konudan konuya geçiyor",
    "eğitimi az, cümleleri devrik ve uzun, sık sık 'vallahi', 'billahi', 'Allah razı olsun' diyen bir adam",
    "sinirli bir esnaf; sokak ağzıyla, 'kardeşim', 'abi' diye hitap ederek, beddua edip ('Allah belanı versin') "
    "ama küfür etmeden konuşuyor",
    "yaşlı bir kadın; telefonu zor duyuyor, aynı şeyi birkaç kez tekrarlıyor, şikâyetini dert yanar gibi anlatıyor",
]
HALK_AGZI_TARZLARI = [
    "hikâye anlatır gibi, uzun ve devrik cümlelerle; 'bak şimdi', 'neyse', 'ondan sonra' diye bağlayarak",
    "yöresel ağızla, kelimeleri kısaltarak ve yutarak (ör. 'gelmeyo', 'diyolar', 'n'apıcaz')",
    "kısa kesik cevaplar, arada uzun bir dert yanma",
]
HALK_AGZI_SIKAYET = [
    "ürünü ya da hizmeti argo ve gündelik sıfatlarla kötülesin (ör. 'dandik', 'çürük', 'zırt pırt bozuluyor', "
    "'iki paralık') — bunlar KÜFÜR DEĞİL, ŞİKÂYETTİR",
    "daha önce şikâyet ettiğini anlatsın (ör. 'şikâyette bulundum', 'tüketiciye yazdım', 'kaç kere aradım "
    "dinleyen yok')",
    "temsilcinin 'memnun kaldınız mı' sorusuna önce kısaca olumsuz cevap versin ('yok, kalmadım', 'hiç memnun "
    "değilim'), sonra uzun uzun nedenini anlatsın",
    "sorunu yemin ederek ve hayatından örneklerle anlatsın (ör. 'vallahi iki gecedir uyuyamıyoruz', 'karı koca "
    "yatakta duramıyoruz')",
    "servis çalışanının ona söylediklerini aktararak sitem etsin (ör. 'adam geldi, siz yanlış kurmuşsunuz dedi, "
    "ben mi kurdum!')",
]


def halk_agzi_yap(s: dict, rng: random.Random) -> dict:
    """Senaryoyu halk ağzıyla konuşan müşteriye çevirir; şikâyet içermiyorsa şikâyet de ekler (asıl hedef o).
    Flag'siz ve TUZAK senaryolar olduğu gibi kalır (halk ağzıyla ama şikâyetsiz): yanlış alarmı önlemek için."""
    tip, tarz = rng.choice(HALK_AGZI_TIPLERI), rng.choice(HALK_AGZI_TARZLARI)
    if not s["flagler"] or s["flagler"] == ["TUZAK"]:
        return {**s, "musteri_tipi": tip, "konusma_tarzi": tarz, "sikayet_bicimi": None, "halk_agzi": True}
    flagler = s["flagler"] if "SIKAYET" in s["flagler"] else ["SIKAYET", *s["flagler"]]
    return {**s, "musteri_tipi": tip, "konusma_tarzi": tarz, "flagler": flagler,
            "sikayet_bicimi": rng.choice(HALK_AGZI_SIKAYET), "halk_agzi": True}


def giden_senaryo(rng: random.Random) -> dict:
    tum = {**SEKTORLER, **EK_SEKTORLER}
    flagler = rng.choices([k for k, _ in FLAG_KOMBINASYONLARI], weights=[w for _, w in FLAG_KOMBINASYONLARI])[0]
    return {"sektor": rng.choice(list(tum)), "konu": rng.choice(GIDEN_KONULAR), "yon": "giden",
            "musteri_tipi": rng.choice(MUSTERI_TIPLERI), "konusma_tarzi": rng.choice(KONUSMA_TARZLARI),
            "flagler": flagler, "sira_sayisi": rng.randint(6, 14),
            "sikayet_bicimi": rng.choice(SIKAYET_BICIMLERI) if "SIKAYET" in flagler else None}


def senaryo_uret(rng: random.Random, sikayet_cesitle: bool = False) -> dict:
    if sikayet_cesitle:
        tum = {**SEKTORLER, **EK_SEKTORLER}
        sektor = rng.choice(list(tum))
        flagler = rng.choices([k for k, _ in FLAG_KOMBINASYONLARI], weights=[w for _, w in FLAG_KOMBINASYONLARI])[0]
        return {
            "sektor": sektor, "konu": rng.choice(tum[sektor]), "musteri_tipi": rng.choice(MUSTERI_TIPLERI),
            "konusma_tarzi": rng.choice(KONUSMA_TARZLARI), "flagler": flagler, "sira_sayisi": rng.randint(6, 16),
            "sikayet_bicimi": rng.choice(SIKAYET_BICIMLERI) if "SIKAYET" in flagler else None,
        }
    sektor = rng.choice(list(SEKTORLER))
    flagler = rng.choices(
        [k for k, _ in FLAG_KOMBINASYONLARI], weights=[w for _, w in FLAG_KOMBINASYONLARI]
    )[0]
    return {
        "sektor": sektor,
        "konu": rng.choice(SEKTORLER[sektor]),
        "musteri_tipi": rng.choice(MUSTERI_TIPLERI),
        "konusma_tarzi": rng.choice(KONUSMA_TARZLARI),
        "flagler": flagler,
        "sira_sayisi": rng.randint(6, 16),
    }
