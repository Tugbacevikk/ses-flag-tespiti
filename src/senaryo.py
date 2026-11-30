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
    "sakin ve kibar", "sinirli ve sabırsız", "çok sinirli, bağırıyor", "yaşlı, yavaş konuşan",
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
    ([], 15),          # hiç flag yok — sıradan bilgi/işlem çağrısı
    (["TUZAK"], 15),   # flag'e benzeyen ama flag olmayan ifadeler
]

KONUSMA_TARZLARI = [
    "resmi", "günlük", "devrik cümleli ve yarım cümleli", "bol dolgu kelimeli (yani, şey, ıı)",
    "kısa ve kesik", "uzun açıklamalı",
]


def senaryo_uret(rng: random.Random) -> dict:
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
