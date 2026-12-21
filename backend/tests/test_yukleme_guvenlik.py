"""Yükleme güvenliği: dosya imzası/içerik/sınır doğrulaması ve aynı dosyanın eşzamanlı yüklenmesinde tek analiz."""
from __future__ import annotations

import io
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

sys.path.insert(0, str(Path(__file__).parents[1]))
sys.path.insert(0, str(Path(__file__).parent))
from flagapi import rotalar  # noqa: E402
from flagapi.ses import oku  # noqa: E402
from flagapi.ses_dogrula import DosyaHatasi, dogrula, imza_uygun  # noqa: E402
from test_api import bekle, istemci, ses_uret  # noqa: E402,F401


def _wav(sn: float, sr: int = 16000, kanal: int = 1) -> bytes:
    t = io.BytesIO()
    sf.write(t, np.zeros((int(sn * sr), kanal), np.float32), sr, format="WAV")
    return t.getvalue()


def test_imza():
    assert imza_uygun(_wav(0.1)[:64], ".wav")
    assert not imza_uygun(b"MZ\x90\x00" + b"\x00" * 60, ".wav")
    assert imza_uygun(b"ID3\x04" + b"\x00" * 60, ".mp3") and imza_uygun(b"\xff\xfb\x90" + b"\x00" * 60, ".mp3")
    assert imza_uygun(b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 50, ".m4a")
    assert imza_uygun(b"#!AMR\n" + b"\x00" * 58, ".amr") and not imza_uygun(b"OggS" + b"\x00" * 60, ".mp3")
    assert not imza_uygun(b"RIFF....WAVE", ".bilinmeyen")


def test_dogrula_sinirlar(tmp_path):
    def yaz(ad, veri):
        p = tmp_path / ad
        p.write_bytes(veri)
        return str(p)

    assert dogrula(yaz("a.wav", _wav(2, kanal=2)), ".wav", 60).kanal == 2
    with pytest.raises(DosyaHatasi) as e:
        dogrula(yaz("b.wav", b"<html>merhaba</html>" + b"\x00" * 100), ".wav", 60)
    assert e.value.durum == 415
    with pytest.raises(DosyaHatasi) as e:
        dogrula(yaz("c.wav", _wav(3)), ".wav", 2)
    assert e.value.durum == 413
    with pytest.raises(DosyaHatasi) as e:
        dogrula(yaz("d.wav", _wav(1, sr=4000)), ".wav", 60)
    assert e.value.durum == 422 and "örnekleme" in str(e.value)
    # imzası doğru ama gövdesi bozuk WAV
    with pytest.raises(DosyaHatasi) as e:
        dogrula(yaz("e.wav", b"RIFF\x24\x00\x00\x00WAVE" + b"\xff" * 40), ".wav", 60)
    assert e.value.durum in (415, 422)  # ffprobe varsa 422 (bozuk), ffmpeg hiç yoksa 415 (çözülemez)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg yok")
def test_dogrula_ffprobe_ve_okuma_sure_siniri(tmp_path):
    wav = tmp_path / "k.wav"
    wav.write_bytes(_wav(3))
    mp3 = tmp_path / "k.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), str(mp3)], check=True)
    b = dogrula(str(mp3), ".mp3", 60)
    assert b.sr == 16000 and 2.5 < b.sure < 3.5
    # .mp3 uzantılı WAV: imza tutmaz
    with pytest.raises(DosyaHatasi):
        dogrula(str(wav), ".mp3", 60)
    assert oku(str(mp3), max_sn=1).shape[1] <= 16000 + 2000
    assert oku(str(wav), max_sn=1).shape[1] == 16000


def test_api_gecersiz_icerik_ve_uzun_ses(istemci):
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("sahte.wav", b"MZ" + b"\x00" * 200)})
        assert r.status_code == 415 and "uymuyor" in r.json()["detail"]
        # varsayılan sınır 120 dk; küçük bir dosya geçer
        assert c.post("/api/calls", files={"dosya": ("k.wav", _wav(1))}).status_code == 202


def test_eszamanli_ayni_dosya_tek_analiz(istemci, monkeypatch):
    # eski usul arama (sha + durum) yarışta iki isteğe de "yok" der: bunu zorla, kısıt tek kayıt bıraksın
    monkeypatch.setattr(rotalar.Baglam, "ayni_stt", lambda self, kayit: False)
    wav = ses_uret([(0, 1.0, 1.0)], sure=3, kanal=1)
    with istemci() as c:
        r1 = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        r2 = c.post("/api/calls", files={"dosya": ("b.wav", wav)}).json()
        assert r1["tekrar"] is False and r2["tekrar"] is True and r2["cagri_id"] == r1["cagri_id"]
        assert r2["is_id"] == r1["is_id"]
        bekle(c, r1["is_id"])
        assert c.get("/api/calls").json()["toplam"] == 1


def test_eszamanli_yukleme_thread(istemci):
    wav = ses_uret([(0, 1.0, 1.0)], sure=3, kanal=1)
    with istemci() as c:
        with ThreadPoolExecutor(6) as h:
            sonuc = list(h.map(lambda i: c.post("/api/calls", files={"dosya": (f"{i}.wav", wav)}), range(6)))
        assert all(r.status_code == 202 for r in sonuc), [r.text for r in sonuc]
        assert len({r.json()["cagri_id"] for r in sonuc}) == 1
        assert c.get("/api/calls").json()["toplam"] == 1


def test_hata_sonrasi_ayni_dosya_yeniden_yuklenir(istemci):
    from test_api import SahteStt
    wav = ses_uret([(0, 1.0, 1.0)], sure=3, kanal=1)
    with istemci(stt=SahteStt(hata=True)) as c:
        r1 = c.post("/api/calls", files={"dosya": ("h.wav", wav)}).json()
        assert bekle(c, r1["is_id"])["durum"] == "hata"
        r2 = c.post("/api/calls", files={"dosya": ("h.wav", wav)}).json()
        assert r2["tekrar"] is False and r2["cagri_id"] != r1["cagri_id"]
