"""KÜFÜR listesinde esnek eşleşme: ses tanımanın bir harfini bozduğu küfür (canlı ayar kufur_esnek)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi.listeler import Katman, _bir_fark, esnek_ayarla, esnek_eslesir, ifade_bul, katla  # noqa: E402

# olağan kelimeler (gerçekte flag modelinin sözlüğü)
NORMAL = frozenset(katla(w) for w in ("iptal", "şeker", "salata", "geçer", "bostan", "kahve", "şeref", "psikolog"))
KALIPLAR = ("siktir", "sikerim", "aptal", "salak", "geber", "orospu", "boktan", "kahpe", "pislik", "serefsiz")


def es(kelime: str) -> list[str]:
    return [k for k in KALIPLAR if esnek_eslesir(k, katla(kelime), NORMAL, KALIPLAR)]


def test_bir_fark():
    assert _bir_fark("sktir", "siktir") and _bir_fark("siktig", "siktir") and _bir_fark("sitkir", "siktir")
    assert not _bir_fark("skitr", "siktir") and not _bir_fark("sik", "siktir")


def test_bozuk_kufur_bulunur():
    assert es("sktir") == ["siktir"]  # harf düşmüş
    assert es("siktiğ") == ["siktir"]  # harf değişmiş
    assert es("siktiğimin") == ["siktir"]  # değişmiş + ek
    assert es("oruspu") == ["orospu"]


def test_olagan_kelime_eslesmez():
    for w in ("iptal", "iptalimi", "şekerim", "salata", "geçer", "bostan", "kahve"):
        assert es(w) == [], w


def test_yarim_kalan_ve_eksiz_olmayan_dusme():
    assert es("sıktı") == []  # "siktir"in yarım hâli: "ayakkabı sıktı"
    assert es("pisikolog") == []  # harf düşmesi + ek: eşleşmez
    assert es("gebe") == []


def test_kisa_kalip_esnek_degil():
    assert not esnek_eslesir("amk", "amg", NORMAL, ("amk",))
    assert not esnek_eslesir("ibne", "ibre", NORMAL, ("ibne",))


def test_katman_yalniz_acik_turde_ve_once_tam_eslesme():
    k = Katman(ara={"KUFUR": [("siktir",)], "IPTAL": [("hattimi", "kapat")]}, haric={"KUFUR": [("sktir", "ettim")]})
    kel = "sen sktir git".split()
    assert k.uygula(kel, ["O"] * 3)[0] == ["O"] * 3  # kapalı
    k.esnek, k.normal = {"KUFUR"}, NORMAL
    assert k.uygula(kel, ["O"] * 3)[0] == ["O", "U-KUFUR", "O"]
    # hariç ifade esnek eşleşmeyi de durdurur
    assert k.uygula("sktir ettim".split(), ["O", "O"])[0] == ["O", "O"]
    assert ifade_bul([("siktir",)], ["siktir"], NORMAL) == [(0, 0, 0)]


def test_esnek_ayarla(tmp_path):
    m = tmp_path / "m1"
    m.mkdir()
    (m / "tokenizer.json").write_text(json.dumps({"model": {"vocab": {"iptal": 0, "##lar": 1, "şeker": 2, "ve": 3}}}),
                                      encoding="utf-8")
    a = SimpleNamespace(kufur_esnek=True, flag_model_dir=f"{m}+{tmp_path / 'm2'}")
    k = esnek_ayarla(Katman(), a)
    assert k.esnek == {"KUFUR"} and k.normal == frozenset({"iptal", "seker"})
    assert esnek_ayarla(Katman(), SimpleNamespace(kufur_esnek=False, flag_model_dir=str(m))).esnek == set()
    # sözlük yoksa esnek eşleşme yapılmaz (yanlış alarm korumasız kalmasın)
    assert esnek_ayarla(Katman(), SimpleNamespace(kufur_esnek=True, flag_model_dir=str(tmp_path / "yok"))).esnek == set()
