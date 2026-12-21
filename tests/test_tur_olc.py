"""src/tur_olc.py: yeni türün (Fatura itirazı) çalışan flag aşamasında listeyle bulunması ve modelin ŞİKAYET
flag'inin listeyi engellemesi (ölçümdeki 2. bölümün dayanağı)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import tur_olc  # noqa: E402


class SahteModel:
    """'yanlış' geçen cümlenin tamamını ŞİKAYET sayar; gerisi etiketsiz."""
    surum = "sahte"

    def etiketle(self, cumleler, baglamlar=None):
        out = []
        for c in cumleler:
            if "yanlış" in c:
                out.append(["U-SIKAYET"] if len(c) == 1 else
                           ["B-SIKAYET"] + ["I-SIKAYET"] * (len(c) - 2) + ["L-SIKAYET"])
            else:
                out.append(["O"] * len(c))
        return out


def test_liste_bulur_model_engeller():
    c, isleyici, kod = tur_olc.kur(SahteModel(), None, None, 0.9)
    try:
        assert kod.startswith("FATURA")
        f1 = tur_olc.isle(isleyici, "bu faturaya itiraz ediyorum")
        assert [f["tur"] for f in f1] == [kod]
        f2 = tur_olc.isle(isleyici, "bu ayki faturam yanlış gelmiş")  # listede "faturam yanlış" var
        assert [f["tur"] for f in f2] == ["SIKAYET"] and f2[0]["alt_kategori"] == "fiyat"
        assert tur_olc.isle(isleyici, "faturamı nereden görebilirim") == []
    finally:
        c.__exit__(None, None, None)


def test_gruplar_tutarli():
    assert set(tur_olc.GRUPLAR) == set(tur_olc.BASLIK)
    tum = [x for v in tur_olc.GRUPLAR.values() for x in v]
    assert len(tum) == len(set(tum))
