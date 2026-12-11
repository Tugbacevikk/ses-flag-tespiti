"""Flag güven skoru: motor → kelime güveni → flag.guven → API (ara süzgeçleri); hafif göç."""
import sqlite3
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1]))
from test_api import SahteFlag, SahteStt, bekle, istemci, ses_uret  # noqa: E402,F401

from flagapi.flag import ModelFlagMotoru, guvenli_etiketle  # noqa: E402

ETIKETLER = {0: "O", 1: "B-IPTAL", 2: "I-IPTAL", 3: "L-IPTAL", 4: "U-IPTAL"}


class SahteModel:
    """FlagModeli arayüzü: kelime_olasiliklari + coz (argmax), bağlamsız."""
    baglam_kelime = 0
    id2etiket = ETIKETLER

    def kelime_olasiliklari(self, cumleler, baglamlar=None):
        out = []
        for c in cumleler:
            q = np.full((len(c), 5), 0.0, dtype=np.float32)
            q[:, 0] = 1.0
            if "iptal" in c:
                i = c.index("iptal")
                q[i] = [0.3, 0.0, 0.0, 0.0, 0.7]  # %70 emin: U-IPTAL
            out.append(q)
        return out

    def coz(self, cumleler, q):
        return [[self.id2etiket[int(x)] for x in p.argmax(-1)] for p in q]


def test_motor_guveni():
    m = ModelFlagMotoru.__new__(ModelFlagMotoru)
    m.model = SahteModel()
    et, gv = guvenli_etiketle(m, [["hemen", "iptal", "edin"], ["merhaba"]])
    assert et == [["O", "U-IPTAL", "O"], ["O"]]
    assert gv[0][1] == 0.7 and gv[0][0] == 1.0


def test_sahte_motorda_guven_yok():
    et, gv = guvenli_etiketle(SahteFlag(), [["aboneliğimi", "iptal", "edin"]])
    assert et[0][1] == "I-IPTAL" and gv == [[None, None, None]]


class GuvenliFlag(SahteFlag):
    def etiketle_guvenli(self, cumleler, baglamlar=None):
        et = self.etiketle(cumleler)
        return et, [[0.45 if e.endswith("IPTAL") else 0.9 for e in x] for x in et]


def test_flag_guveni_ve_inceleme_listesi(istemci):
    wav = ses_uret([(0, 0.5, 1.0), (0, 3.5, 3.0)], sure=8, kanal=1)  # "aboneliğimi iptal edin artık" + şikâyet
    with istemci(flag=GuvenliFlag()) as c:
        r = c.post("/api/calls", files={"dosya": ("g.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        flagler = {f["tur"]: f for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json()}
        assert flagler["IPTAL"]["guven"] == 0.45 and flagler["SIKAYET"]["guven"] == 0.9
        dusuk = c.get("/api/ara", params={"en_cok_guven": 0.5, "incelenmemis": True}).json()
        assert [x["tur"] for x in dusuk["sonuclar"]] == ["IPTAL"] and dusuk["sonuclar"][0]["guven"] == 0.45
        sirali = c.get("/api/ara", params={"sirala": "guven"}).json()["sonuclar"]
        assert [x["tur"] for x in sirali] == ["IPTAL", "SIKAYET"]
        # biri "doğru" deyince inceleme listesinden düşer
        fid = dusuk["sonuclar"][0]["flag_id"]
        assert c.post("/api/reviews", json={"cagri_id": r["cagri_id"], "flag_id": fid, "karar": "dogru"}).status_code < 300
        assert c.get("/api/ara", params={"en_cok_guven": 0.6, "incelenmemis": True}).json()["toplam"] == 0
        assert c.get("/api/saglik").json()["esikler"]["dusuk_guven"] == 0.5


def test_eski_veritabanina_sutun_eklenir(tmp_path):
    from flagapi.db import baglan

    yol = tmp_path / "eski.db"
    with sqlite3.connect(yol) as b:  # guven sütunu olmayan eski flagler tablosu
        b.execute("CREATE TABLE flagler (id INTEGER PRIMARY KEY, cagri_id VARCHAR(32), sira_no INTEGER, tur VARCHAR(16),"
                  " metin TEXT, kelime_bas INTEGER, kelime_bit INTEGER, bas FLOAT, bit FLOAT, konusmaci VARCHAR(32),"
                  " model_surumu VARCHAR(128))")
    baglan(f"sqlite:///{yol}")
    with sqlite3.connect(yol) as b:
        assert "guven" in {r[1] for r in b.execute("PRAGMA table_info(flagler)")}


def test_stt_kelime_guveni_saklanir(istemci):
    from flagapi.stt import Kelime

    class GuvenliStt(SahteStt):
        def yaz(self, ornekler):
            return [Kelime("faturam", 0.1, 0.4, 0.95), Kelime("yüksek", 0.5, 0.8, 0.31), Kelime("geldi", 0.9, 1.2)]

    with istemci(stt=GuvenliStt()) as c:
        r = c.post("/api/calls", files={"dosya": ("s.wav", ses_uret([(0, 0.5, 1.5)], 3, 1))}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        kel = c.get(f"/api/calls/{r['cagri_id']}/transcript").json()["siralar"][0]["kelimeler"]
        assert [k.get("stt_guven") for k in kel] == [0.95, 0.31, None]
