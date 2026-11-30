"""Flag motoru: kelime listeleri → BILOU etiketleri. src/tahmin.py'deki FlagModeli'ni sarar.

Model klasörü yoksa sistem yine çalışır, ama hiç flag üretmez ve model_surumu "yok" olarak kaydedilir
(arayüzde bu açıkça görünür; sahte sonuç üretilmez).
"""
from __future__ import annotations

import hashlib
import logging
import sys
from pathlib import Path
from typing import Protocol

from .ayarlar import KOK

log = logging.getLogger(__name__)
sys.path.insert(0, str(KOK / "src"))


class FlagMotoru(Protocol):
    surum: str

    def etiketle(self, cumleler: list[list[str]]) -> list[list[str]]: ...


class BosFlagMotoru:
    surum = "yok"

    def etiketle(self, cumleler: list[list[str]]) -> list[list[str]]:
        return [["O"] * len(c) for c in cumleler]


class ModelFlagMotoru:
    def __init__(self, klasor: str, onnx: str | None):
        from tahmin import FlagModeli  # src/tahmin.py

        k = Path(klasor)
        if onnx and not (k / onnx).exists():
            log.warning("%s yok, PyTorch ile çalışılacak (önce: python src/onnx_cevir.py %s)", k / onnx, k)
            onnx = None
        self.model = FlagModeli(str(k), onnx=onnx)
        agirlik = k / onnx if onnx else next(iter(sorted(k.glob("*.safetensors"))), k / "config.json")
        ozet = hashlib.sha256(agirlik.read_bytes()).hexdigest()[:10]
        self.surum = f"{k.name}:{onnx or 'pytorch'}:{ozet}"

    def etiketle(self, cumleler: list[list[str]]) -> list[list[str]]:
        sonuc = []
        for i in range(0, len(cumleler), 32):
            sonuc += self.model.etiketle(cumleler[i: i + 32])
        return sonuc


def flag_motoru_kur(klasor: str, onnx: str | None) -> FlagMotoru:
    if not (Path(klasor) / "config.json").exists():
        log.warning("flag modeli bulunamadı (%s): flag üretilmeyecek", klasor)
        return BosFlagMotoru()
    return ModelFlagMotoru(klasor, onnx)
