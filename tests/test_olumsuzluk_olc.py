"""olumsuzluk_olc.py (model gerekmez: sahte model)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from olumsuzluk_olc import CUMLELER, olc, rapor_yaz


class SahteModel:
    """'iptal' kökü geçen her kelimeye U-IPTAL koyar (olumsuzluğu anlamaz)."""

    def etiketle(self, cumleler, baglamlar=None):
        return [["U-IPTAL" if k.startswith("iptal") else "O" for k in c] for c in cumleler]


def test_olc_sahte_model():
    veri = {
        ("olumsuz", "IPTAL"): ["iptal etmek istemiyorum", "memnunum"],
        ("soru", "IPTAL"): ["iptal edersem ceza var mı"],
        ("olumlu", "IPTAL"): ["iptal edin", "hattımı kapatın"],
    }
    tablo, yanlis = olc(SahteModel(), veri)
    assert tablo[("olumsuz", "IPTAL")] == {"toplam": 2, "bulunan": 1, "dogru": 1}
    assert tablo[("soru", "IPTAL")]["dogru"] is None and tablo[("soru", "IPTAL")]["bulunan"] == 1
    assert tablo[("olumlu", "IPTAL")]["dogru"] == 1
    assert {y["cumle"] for y in yanlis} == {"iptal etmek istemiyorum", "hattımı kapatın"}
    r = rapor_yaz(tablo, yanlis, "sahte")
    assert "olumsuz (bulmamalı)" in r and "flag kondu" in r and "bulunamadı" in r


def test_cumleler_tekil_ve_kucuk_harf():
    hepsi = [c for v in CUMLELER.values() for c in v]
    assert len(hepsi) == len(set(hepsi))
    assert all(c == c.lower() for c in hepsi)


def test_set2_tekil_ve_set1_ile_cakismaz():
    from olumsuzluk_olc import CUMLELER2

    s1 = {c for v in CUMLELER.values() for c in v}
    s2 = [c for v in CUMLELER2.values() for c in v]
    assert len(s2) == len(set(s2)) and not (s1 & set(s2))
    assert all(c == c.lower() for c in s2)


def test_set3_tekil_ve_digerleriyle_cakismaz():
    from olumsuzluk_olc import CUMLELER2, CUMLELER3

    once = {c for d in (CUMLELER, CUMLELER2) for v in d.values() for c in v}
    s3 = [c for v in CUMLELER3.values() for c in v]
    assert len(s3) == len(set(s3)) and not (once & set(s3))
