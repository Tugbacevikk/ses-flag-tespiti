import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kufur_tamamla import tamamla  # noqa: E402


def test_yalniz_O_kelimelere_ve_musteriye():
    s = {"konusmaci": "MUSTERI", "tokenler": ["ulan", "problem", "varsa", "ulan"],
         "etiketler": ["O", "B-SIKAYET", "I-SIKAYET", "L-SIKAYET"]}
    assert tamamla(s) == ["ulan"] and s["etiketler"][0] == "U-KUFUR" and s["etiketler"][3] == "L-SIKAYET"
    t = {"konusmaci": "TEMSILCI", "tokenler": ["ulan"], "etiketler": ["O"]}
    assert tamamla(t) == [] and t["etiketler"] == ["O"]
    assert tamamla({"tokenler": ["ulaştım"], "etiketler": ["O"]}) == []
