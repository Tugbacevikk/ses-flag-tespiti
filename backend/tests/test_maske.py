import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi.maske import maskele  # noqa: E402


def k(metin):
    return [{"metin": w, "bas": i, "bit": i + 0.5} for i, w in enumerate(metin.split())]


def test_uzun_sayi_dizisi_maskelenir():
    x = k("kart numaram dört beş yüz otuz iki on altı yetmiş sekiz bitti")
    assert maskele(x) == 9
    assert [w["metin"] for w in x][:3] == ["kart", "numaram", "[NUMARA]"] and x[-1]["metin"] == "bitti"
    assert x[2]["bas"] == 2  # zaman korunur
    y = k("tc 12345678901 lütfen")
    assert maskele(y) == 1 and y[1]["metin"] == "[NUMARA]"


def test_kisa_sayilar_kalir():
    for m in ("üç gündür internet yok", "iki bin yirmi dört yılında", "faturam 150 lira geldi", "otuz dört tarihli"):
        x = k(m)
        assert maskele(x) == 0, m


def test_eposta():
    x = k("adresim ayse et gmail nokta com yazın")
    maskele(x)
    assert [w["metin"] for w in x] == ["adresim"] + ["[EPOSTA]"] * 5 + ["yazın"]
    y = k("mail ayse@ornek.com")
    maskele(y)
    assert y[1]["metin"] == "[EPOSTA]"


@pytest.mark.parametrize("cumle,beklenen", [
    ("adresim ahmet at hotmail com yazın", "adresim [EPOSTA] [EPOSTA] [EPOSTA] [EPOSTA] yazın"),
    ("mailim ayse et gmail nokta com nokta tr oldu", "mailim " + " ".join(["[EPOSTA]"] * 7) + " oldu"),
    ("mehmet et gmail.com", "[EPOSTA] [EPOSTA] [EPOSTA]"),
])
def test_sesle_eposta_alan_sonu(cumle, beklenen):
    x = k(cumle)
    maskele(x)
    assert " ".join(w["metin"] for w in x) == beklenen


def test_et_tek_basina_maskelenmez():
    x = k("bir de et aldım com diye bir şey yok")
    assert maskele(x) == 0
