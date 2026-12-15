"""gliner_dene.py yardımcıları (gliner2 ve model gerekmez)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from gliner_dene import GITME, ILGISIZ, cumle_skoru, cumle_turleri, liste_yakalar, sonuc_olasiliklari  # noqa: E402

LISTE = Path(__file__).parent.parent / "ornek_listeler" / "gitme_niyeti.txt"


def test_cumle_turleri():
    assert cumle_turleri(["O", "B-SIKAYET", "L-SIKAYET", "U-IADE"]) == {"SIKAYET", "IADE"}
    assert cumle_turleri(["O", "O"]) == set()


def test_sonuc_olasiliklari_bicimleri():
    assert sonuc_olasiliklari({"tur": [{"label": "IPTAL", "confidence": 0.8}]}, "tur") == {"IPTAL": 0.8}
    assert sonuc_olasiliklari({"tur": ["IPTAL", "IADE"]}, "tur") == {"IPTAL": 1.0, "IADE": 1.0}
    assert sonuc_olasiliklari({"tur": {"label": "KUFUR", "confidence": 0.3}}, "tur") == {"KUFUR": 0.3}
    assert sonuc_olasiliklari({"tur": [("IADE", 0.6)]}, "tur") == {"IADE": 0.6}
    assert sonuc_olasiliklari({"tur": ("IADE", 0.6)}, "tur") == {"IADE": 0.6}
    assert sonuc_olasiliklari({"tur": []}, "tur") == {}


def test_cumle_skoru():
    s = cumle_skoru([{"IPTAL"}, set(), {"SIKAYET"}], [{"IPTAL"}, {"IPTAL"}, set()])
    assert s["IPTAL"]["p"] == 0.5 and s["IPTAL"]["r"] == 1.0 and s["IPTAL"]["yanlis"] == 1
    assert s["SIKAYET"]["r"] == 0.0 and s["SIKAYET"]["gercek"] == 1
    assert abs(s["tam_dogru"] - 1 / 3) < 1e-9


def test_es_anlamli_seti_listeden_bagimsiz():
    """Gitme cümleleri listedeki ifadeleri kullanmamalı (test GLiNER'in anlamdan bulmasını ölçsün)."""
    ifadeler = [x.strip() for x in LISTE.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(GITME) == len(ILGISIZ) == 30
    assert sum(liste_yakalar(ifadeler, c) for c in GITME) <= 3
    assert sum(liste_yakalar(ifadeler, c) for c in ILGISIZ) == 0
    assert liste_yakalar(ifadeler, "ben başka firmaya geçeceğim artık")
