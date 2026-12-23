"""İnsan düzeltmelerinin (flag sil / tür değiştir / ekle / rol) bir sıraya uygulanması ve BILOU onarımı."""
from __future__ import annotations

from cekirdek.bilou import bilou_to_spans

from .db import Inceleme
from .tur_kurallari import _gorunur, aranan_turler

DUZELTME_KARARI = {"flag_sil": "yanlis", "flag_tur": "tur_degisti", "flag_ekle": "eksik", "flag_dogru": "dogru",
                   "konusmaci": "konusmaci"}




def duzeltme_uygula(sira: dict, islem: str, bas: int | None = None, bit: int | None = None,
                    tur: str | None = None, rol: str | None = None, ozel: dict[str, str] | None = None) -> None:
    """İnsan düzeltmesini bir sıraya uygular (sira: {"konusmaci", "kelimeler"}; yerinde değişir).

    konusmaci : sıranın rolü değişir. Yeni rolde aranmayan türlerin etiketleri "model_etiket"te saklanır;
                rol geri değişince modelin bulduğu flag'ler geri gelir (model yeniden çalışmaz).
    flag_sil  : aralığa değen öbek(ler) kalkar.  flag_tur / flag_ekle: aralık verilen türle etiketlenir
                (değdiği eski öbekler önce kalkar, BILOU bozulmasın).  flag_dogru: değişiklik yok (yalnız kayıt)."""
    kel = [dict(k) for k in sira["kelimeler"]]
    if islem == "konusmaci":
        if not rol:
            raise ValueError("yeni konuşmacı gerekli")
        turler = aranan_turler(rol, sira.get("kanal"), ozel)
        for k in kel:
            ham = k.pop("model_etiket", None) or k.get("etiket", "O")
            k["etiket"] = ham if _gorunur(ham, turler) else "O"
            if ham != "O" and k["etiket"] == "O":
                k["model_etiket"] = ham
        sira["konusmaci"], sira["kelimeler"] = rol, kel
        return
    if bas is None or bit is None or not 0 <= bas <= bit < len(kel):
        raise ValueError(f"kelime aralığı geçersiz ({bas}-{bit}, sırada {len(kel)} kelime var)")
    if islem == "flag_dogru":
        return
    if islem in ("flag_tur", "flag_ekle") and not tur:
        raise ValueError("flag türü gerekli")
    for sp in bilou_to_spans([k["metin"] for k in kel], [k.get("etiket", "O") for k in kel]):
        if sp["bas"] <= bit and sp["bit"] >= bas:
            for j in range(sp["bas"], sp["bit"] + 1):
                kel[j]["etiket"] = "O"
    if islem in ("flag_tur", "flag_ekle"):
        for j in range(bas, bit + 1):
            on = "U" if bas == bit else "B" if j == bas else "L" if j == bit else "I"
            kel[j]["etiket"] = f"{on}-{tur}"
    sira["kelimeler"] = kel


def bilou_onar(etiketler: list[str]) -> list[str]:
    """Bölme/birleştirme sonrası yarım kalan öbekleri düzelt: aynı türden ardışık etiketler tek öbek (B/I/L, U)."""
    out = ["O"] * len(etiketler)
    i = 0
    while i < len(etiketler):
        if etiketler[i] == "O":
            i += 1
            continue
        tur = etiketler[i].split("-", 1)[-1]
        j = i
        while j + 1 < len(etiketler) and etiketler[j + 1] != "O" and etiketler[j + 1].split("-", 1)[-1] == tur \
                and not etiketler[j + 1].startswith(("B-", "U-")):
            j += 1
        if i == j:
            out[i] = f"U-{tur}"
        else:
            out[i], out[j] = f"B-{tur}", f"L-{tur}"
            for k in range(i + 1, j):
                out[k] = f"I-{tur}"
        i = j + 1
    return out


def kelimeleri_onar(kelimeler: list[dict]) -> list[dict]:
    yeni = bilou_onar([k.get("etiket", "O") for k in kelimeler])
    return [{**k, "etiket": e} for k, e in zip(kelimeler, yeni)]


def _inceleme_islemi(i: Inceleme) -> dict | None:
    """Kayıtlı bir incelemeyi (yeniden flag'lemeden sonra tekrar uygulanacak) düzeltme işlemine çevirir."""
    if i.sira_no is None or i.kelime_bas is None or i.kelime_bit is None:
        return None
    islem = {"yanlis": "flag_sil", "tur_degisti": "flag_tur", "eksik": "flag_ekle"}.get(i.karar)
    if islem is None:
        return None
    return {"islem": islem, "sira_no": i.sira_no, "bas": i.kelime_bas, "bit": i.kelime_bit, "tur": i.dogru_tur}

