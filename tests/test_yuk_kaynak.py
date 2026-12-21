"""yuk_testi.py: uzun ses üretimi (--uzunluk) ve kaynak izleme (--kaynak)."""
from __future__ import annotations

import io
import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from yuk_testi import KaynakIzleyici, _uzun  # noqa: E402


def test_uzun_ses_hedef_sure(tmp_path):
    for i, sn in enumerate((7, 11)):
        sf.write(tmp_path / f"{i}.wav", np.full((sn * 8000, 2), 0.1, "float32"), 8000)
    sf.write(tmp_path / "farkli.wav", np.zeros((8000, 1), "float32"), 8000)  # tek kanal: atlanır
    veri, sn = _uzun(sorted(tmp_path.glob("*.wav")), 1, 0)
    bilgi = sf.info(io.BytesIO(veri))
    assert sn == 60 and bilgi.format == "FLAC" and bilgi.channels == 2 and abs(bilgi.duration - 60) < 0.01


def test_kaynak_izleyici(capsys):
    pytest.importorskip("psutil")
    iz = KaynakIzleyici(0, [os.getpid()], aralik=0.05)
    iz.baslat()
    yuk = [bytearray(5 * 2**20) for _ in range(4)]  # biraz bellek
    time.sleep(0.4)
    iz.rapor()
    del yuk
    cikti = capsys.readouterr().out
    assert "RAM" in cikti and "işlemci" in cikti and "sızıntı" in cikti


def test_port_bulunamazsa_acik_hata():
    pytest.importorskip("psutil")
    with pytest.raises(SystemExit, match="--pid"):
        KaynakIzleyici(1, [])
