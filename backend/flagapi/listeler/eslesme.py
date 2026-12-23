"""Kelime listesi eşleşmesi: Türkçe katlama, ifade normalleştirme, ekli/esnek eşleşme, BILOU yardımcıları."""
from __future__ import annotations

import re

YERLESIK = {
    "SIKAYET": {"ad": "Şikâyet", "kisa": "ŞİK", "kimde": "MUSTERI"},
    "IPTAL": {"ad": "İptal", "kisa": "İPT", "kimde": "MUSTERI"},
    "KUFUR": {"ad": "Küfür", "kisa": "KÜF", "kimde": "HEPSI"},
    "IADE": {"ad": "İade", "kisa": "İAD", "kimde": "MUSTERI"},
}
KIMDE = ("MUSTERI", "TEMSILCI", "HEPSI")
TIPLER = ("ara", "haric")
EK_ALAN_EN_AZ = 4  # bu uzunluk ve üstündeki kelimeler ekli hâliyle de eşleşir
_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")
_NOKTALAMA = ".,!?;:'\"()[]…-–—"


def katla(metin: str) -> str:
    return metin.replace("I", "ı").replace("İ", "i").lower().translate(_KATLA)


def ifade_normal(ifade: str) -> str:
    """Saklanan biçim: katlanmış, noktalamasız, tek boşluklu."""
    return " ".join(w.strip(_NOKTALAMA) for w in katla(ifade).split() if w.strip(_NOKTALAMA))


def tur_kodu(ad: str) -> str:
    """"Rakip firma" → "RAKIP_FIRMA" (en çok 16 karakter; BILOU etiketinde "B-RAKIP_FIRMA")."""
    kod = re.sub(r"[^A-Z0-9]+", "_", katla(ad).upper()).strip("_")[:16].strip("_")
    if not kod or not kod[0].isalpha():
        kod = ("T_" + kod)[:16]
    return kod


def _kelime_eslesir(kalip: str, kelime: str) -> bool:
    return kelime == kalip or (len(kalip) >= EK_ALAN_EN_AZ and kelime.startswith(kalip))


# ---------------------------------------------------------------- esnek eşleşme (ses tanımanın bozduğu kelime)
ESNEK_EN_AZ = 5  # yalnız bu uzunluk ve üstündeki tek kelimelik ifadelerde 1 harf farkına izin verilir


def _bir_fark(a: str, b: str) -> bool:
    """a ile b arasında en çok bir düzenleme var mı (harf ekleme, silme, değiştirme ya da yan yana iki harfin yer
    değiştirmesi)."""
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        fark = [i for i in range(la) if a[i] != b[i]]
        return len(fark) == 1 or (len(fark) == 2 and fark[1] == fark[0] + 1
                                  and a[fark[0]] == b[fark[1]] and a[fark[1]] == b[fark[0]])
    if la > lb:
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def esnek_eslesir(kalip: str, kelime: str, normal: frozenset[str], kaliplar: tuple[str, ...] = ()) -> bool:
    """Ses tanımanın bir harfini bozduğu kelime ("sktir", "siktiğ" → "siktir"). Tam/ekli eşleşmeyen kelimeler için.
    Kurallar (yanlış alarmı sınırlamak için):
      - kalıp en az ESNEK_EN_AZ harf, ilk harf aynı;
      - kelimenin başı kalıptan tek harfle ya da yan yana iki harfin yer değiştirmesiyle farklı (kalanı ek sayılır:
        "siktiğimin"); harf düşmesi/eklenmesi yalnız eksiz kelimede ("sktir", "orspu"; "pisikolog" → "pislik" olmaz);
      - kelime kalıbın yarım kalmış hâli değil ("sıktı" → "siktir" değil);
      - kelime bilinen olağan bir kelimeyle başlamıyor (normal: flag modelinin sözlüğündeki bütün kelimeler, 4+ harf,
        katlanmış; "iptal" → "aptal", "şekerim" → "sikerim" olmaz). kaliplar: aynı listenin kalıpları (sözlükteki
        küfürler olağan kelime sayılmaz)."""
    if len(kalip) < ESNEK_EN_AZ or not kelime or kelime[0] != kalip[0] or len(kelime) < len(kalip) - 1:
        return False
    if kalip.startswith(kelime):
        return False
    n = len(kalip)
    degisik = len(kelime) >= n and _bir_fark(kelime[:n], kalip)  # bir harf değişmiş/yer değişmiş; kalanı ek olabilir
    eksik_fazla = len(kelime) in (n - 1, n + 1) and _bir_fark(kelime, kalip)  # harf düşmüş/eklenmiş: ek yokken
    if not (degisik or eksik_fazla):
        return False
    for n in range(4, len(kelime) + 1):
        bas = kelime[:n]
        if bas in normal and not any(_kelime_eslesir(k, bas) for k in kaliplar):
            return False
    return True


_NORMAL_ONBELLEK: dict[str, frozenset[str]] = {}


def normal_kelimeler(tokenizer_yolu: str) -> frozenset[str]:
    """Flag modelinin sözlüğündeki bütün kelimeler (WordPiece: "##" ile başlamayan, yalnız harf, 4+ harf), katlanmış.
    Olağan Türkçe kelimelerin yaklaşık listesi; esnek eşleşmede yanlış alarmı keser. Dosya yoksa boş küme."""
    if tokenizer_yolu not in _NORMAL_ONBELLEK:
        import json
        from pathlib import Path

        kume: set[str] = set()
        try:
            v = json.loads(Path(tokenizer_yolu).read_text(encoding="utf-8"))["model"]["vocab"]
            ogeler = v.keys() if isinstance(v, dict) else (x[0] for x in v)
            kume = {katla(w) for w in ogeler if len(w) >= 4 and w.isalpha()}
        except (OSError, KeyError, ValueError):
            pass
        _NORMAL_ONBELLEK[tokenizer_yolu] = frozenset(kume)
    return _NORMAL_ONBELLEK[tokenizer_yolu]


def ifade_bul(ifadeler: list[tuple[str, ...]], kelimeler: list[str],
              normal: frozenset[str] | None = None) -> list[tuple[int, int, int]]:
    """Kelimelerde geçen ifadeler: [(bas, bit, ifade sırası)] (iki uç dahil, çakışmasız, soldan sağa; aynı yerde
    başlayan ifadelerden en uzunu). normal verilirse tek kelimelik ifadeler bir harf farkla da eşleşir
    (esnek_eslesir; önce tam eşleşme denenir)."""
    k = [katla(x).strip(_NOKTALAMA) for x in kelimeler]
    sirali = sorted(range(len(ifadeler)), key=lambda j: -len(ifadeler[j]))
    tekler = tuple(f[0] for f in ifadeler if len(f) == 1)
    sonuc, i = [], 0
    while i < len(k):
        bulunan = next((j for j in sirali if ifadeler[j] and i + len(ifadeler[j]) <= len(k)
                        and all(_kelime_eslesir(p, k[i + n]) for n, p in enumerate(ifadeler[j]))), None)
        if bulunan is None and normal is not None:
            bulunan = next((j for j in sirali if len(ifadeler[j]) == 1
                            and esnek_eslesir(ifadeler[j][0], k[i], normal, tekler)), None)
        if bulunan is None:
            i += 1
            continue
        bit = i + len(ifadeler[bulunan]) - 1
        sonuc.append((i, bit, bulunan))
        i = bit + 1
    return sonuc


def bilou_etiketleri(bas: int, bit: int, tur: str) -> list[str]:
    if bas == bit:
        return [f"U-{tur}"]
    return [f"B-{tur}"] + [f"I-{tur}"] * (bit - bas - 1) + [f"L-{tur}"]


def span_turu(et: str) -> str | None:
    return et.split("-", 1)[1] if et != "O" and "-" in et else None
