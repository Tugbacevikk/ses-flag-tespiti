"""Etiketli satırı STT (mihu) çıktısı biçimine çevirir: küçük harf, noktalama yok — etiketler korunarak.

mihu "Aboneliğimi iptal edin!" yerine "aboneliğimi iptal edin" üretir. Model eğitimde bu biçimi görmezse
çalışırken zorlanır. Noktalama tokenleri atılınca BILOU etiketleri öbeklerden yeniden hesaplanır.
"""
from __future__ import annotations

import re

from .bilou import bilou_to_spans

_KELIME = re.compile(r"\w", re.UNICODE)


def tr_kucuk(metin: str) -> str:
    return metin.replace("I", "ı").replace("İ", "i").lower()


def stt_bicimine_cevir(tokenler: list[str], etiketler: list[str]) -> tuple[list[str], list[str]]:
    tutulan = [i for i, t in enumerate(tokenler) if _KELIME.search(t)]
    yeni_index = {eski: yeni for yeni, eski in enumerate(tutulan)}
    yeni_tok = [tr_kucuk(tokenler[i]).replace("’", "'") for i in tutulan]
    yeni_et = ["O"] * len(yeni_tok)
    for sp in bilou_to_spans(tokenler, etiketler):
        icindekiler = [yeni_index[i] for i in range(sp["bas"], sp["bit"] + 1) if i in yeni_index]
        if not icindekiler:
            continue  # sadece noktalamadan oluşan öbek (olmamalı) düşer
        b, e = icindekiler[0], icindekiler[-1]
        if b == e:
            yeni_et[b] = f"U-{sp['tur']}"
        else:
            yeni_et[b] = f"B-{sp['tur']}"
            for k in range(b + 1, e):
                yeni_et[k] = f"I-{sp['tur']}"
            yeni_et[e] = f"L-{sp['tur']}"
    return yeni_tok, yeni_et


def satiri_cevir(s: dict) -> dict:
    tok, et = stt_bicimine_cevir(s["tokenler"], s["etiketler"])
    return {**s, "tokenler": tok, "etiketler": et}
