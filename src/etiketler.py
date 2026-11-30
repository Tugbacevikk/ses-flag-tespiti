"""Modelin öğrendiği etiket listesi: O + her tür için B/I/L/U (3 tür × 4 + 1 = 13 etiket)."""
from __future__ import annotations

from bilou import ETIKETLER

ETIKET_LISTESI: list[str] = ["O"] + [f"{on}-{tur}" for tur in ETIKETLER for on in "BILU"]
ETIKET2ID: dict[str, int] = {e: i for i, e in enumerate(ETIKET_LISTESI)}
ID2ETIKET: dict[int, str] = dict(enumerate(ETIKET_LISTESI))
