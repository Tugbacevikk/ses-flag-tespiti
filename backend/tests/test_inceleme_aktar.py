import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[2] / "src"))
from test_api import bekle, istemci, ses_uret  # noqa: E402,F401

import inceleme_aktar  # noqa: E402


def test_yalniz_tam_incelenen_cagri_aktarilir(istemci):
    wav = ses_uret([(1, 0.5, 2.0), (0, 3.5, 1.0), (1, 5.5, 2.0), (0, 8.5, 3.0)])  # temsilci/müşteri, iptal + şikâyet
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        bekle(c, r["is_id"])
        flagler = c.get(f"/api/calls/{r['cagri_id']}/flags").json()
        Oturum = c.app.state.oturum
        # yarım: yalnız bir flag'e karar
        c.post("/api/reviews", json={"cagri_id": r["cagri_id"], "flag_id": flagler[0]["id"], "karar": "dogru"})
        eg, te, say = inceleme_aktar.aktar(Oturum, test_orani=0.0)
        assert (eg, te, say["yarim"]) == ([], [], 1)
        assert inceleme_aktar.aktar(Oturum, test_orani=0.0, yarim=True)[2]["alinan"] == 1
        # tamamı: ikinci flag yanlış
        c.post("/api/reviews", json={"cagri_id": r["cagri_id"], "flag_id": flagler[1]["id"], "karar": "yanlis"})
        eg, te, say = inceleme_aktar.aktar(Oturum, test_orani=0.0)
        assert say["alinan"] == 1 and te == []
        assert [x["konusmaci"] for x in eg] == ["TEMSILCI", "MUSTERI", "TEMSILCI", "MUSTERI"]
        temsilci = eg[0]
        assert all(e == "O" for e in temsilci["etiketler"])  # temsilcinin "iptal talebinizi" sözü flag değil
        yanlis = next(f for f in flagler if f["id"] == flagler[1]["id"])
        satir = eg[yanlis["sira_no"]]
        assert all(e == "O" for e in satir["etiketler"][yanlis["kelime_bas"]: yanlis["kelime_bit"] + 1])  # API'den "yanlış"
        assert inceleme_aktar.aktar(Oturum, test_orani=1.0)[1]  # oran 1 → hepsi test


def test_ayrim_kalici():
    assert inceleme_aktar.test_mi("abc", 0.2) == inceleme_aktar.test_mi("abc", 0.2)
    oran = sum(inceleme_aktar.test_mi(f"c{i}", 0.2) for i in range(2000)) / 2000
    assert 0.15 < oran < 0.25
