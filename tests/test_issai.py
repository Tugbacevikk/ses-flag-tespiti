"""whisper_egit.issai_oku: sahte bir arşivle (ağ yok) seçim, dev/test ve CV sızıntısı dışlama, süre sınırı."""
import io
import sys
import tarfile
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import whisper_egit as we


def _wav(sn: float) -> bytes:
    b = io.BytesIO()
    sf.write(b, (np.zeros(int(16000 * sn)) + 0.01).astype("float32"), 16000, format="WAV", subtype="PCM_16")
    return b.getvalue()


def _arsiv() -> bytes:
    uyeler = {
        "TSC/Train/a1.wav": _wav(2), "TSC/Train/a1.txt": b"merhaba nasilsiniz",
        "TSC/Train/a2.txt": b"Ankara'ya gidiyorum", "TSC/Train/a2.wav": _wav(3),   # metin sesten once
        "TSC/Train/a3.wav": _wav(40), "TSC/Train/a3.txt": b"cok uzun kayit",        # 29 sn ustu: atilir
        "TSC/Train/a4.wav": _wav(2), "TSC/Train/a4.txt": b"CV test cumlesi.",       # CV testinde var: atilir
        "TSC/Test/t1.wav": _wav(2), "TSC/Test/t1.txt": b"test bolumu",              # test klasoru: atilir
    }
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:gz") as t:
        for ad, veri in uyeler.items():
            bilgi = tarfile.TarInfo(ad)
            bilgi.size = len(veri)
            t.addfile(bilgi, io.BytesIO(veri))
    return b.getvalue()


class _Yanit:
    def __init__(self, veri):
        self.raw = io.BytesIO(veri)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        pass


def test_issai_oku(monkeypatch):
    import huggingface_hub
    import requests

    veri = _arsiv()
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Yanit(veri))
    monkeypatch.setattr(huggingface_hub, "hf_hub_url", lambda *a, **k: "http://yok")
    out = we.issai_oku(saat=10, oran=1.0, dislanan_metinler={we.metin_anahtari("Cv Test cumlesi")})
    assert sorted(o["metin"] for o in out) == ["Ankara'ya gidiyorum", "merhaba nasilsiniz"]
    x = we.ses_coz(out[0]["ses"])  # FLAC'a çevrilmiş ses yine okunur
    assert 1.5 * 16000 < len(x) < 3.5 * 16000


def test_yardimcilar():
    assert we.metin_anahtari("İptal, ETTİM!") == "iptal ettim"
    assert we.metin_anahtari("CV test cumlesi.") != we.metin_anahtari("cv test cümlesi")  # harf farkı korunur
    assert we.issai_test_mi("TSC/Test/x.wav") and we.issai_test_mi("a/dev/x.txt")
    assert not we.issai_test_mi("TSC/Train/x.wav") and not we.issai_test_mi("TSC/devrim.wav")
    secim = [we.issai_secilir(f"k{i}", 0.3, 7) for i in range(2000)]
    assert 0.25 < sum(secim) / 2000 < 0.35 and secim == [we.issai_secilir(f"k{i}", 0.3, 7) for i in range(2000)]
