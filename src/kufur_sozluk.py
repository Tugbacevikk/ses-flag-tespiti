"""Açık küfür sözlüğü (güvenlik ağı): LLM'in ya da flag modelinin atladığı açık küfürleri bulur.

İki yerde kullanılır: (1) eğitim verisinde "açık küfür var ama KUFUR etiketi yok" durumunu yakalamak,
(2) çalışan sistemde (KUFUR_SOZLUK=1, varsayılan) modelin KÜFÜR demediği yerde listedeki kelime geçerse KÜFÜR
eklemek — müşteri ve temsilci satırlarında. Asıl karar yine modelindir; sözlük yalnız kaçanı ekler, hiçbir
flag'i silmez. Ek kelimeler: KUFUR_LISTESI dosyası (her satıra bir kelime ya da iki kelimelik ifade).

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


def katla(k: str) -> str:
    return k.replace("I", "ı").replace("İ", "i").lower().translate(_KATLA)


def liste_oku(yol) -> set[str]:
    """Ek küfür listesi dosyası: her satıra bir kelime/ifade; # ile başlayan satır yorum. Katlanmış döner."""
    from pathlib import Path

    out = set()
    for satir in Path(yol).read_text(encoding="utf-8").splitlines():
        s = " ".join(katla(satir.split("#", 1)[0]).split())
        if s:
            out.add(s)
    return out


class Sozluk:
    """kok: ≥ 5 harfli tek kelime ek alabilir ("salaksınız"); < 5 harfli tam eşleşir ("amk"); iki kelimelik ifade
    ikinci kelimesi ek alabilir ("belanı versin" → "belanı versinler")."""

    def __init__(self, kokler: set[str]):
        kokler = {katla(k) for k in kokler}
        self.uzun = tuple(k for k in kokler if len(k) >= 5 and " " not in k)
        self.kisa = {k for k in kokler if len(k) < 5 and " " not in k}
        self.ikili = [tuple(k.split()) for k in kokler if len(k.split()) == 2]

    def bul(self, kelimeler: list[str]) -> list[tuple[int, int]]:
        """Açık küfür geçen kelime aralıkları [(bas, bit)]. "orospu çocuğu" gibi ikililer tek öbek."""
        k = [katla(x).strip(".,!?;:'\"") for x in kelimeler]
        sonuc, i = [], 0
        while i < len(k):
            ikili = next((n for n in self.ikili if tuple(k[i:i + 2]) == n or
                          (i + 1 < len(k) and k[i] == n[0] and k[i + 1].startswith(n[1]))), None)
            if ikili:
                sonuc.append((i, i + 1))
                i += 2
                continue
            if k[i] in self.kisa or (len(k[i]) >= 5 and k[i].startswith(self.uzun)):
                bit = i + 1 if k[i].startswith("orospu") and i + 1 < len(k) and k[i + 1].startswith("cocu") else i
                sonuc.append((i, bit))
                i = bit + 1
                continue
            i += 1
        return sonuc


VARSAYILAN = Sozluk(KOKLER)


def kufur_bul(kelimeler: list[str]) -> list[tuple[int, int]]:
    return VARSAYILAN.bul(kelimeler)
