"""Kişisel veri maskeleme (KVKK). STT çıktısı veritabanına yazılmadan ÖNCE uygulanır; maskesiz metin saklanmaz.

Telefonda kişisel veri çoğunlukla SÖYLENEN SAYI DİZİSİ olarak geçer: kart numarası, TC kimlik, telefon, IBAN,
müşteri/abone numarası. STT bunları kelimeyle ("beş yüz otuz iki ...") ya da rakamla yazar. Kural:
  - art arda en az MIN_SAYI_KELIME sayı kelimesi, ya da toplam en az MIN_RAKAM rakam → [NUMARA]
    (kısa sayılar kalır: "üç gündür", "iki bin yirmi dört", "150 lira")
  - e-posta: "@" içeren ya da sesle söylenen "... et/at gmail nokta com", "at hotmail com", "et gmail.com" → [EPOSTA]
Kelimenin zamanı korunur (sesteki yeri belli kalsın); "maske" alanı işaretlenir.
"""
from __future__ import annotations

import re

SAYI_KELIMELERI = {
    "sıfır", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz", "on", "yirmi", "otuz", "kırk",
    "elli", "altmış", "yetmiş", "seksen", "doksan", "yüz", "bin", "milyon",
}
MIN_SAYI_KELIME = 5
MIN_RAKAM = 7
_RAKAM = re.compile(r"^\d[\d.\-/]*$")
_EPOSTA_SAGLAYICI = re.compile(r"^(gmail|hotmail|yahoo|outlook|icloud|yandex|mail)(\.com(\.tr)?)?$")
_ALAN_SONU = {"com", "net", "org", "tr", "edu"}


def _sade(k: str) -> str:
    return k.replace("I", "ı").replace("İ", "i").lower().strip(".,!?;:'\"")


def _sayi_mi(k: str) -> bool:
    s = _sade(k)
    return s in SAYI_KELIMELERI or bool(_RAKAM.match(s))


def maskele(kelimeler: list[dict]) -> int:
    """kelimeler: [{"metin", "bas", "bit", ...}] — yerinde değiştirir, maskelenen kelime sayısını döner."""
    n, i, sayi = len(kelimeler), 0, 0
    metin = [_sade(k["metin"]) for k in kelimeler]
    hedef: list[tuple[int, int, str]] = []
    while i < n:
        if _sayi_mi(metin[i]):
            j = i
            while j + 1 < n and _sayi_mi(metin[j + 1]):
                j += 1
            rakam = sum(len(re.sub(r"\D", "", metin[x])) for x in range(i, j + 1))
            if j - i + 1 >= MIN_SAYI_KELIME or rakam >= MIN_RAKAM:
                hedef.append((i, j, "[NUMARA]"))
            i = j + 1
            continue
        if "@" in metin[i]:
            hedef.append((i, i, "[EPOSTA]"))
        elif metin[i] in ("et", "at") and i + 1 < n and _EPOSTA_SAGLAYICI.match(metin[i + 1]):
            bas = max(0, i - 1)  # kullanıcı adı genelde tek kelime
            bit = i + 1
            while bit + 1 < n:  # "nokta com", "com", "com nokta tr" — alan adının sonu da maskelenir
                if metin[bit + 1] == "nokta" and bit + 2 < n and metin[bit + 2] in _ALAN_SONU:
                    bit += 2
                elif metin[bit + 1] in _ALAN_SONU:
                    bit += 1
                else:
                    break
            hedef.append((bas, bit, "[EPOSTA]"))
            i = bit
        i += 1
    for bas, bit, etiket in hedef:
        for x in range(bas, bit + 1):
            kelimeler[x]["metin"] = etiket
            kelimeler[x]["maske"] = True
            sayi += 1
    return sayi
