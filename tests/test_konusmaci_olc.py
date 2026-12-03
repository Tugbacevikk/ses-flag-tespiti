import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from flagapi.konusmaci import KonusmaBolutu  # noqa: E402
from konusmaci_olc import tahmin_rolleri  # noqa: E402


def _k(metin, bas):
    return [{"metin": w, "bas": bas + i * 0.4, "bit": bas + i * 0.4 + 0.3} for i, w in enumerate(metin.split())]


def test_kelimeler_yeni_bolutlere_dagitilip_rol_bulunur():
    kel = _k("iyi günler nasıl yardımcı olabilirim", 0) + _k("internetim üç gündür yok", 5) + \
        _k("kaydınızı aldım iyi günler dilerim", 10) + _k("tamam teşekkürler", 15)
    bol = [KonusmaBolutu(0, 2.5, 0), KonusmaBolutu(5, 7, 1), KonusmaBolutu(10, 12.5, 0), KonusmaBolutu(15, 16, 1)]
    r = tahmin_rolleri(bol, kel)
    assert r[:5] == ["TEMSILCI"] * 5 and r[5:9] == ["MUSTERI"] * 4 and r[-2:] == ["MUSTERI"] * 2
    # hiçbir bölüte düşmeyen kelime: None
    assert tahmin_rolleri([KonusmaBolutu(0, 1, 0)], _k("uzak kelime", 30)) == [None, None]
