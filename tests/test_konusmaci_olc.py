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


def test_zamandan_roller():
    from konusmaci_olc import zamandan_roller

    siralar = [{"konusmaci": "TEMSILCI", "bas": 0.5, "bit": 3.0},
               {"konusmaci": "MUSTERI", "bas": 3.6, "bit": 6.0}]
    kel = [{"bas": 0.6, "bit": 0.9}, {"bas": 2.8, "bit": 3.1}, {"bas": 3.7, "bit": 4.0},
           {"bas": 8.0, "bit": 8.5}]
    assert zamandan_roller(kel, siralar) == ["TEMSILCI", "TEMSILCI", "MUSTERI", None]


def test_der_ve_yanlis_konusmaci_flagi():
    from konusmaci_olc import der_hesapla, der_orani, yanlis_konusmaci_flaglari

    dogru = [{"bas": 0.0, "bit": 2.0, "konusmaci": "TEMSILCI"}, {"bas": 2.0, "bit": 4.0, "konusmaci": "MUSTERI"}]
    assert der_orani(der_hesapla(dogru, dogru)) < 0.01
    sistem = [{"bas": 0.0, "bit": 3.0, "konusmaci": "TEMSILCI"},   # 2–3 sn müşteri sözü temsilciye: karışan ~1 sn
              {"bas": 3.0, "bit": 3.5, "konusmaci": "MUSTERI"}]     # 3.5–4 kaçan ~0.5 sn
    p = der_hesapla(dogru, sistem)
    assert abs(p["konusma"] - 4.0) < 0.05 and abs(p["karisan"] - 1.0) < 0.05 and abs(p["kacan"] - 0.5) < 0.05
    assert abs(der_orani(p) - 0.375) < 0.02
    fl = [{"bas": 2.2, "bit": 2.8, "konusmaci": "TEMSILCI", "tur": "IPTAL", "metin": "iptal edin"},
          {"bas": 3.6, "bit": 3.9, "konusmaci": "MUSTERI", "tur": "SIKAYET", "metin": "çekmiyor"}]
    y = yanlis_konusmaci_flaglari(fl, dogru)
    assert [(f["tur"], f["dogru_konusmaci"]) for f in y] == [("IPTAL", "MUSTERI")]


def test_ses_tanima_rolleri():
    from konusmaci_olc import ses_tanima_rolleri

    from flagapi.konusmaci import KonusmaBolutu

    class SahteTanima:
        def __init__(self, roller):
            self._r = roller

        def kumeleri_tani(self, ornekler, bolutler):
            return {}

        def roller(self, tanima):
            return self._r, None

    bol = [KonusmaBolutu(0, 2, 0), KonusmaBolutu(2, 4, 1)]
    kel = [{"bas": 0.5, "bit": 0.8}, {"bas": 2.5, "bit": 2.8}, {"bas": 9, "bit": 9.5}]
    assert ses_tanima_rolleri(bol, kel, SahteTanima({0: "MUSTERI", 1: "TEMSILCI"}), None) == ["MUSTERI", "TEMSILCI", None]
    assert ses_tanima_rolleri(bol, kel, SahteTanima({}), None) is None
