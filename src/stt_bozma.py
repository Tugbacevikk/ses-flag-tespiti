"""Ses tanıma hatası taklidi (eğitim verisi için): cümlelerin bir kopyasında kelimeleri ses tanımanın yaptığı türden
bozar, etiketler aynı kalır. Model böylece "sktir", "siktiğ", "oruspu", "iptall" gibi bozuk yazılmış kelimelerde de
flag'i tanımayı öğrenir. Ses gerekmez (ses toplanamıyor); yalnız metin.

Bozmalar (her kelime ayrı, kelime sınırı değişmez → BILOU hizası bozulmaz):
  sil       : ortadan bir harf düşer            ("siktir" → "sktir")
  degis     : sesçe yakın harfle değişir         ("orospu" → "oruspu", "rezalet" → "rezalat", "kapat" → "kabat")
  kes       : son 1–2 harf düşer                 ("iptal" → "ipta")
  cift      : bir harf iki kez yazılır           ("iptal" → "iptall")
  turkce    : Türkçe harf düzleşir / karışır     ("şikayet" → "sikayet", "ığ" → "ig")
Flag'li kelimeler (özellikle KÜFÜR) daha sık bozulur: kaçırılan küfürlerin çoğu Whisper'ın bozduğu kelimeler.

egit.py --stt-bozma ORAN ile kullanılır: yalnız EĞİTİM kümesine, ORAN kadar satırın bozuk kopyası eklenir;
doğrulama ve test değişmez (ölçüm gerçek STT çıktısıyla yapılır).
"""
from __future__ import annotations

import random

YAKIN = {
    "a": "e", "e": "a", "ı": "i", "i": "ı", "o": "u", "u": "o", "ö": "ü", "ü": "ö",
    "k": "g", "g": "k", "t": "d", "d": "t", "p": "b", "b": "p", "c": "ç", "ç": "c", "s": "z", "z": "s",
    "m": "n", "n": "m", "r": "l", "l": "r", "f": "v", "v": "f",
}
TURKCE = {"ş": "s", "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ü": "u", "s": "ş", "c": "ç", "i": "ı", "o": "ö", "u": "ü"}
SESLI = set("aeıioöuü")


def kelime_boz(k: str, r: random.Random) -> str:
    """Tek kelimeyi bir kez boz (değişmediyse aynısı döner). Yalnız harflerden oluşan 3+ harfli kelimeler."""
    if len(k) < 3 or not k.isalpha():
        return k
    islemler = ["degis", "degis", "sil", "turkce", "kes", "cift"]
    for _ in range(4):
        islem = r.choice(islemler)
        if islem == "sil" and len(k) >= 4:
            i = r.randrange(1, len(k) - 1)
            yeni = k[:i] + k[i + 1:]
        elif islem == "degis":
            yerler = [i for i, h in enumerate(k) if h in YAKIN and i > 0]
            if not yerler:
                continue
            i = r.choice(yerler)
            yeni = k[:i] + YAKIN[k[i]] + k[i + 1:]
        elif islem == "turkce":
            yerler = [i for i, h in enumerate(k) if h in TURKCE]
            if not yerler:
                continue
            i = r.choice(yerler)
            yeni = k[:i] + TURKCE[k[i]] + k[i + 1:]
        elif islem == "kes" and len(k) >= 5:
            yeni = k[: -r.choice((1, 2))]
        elif islem == "cift":
            i = r.randrange(1, len(k))
            yeni = k[:i] + k[i] + k[i:]
        else:
            continue
        if yeni != k:
            return yeni
    return k


def satir_boz(satir: dict, r: random.Random, oran_normal: float = 0.12, oran_flag: float = 0.25,
              oran_kufur: float = 0.45) -> dict | None:
    """Satırın bozuk kopyası (kimlik sonuna "-bz"); hiçbir kelime değişmediyse None. Etiketler ve bağlam aynen."""
    tokenler, etiketler = satir["tokenler"], satir["etiketler"]
    yeni = []
    for t, e in zip(tokenler, etiketler):
        p = oran_kufur if e.endswith("-KUFUR") else oran_flag if e != "O" else oran_normal
        yeni.append(kelime_boz(t, r) if r.random() < p else t)
    if yeni == tokenler:  # hiçbiri seçilmediyse bozulabilen bir kelime zorla bozulur (kopya boşa gitmesin)
        adaylar = [i for i, t in enumerate(tokenler) if len(t) >= 3 and t.isalpha()]
        if adaylar:
            i = r.choice(adaylar)
            yeni[i] = kelime_boz(tokenler[i], r)
    if yeni == tokenler:
        return None
    return {**satir, "id": satir["id"] + "-bz", "tokenler": yeni}


def bozuk_kopyalar(satirlar: list[dict], oran: float, tohum: int = 42) -> list[dict]:
    """Satırların yaklaşık oran kadarının bozuk kopyası; flag'li satırlar iki kat olasılıkla seçilir
    (flag'siz satırın bozulması da gerekli: bozuk olağan kelimede yanlış alarm vermemeyi öğrenir)."""
    r = random.Random(tohum)
    out = []
    for s in satirlar:
        flagli = any(e != "O" for e in s["etiketler"])
        if r.random() < min(1.0, oran * (2 if flagli else 1)):
            b = satir_boz(s, r)
            if b is not None:
                out.append(b)
    return out
