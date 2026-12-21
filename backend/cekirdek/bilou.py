"""LLM'in ürettiği span (öbek) etiketlerini kelime bazlı BILOU etiketlerine çevirir.

Girdi (bir konuşma sırası):
    metin  = "bu salak internet yine çekmiyor"
    flagler = [{"tur": "SIKAYET", "metin": "bu salak internet yine çekmiyor"},
               {"tur": "KUFUR",   "metin": "salak"}]
Çıktı:
    tokenler = ["bu", "salak", "internet", "yine", "çekmiyor"]
    etiketler = ["U-SIKAYET", "U-KUFUR", "B-SIKAYET", "I-SIKAYET", "L-SIKAYET"]
"""
from __future__ import annotations

import re

ETIKETLER = ["SIKAYET", "IPTAL", "KUFUR", "IADE"]
ONCELIK = {"SIKAYET": 1, "IADE": 2, "IPTAL": 3, "KUFUR": 4}  # yüksek olan kazanır

# Kelimeler (Türkçe harfler, rakamlar, kesme işaretli ekler: "Türk Telekom'un") ve noktalama ayrı token
_TOKEN_RE = re.compile(r"\w+(?:['’]\w+)*|[^\w\s]", re.UNICODE)
_KENAR = " \t\n.,;:!?…\"'“”‘’()-–—"


def tokenize(metin: str) -> list[tuple[str, int, int]]:
    """(token, başlangıç, bitiş) listesi döner."""
    return [(m.group(), m.start(), m.end()) for m in _TOKEN_RE.finditer(metin)]


def span_bul(metin: str, parca: str, kullanilan: set[tuple[int, int]]) -> tuple[int, int] | None:
    """Flag metnini konuşma içinde bulur (büyük/küçük harf duyarsız, daha önce kullanılmamış ilk eşleşme)."""
    parca = parca.strip(_KENAR)
    if not parca:
        return None
    desen = re.compile(r"\s+".join(map(re.escape, parca.split())), re.IGNORECASE)
    for m in desen.finditer(metin):
        if (m.start(), m.end()) not in kullanilan:
            return m.start(), m.end()
    return None


def bilou_cevir(metin: str, flagler: list[dict]) -> tuple[list[str], list[str], list[str]]:
    """BILOU etiketleri üretir. Üçüncü değer: bulunamayan flagler için uyarılar."""
    tokenler = tokenize(metin)
    # her token için (tür, span_id) — None = O
    atama: list[tuple[str, int] | None] = [None] * len(tokenler)
    uyarilar: list[str] = []
    kullanilan: set[tuple[int, int]] = set()
    kapsam: dict[int, int] = {}

    for span_id, f in enumerate(flagler):
        tur = f.get("tur", "").upper()
        if tur not in ONCELIK:
            uyarilar.append(f"bilinmeyen tür: {tur!r}")
            continue
        if isinstance(f.get("bas"), int) and isinstance(f.get("bit"), int):
            # kelime numarasıyla verilmiş öbek (yeni uret.py çıktısı)
            if not 0 <= f["bas"] <= f["bit"] < len(tokenler):
                uyarilar.append(f"geçersiz aralık: {f['bas']}-{f['bit']}")
                continue
            yer = (tokenler[f["bas"]][1], tokenler[f["bit"]][2])
        else:
            yer = span_bul(metin, f.get("metin", ""), kullanilan)
            if yer is None:
                uyarilar.append(f"bulunamadı: {f.get('metin')!r}")
                continue
        kullanilan.add(yer)
        bas, bit = yer
        for i, (tok, tb, tbit) in enumerate(tokenler):
            if tb >= bas and tbit <= bit and re.search(r"\w", tok):
                # öbeğin başta kapladığı kelime sayısı (üstüne başka öbek yazılmadan önce): kırıntıyı tanımak için
                kapsam[span_id] = kapsam.get(span_id, 0) + 1
            if tb >= bas and tbit <= bit and not tok.strip(_KENAR) == "":
                mevcut = atama[i]
                if mevcut is None or ONCELIK[tur] > ONCELIK[mevcut[0]]:
                    atama[i] = (tur, span_id)

    # Ardışık ve aynı span_id'ye sahip tokenler bir öbek oluşturur
    etiketler = ["O"] * len(tokenler)
    i = 0
    while i < len(tokenler):
        if atama[i] is None:
            i += 1
            continue
        j = i
        while j + 1 < len(tokenler) and atama[j + 1] == atama[i]:
            j += 1
        tur = atama[i][0]
        kelime = sum(1 for k in range(i, j + 1) if re.search(r"\w", tokenler[k][0]))
        if kelime <= 1 and kelime < kapsam.get(atama[i][1], 0):
            # Bölünmüş öbekten kalan tek kelimelik kırıntı ("bu SALAK sistem" → "bu", "sistem"):
            # tek başına şikâyet/iptal anlamı taşımaz, modele yanlış örnek olur → O
            i = j + 1
            continue
        if i == j:
            etiketler[i] = f"U-{tur}"
        else:
            etiketler[i] = f"B-{tur}"
            for k in range(i + 1, j):
                etiketler[k] = f"I-{tur}"
            etiketler[j] = f"L-{tur}"
        i = j + 1

    return [t[0] for t in tokenler], etiketler, uyarilar


def bilou_to_spans(tokenler: list[str], etiketler: list[str]) -> list[dict]:
    """Modelin tahmin ettiği BILOU etiketlerini tekrar flag listesine çevirir (çıkarım aşaması için)."""
    spanlar, aktif = [], None
    for i, et in enumerate(etiketler):
        if et == "O":
            if aktif:  # L'siz biten öbeği de kabul et
                spanlar.append(aktif)
            aktif = None
            continue
        on, tur = et.split("-", 1)
        if on == "U":
            if aktif:
                spanlar.append(aktif)
            spanlar.append({"tur": tur, "bas": i, "bit": i})
            aktif = None
        elif on == "B":
            if aktif:
                spanlar.append(aktif)
            aktif = {"tur": tur, "bas": i, "bit": i}
        elif on in ("I", "L") and aktif and aktif["tur"] == tur:
            aktif["bit"] = i
            if on == "L":
                spanlar.append(aktif)
                aktif = None
        else:  # bozuk dizi (ör. B'siz I) — affedici davran, yeni öbek başlat
            if aktif:
                spanlar.append(aktif)
            aktif = {"tur": tur, "bas": i, "bit": i}
            if on == "L":
                spanlar.append(aktif)
                aktif = None
    if aktif:
        spanlar.append(aktif)
    for s in spanlar:
        s["metin"] = " ".join(tokenler[s["bas"]: s["bit"] + 1])
    return spanlar
