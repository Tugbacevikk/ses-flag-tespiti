"""Eğitim verisi için küfür güvenlik ağı: LLM'in atladığı açık küfürleri bulur.

ÇALIŞAN SİSTEMDE KULLANILMAZ (kelimeye bağlı kural istemiyoruz; model bağlamdan öğrenir). Yalnızca
etiketli veride "açık küfür var ama KUFUR etiketi yok" durumunu yakalamak için.

Kök listesi kaynağı: Tugbacevikk/sesli-asistan-gateway src/sesli_asistan/gateway/core/phrases.py ABUSE_WORDS
(katlanmış yazım: ç→c, ğ→g, ı→i, ö→o, ş→s, ü→u). "mal", "it" gibi günlük anlamı olan kelimeler kasten yok.
"""
from __future__ import annotations

_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")

KOKLER = {
    "siktir", "sikeyim", "sikim", "sikik", "sikerim", "sikicem", "amk", "aq", "amina", "amuna", "aminakoyim",
    "orospu", "pic", "yarrak", "yarak", "got", "gotveren", "gotunu", "bok", "boktan", "ibne", "pezevenk",
    "kahpe", "kaltak", "pust", "gavat", "dangalak", "gerizekali", "salak", "aptal", "embesil", "beyinsiz",
    "serefsiz", "haysiyetsiz", "ahlaksiz", "pislik", "rezilsiniz", "geber", "defol", "avanak", "anani", "ananin",
    "manyak", "ahmak", "hiyar", "hayvan herif", "it oglu", "kopek oglu",
    "ulan", "lan",  # argo hitap; etiket kuralında KÜFÜR (09.12: halk ağzı verisinde etiketsiz kaldı, model unuttu)
    # beddua = hakaret (09.12 kararı, K-017); STT "belasında" gibi yazabiliyor
    "belani versin", "belasini versin", "belasinda versin", "belanizi versin", "belalarini versin", "kahretsin",
}
_UZUN = tuple(k for k in KOKLER if len(k) >= 5 and " " not in k)   # ek alabilir: "salaksınız", "orospunun"
_KISA = {k for k in KOKLER if len(k) < 5}                            # tam kelime: "amk", "pic", "got"
_IKILI = [tuple(k.split()) for k in KOKLER if " " in k]


def katla(k: str) -> str:
    return k.replace("I", "ı").replace("İ", "i").lower().translate(_KATLA)


def kufur_bul(kelimeler: list[str]) -> list[tuple[int, int]]:
    """Açık küfür geçen kelime aralıkları [(bas, bit)]. "orospu çocuğu" gibi ikililer tek öbek."""
    k = [katla(x) for x in kelimeler]
    sonuc, i = [], 0
    while i < len(k):
        ikili = next((n for n in _IKILI if tuple(k[i:i + 2]) == n or
                      (i + 1 < len(k) and k[i] == n[0] and k[i + 1].startswith(n[1]))), None)
        if ikili:
            sonuc.append((i, i + 1))
            i += 2
            continue
        if k[i] in _KISA or (len(k[i]) >= 5 and k[i].startswith(_UZUN)):
            bit = i + 1 if k[i].startswith("orospu") and i + 1 < len(k) and k[i + 1].startswith("cocu") else i
            sonuc.append((i, bit))
            i = bit + 1
            continue
        i += 1
    return sonuc
