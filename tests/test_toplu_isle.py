import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from toplu_isle import cagri_satiri, dosyalari_bul  # noqa: E402


def test_dosyalari_bul_alt_klasor_ve_cikti_haric(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.MP3").write_bytes(b"1")
    (tmp_path / "y.wav").write_bytes(b"1")
    (tmp_path / "not.txt").write_text("x")
    (tmp_path / "flag_sonuclari").mkdir()
    (tmp_path / "flag_sonuclari" / "z.wav").write_bytes(b"1")
    assert [p.name for p in dosyalari_bul(tmp_path)] == ["x.MP3", "y.wav"]


def test_cagri_satiri(tmp_path):
    c = {"durum": "bitti", "sure": 100.0, "kanal_sayisi": 1, "flag_sayilari": {"SIKAYET": 2},
         "is": {"sureler": {"toplam_sn": 40.0}}}
    s = cagri_satiri(tmp_path / "k" / "a.wav", tmp_path, c)
    assert s["dosya"] == str(Path("k/a.wav")) and s["rtf"] == 0.4 and s["kanal"] == "mono"
    assert s["SIKAYET"] == 2 and s["IPTAL"] == 0 and s["hata"] == ""
