import json
import random
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import ses_uret as su  # noqa: E402


def sahte_tts(metin, ses, hiz):
    # metin uzunluğuyla orantılı "konuşma" (sese göre farklı frekans)
    n = int(su.SR * 0.05 * len(metin.split()) * hiz) + 800
    f = 200 if ses == "kadin" else 120
    return (0.3 * np.sin(2 * np.pi * f * np.arange(n) / su.SR)).astype(np.float32)


DLG = {"id": "dlg_00007", "siralar": [
    {"konusmaci": "TEMSILCI", "metin": "İyi günler, nasıl yardımcı olabilirim?", "flagler": []},
    {"konusmaci": "MUSTERI", "metin": "Aboneliğimi iptal etmek istiyorum.",
     "flagler": [{"tur": "IPTAL", "bas": 0, "bit": 3, "metin": "Aboneliğimi iptal etmek istiyorum"}]},
]}


def test_kanallar_ve_zamanlar():
    ses, dogru = su.cagri_uret(DLG, sahte_tts, "erkek", "kadin", random.Random(0))
    assert ses.shape[0] == 2
    t, m = dogru
    # temsilci sağ kanalda, müşteri sol kanalda; birbirleriyle çakışmıyor
    assert np.abs(ses[1, int(t["bas"] * su.SR) + 10]) > 0 and np.abs(ses[0, int(t["bas"] * su.SR) + 10]) == 0
    assert np.abs(ses[0, int(m["bas"] * su.SR) + 10]) > 0 and m["bas"] > t["bit"]
    assert m["flagler"][0]["tur"] == "IPTAL"


def test_g711_hat_ve_wav(tmp_path):
    x = (0.5 * np.sin(2 * np.pi * 440 * np.arange(su.SR) / su.SR)).astype(np.float32)
    y, oran = su.hat(x, "g711")
    assert oran == 8000 and len(y) == 8000
    # A-law nicemleme sesi bozar ama yok etmez
    referans = su.yeniden_ornekle(x, su.SR, 8000)
    assert 0.95 < np.corrcoef(y, referans)[0, 1] < 1.0
    su.wav_yaz(tmp_path / "a.wav", np.stack([y, y * 0]), oran)
    with wave.open(str(tmp_path / "a.wav")) as w:
        assert (w.getnchannels(), w.getframerate(), w.getnframes()) == (2, 8000, 8000)


def test_backend_okuyabilir(tmp_path):
    """Üretilen stereo 8 kHz kaydı backend'in okuyucusu stereo olarak tanıyor."""
    sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))
    from flagapi.ses import gercek_stereo_mu, oku
    ses, _ = su.cagri_uret(DLG, sahte_tts, "erkek", "kadin", random.Random(1))
    kanallar = [su.hat(k, "g711")[0] for k in ses]
    su.wav_yaz(tmp_path / "c.wav", np.stack(kanallar), 8000)
    okunan = oku(str(tmp_path / "c.wav"))
    assert okunan.shape[0] == 2 and gercek_stereo_mu(okunan)
