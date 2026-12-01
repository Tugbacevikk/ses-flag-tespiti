import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import yodas_ara as y  # noqa: E402


def test_puanla():
    p = y.puanla("Üç gündür müşteri hizmetlerine ULAŞAMIYORUM, aboneliğimi iptal edeceğim")
    assert set(p["turler"]) == {"SIKAYET", "IPTAL"} and p["puan"] >= 4
    assert y.puanla("bugün hava çok güzel, parka gittik") is None
    assert y.puanla("bonus verdiler ama iptal ettiler") is None  # bahis
    assert "KUFUR" in y.puanla("bu ne salak bir sistem")["turler"]
    assert y.puanla("türknet,türknet nasıl,türknet sorun,türknet iyi mi,modem,şikayet,iptal") is None
    assert y.puanla("♪♪♪ ben sana bok demem") is None


def test_paket_sec():
    a = [{"alt_kume": "tr000", "paket": p, "puan": s} for p, s in
         [("00000001", 9), ("00000002", 8), ("00000001", 7), ("00000003", 1)]]
    s = y._paket_sec(a, en_iyi=10, en_cok_paket=1)
    assert {x["paket"] for x in s} == {"00000001"} and len(s) == 2
