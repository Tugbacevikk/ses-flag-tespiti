import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import yeniden_etiketle as y  # noqa: E402


def _dlg(i, musteri=2):
    s = []
    for n in range(musteri):
        s += [{"konusmaci": "TEMSILCI", "metin": "Buyurun"}, {"konusmaci": "MUSTERI", "metin": f"cümle {n}"}]
    return {"id": f"dlg_{i}", "diyalog_modeli": "x", "siralar": s}


def test_gruplar_kaydi_bolmez():
    gs = y.gruplar([_dlg(i, 5) for i in range(5)], toplu=12)
    assert [len(g) for g in gs] == [2, 2, 1]


def test_ogeler_onceki_temsilci():
    assert y.ogeler(_dlg(0, 2)) == [(1, "Buyurun", "cümle 0"), (3, "Buyurun", "cümle 1")]


def test_ele():
    assert y.ele({"id": "dlg_1", "siralar": []}, {}) == "eski_bicim"
    g = {"id": "g1", "kaynak": "nanelimon_sikayet", "kaynak_id": "7",
         "siralar": [{"konusmaci": "MUSTERI", "metin": "paramı çekemiyorum"}]}
    assert y.ele(g, {}) is None
    assert y.ele(g, {"nanelimon:7": "200 bonus verdiler paramı çekemiyorum"}) == "bahis_vb_kaynak"
    g2 = dict(g, siralar=[{"konusmaci": "MUSTERI", "metin": "82 orana yatırdım çekemiyorum"}])
    assert y.ele(g2, {}) == "bahis_vb"


def test_offenseval_siyaset_spor_elenir():
    k = {"id": "g9", "kaynak": "offenseval_off", "kaynak_id": "1",
         "siralar": [{"konusmaci": "MUSTERI", "metin": "Boğaziçi'ndeki o teröristler oylarını yine verecek"}]}
    assert y.ele(k, {}) == "siyaset_spor"
    k2 = dict(k, siralar=[{"konusmaci": "MUSTERI", "metin": "Hakem resmen şike yaptı"}])
    assert y.ele(k2, {}) == "siyaset_spor"
    k3 = dict(k, siralar=[{"konusmaci": "MUSTERI", "metin": "kargocu salak paketi kapıya attı"}])
    assert y.ele(k3, {}) is None
    k4 = dict(k, kaynak="nanelimon_sikayet", siralar=[{"konusmaci": "MUSTERI", "metin": "maçı izlerken internet koptu"}])
    assert y.ele(k4, {}) is None  # şikâyet verisine uygulanmaz
