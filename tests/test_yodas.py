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
    def ad(p, puan, metin, v):
        return {"alt_kume": "tr100", "paket": p, "puan": puan, "turler": {"SIKAYET": ["x"]},
                "baglam_metni": metin, "video": v}
    a = [ad("1", 4, "müşteri hizmetleri açmıyor", "v1"), ad("1", 4, "kargo gelmedi rezalet", "v2"),
         ad("2", 9, "şikayette bulunarak dava açmak", "v3"),  # bağlamsız: elenir
         ad("2", 4, "faturam yanlış", "v4"), ad("1", 2, "müşteri", "v5"),  # puan düşük
         ad("1", 4, "müşteri yine", "v1"), ad("1", 4, "müşteri bir daha", "v1")]  # video başına 2
    s = y._paket_sec(a, en_iyi=10, en_cok_paket=1)
    assert [x["video"] for x in s] == ["v1", "v2", "v1"]
