"""Mono kayıtta konuşmacı ayırma modellerini indirir → modeller/diarizasyon/ (toplam ~33 MB).

    python src/modelleri_indir.py

Sonra backend/.env:
    DIARIZASYON_SEGMENT=<kök>/modeller/diarizasyon/sherpa-onnx-pyannote-segmentation-3-0/model.onnx
    DIARIZASYON_GOMME=<kök>/modeller/diarizasyon/wespeaker_en_voxceleb_resnet34.onnx
Lisans: pyannote segmentation-3.0 MIT, WeSpeaker Apache-2.0. Gömme modeli dilden bağımsız ses özelliği çıkarır.
"""
from __future__ import annotations

import sys
import tarfile
import urllib.request
from pathlib import Path

KOK = Path(__file__).parent.parent
HEDEF = KOK / "modeller" / "diarizasyon"
URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
DOSYALAR = [
    (f"{URL}/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2", True),
    (f"{URL}/speaker-recongition-models/wespeaker_en_voxceleb_resnet34.onnx", False),  # 'recongition' sic
]


def main() -> None:
    HEDEF.mkdir(parents=True, exist_ok=True)
    for url, arsiv in DOSYALAR:
        ad = url.rsplit("/", 1)[1]
        yol = HEDEF / ad
        if not yol.exists() and not (arsiv and (HEDEF / ad.removesuffix(".tar.bz2")).exists()):
            print("indiriliyor:", url)
            urllib.request.urlretrieve(url, yol)
        if arsiv and yol.exists():
            with tarfile.open(yol, "r:bz2") as t:
                t.extractall(HEDEF, filter="data")
            yol.unlink()
    seg = HEDEF / "sherpa-onnx-pyannote-segmentation-3-0" / "model.onnx"
    gom = HEDEF / "wespeaker_en_voxceleb_resnet34.onnx"
    print(f"\nbackend/.env dosyasına ekle:\nDIARIZASYON_SEGMENT={seg}\nDIARIZASYON_GOMME={gom}")


if __name__ == "__main__":
    sys.exit(main())
