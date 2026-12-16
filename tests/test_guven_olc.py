"""guven_olc.py saf hesapları (model gerekmez)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from guven_olc import dogru_mu, kalibrasyon, rapor, span_guvenleri  # noqa: E402


def test_span_guvenleri_tur_toplami():
    id2 = {0: "O", 1: "B-IPTAL", 2: "L-IPTAL", 3: "U-IPTAL", 4: "U-SIKAYET"}
    q = np.array([[0.9, 0.05, 0, 0, 0.05],   # kelime 0: O
                  [0.1, 0.6, 0.1, 0.1, 0.1],  # kelime 1: IPTAL kütlesi 0.8
                  [0.3, 0.0, 0.6, 0.0, 0.1]])  # kelime 2: IPTAL 0.6
    s = span_guvenleri(["O", "B-IPTAL", "L-IPTAL"], q, id2)
    assert len(s) == 1 and s[0]["tur"] == "IPTAL" and (s[0]["bas"], s[0]["bit"]) == (1, 2)
    assert abs(s[0]["guven"] - 0.7) < 1e-9


def test_dogru_mu_esnek():
    g = [{"tur": "IPTAL", "bas": 2, "bit": 4}]
    assert dogru_mu({"tur": "IPTAL", "bas": 4, "bit": 6}, g)
    assert not dogru_mu({"tur": "IADE", "bas": 2, "bit": 4}, g)
    assert not dogru_mu({"tur": "IPTAL", "bas": 5, "bit": 6}, g)


def test_kalibrasyon():
    # 0.95 kutusu: 10 flag, 9 doğru; 0.55 kutusu: 4 flag, 1 doğru
    ornek = [(0.97, True)] * 9 + [(0.97, False)] + [(0.55, True)] + [(0.55, False)] * 3
    k = kalibrasyon(ornek)
    assert k["adet"] == 14
    ust = next(s for s in k["kutular"] if s["aralik"][0] == 0.95)
    assert ust["adet"] == 10 and abs(ust["dogruluk"] - 0.9) < 1e-9 and abs(ust["fark"] + 0.07) < 1e-9
    alt = next(s for s in k["kutular"] if s["aralik"][0] == 0.5)
    assert abs(alt["fark"] + 0.30) < 1e-9
    assert abs(k["ece"] - (10 * 0.07 + 4 * 0.30) / 14) < 1e-9
    e7 = next(e for e in k["esikler"] if e["esik"] == 0.7)
    assert (e7["alt_adet"], e7["ust_adet"]) == (4, 10) and e7["alt_dogruluk"] == 0.25
    assert kalibrasyon([])["dogruluk"] is None


def test_rapor():
    m = rapor("deneme", [("IPTAL", 0.97, True), ("IPTAL", 0.55, False), ("SIKAYET", 0.82, True)])
    assert "3 flag" in m and "| IPTAL | 2 |" in m and "IADE" not in m.split("| Tür |")[1]
