import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from takviye import takviye  # noqa: E402


class Ogretmen:
    def __init__(self, guven=0.9):
        self.guven = guven

    def kelime_olasiliklari(self, cumleler):
        return [np.full((len(c), 3), [self.guven, 0.05, 0.05]) for c in cumleler]

    def etiketle(self, cumleler):
        return [["O", "B-SIKAYET", "I-SIKAYET", "L-SIKAYET", "O", "U-KUFUR"][: len(c)] for c in cumleler]


SATIRLAR = [
    {"id": "a_00", "konusmaci": "MUSTERI", "tokenler": list("abcdef"), "etiketler": ["O"] * 5 + ["U-KUFUR"]},
    {"id": "a_01", "konusmaci": "MUSTERI", "tokenler": list("abcdef"),
     "etiketler": ["O", "O", "B-IPTAL", "L-IPTAL", "O", "O"]},
    {"id": "a_02", "konusmaci": "TEMSILCI", "tokenler": list("abcdef"), "etiketler": ["O"] * 6},
]


def test_yalniz_ekler_cakismaz_temsilciye_dokunmaz():
    c, sayac, _ = takviye(SATIRLAR, Ogretmen(), {"SIKAYET"}, 0.8, 2)
    assert c[0]["etiketler"] == ["O", "B-SIKAYET", "I-SIKAYET", "L-SIKAYET", "O", "U-KUFUR"]
    assert c[1]["etiketler"] == SATIRLAR[1]["etiketler"]
    assert c[2]["etiketler"] == ["O"] * 6
    assert sayac["SIKAYET"] == 1


def test_dusuk_guven_eklenmez():
    c, sayac, _ = takviye(SATIRLAR, Ogretmen(0.5), {"SIKAYET"}, 0.8, 2)
    assert c[0]["etiketler"] == SATIRLAR[0]["etiketler"] and sayac["SIKAYET"] == 0
