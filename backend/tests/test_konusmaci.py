import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi.konusmaci import KonusmaBolutu, birlestir, rolleri_bul  # noqa: E402


def test_birlestir():
    b = birlestir([KonusmaBolutu(0, 2, 0), KonusmaBolutu(2.3, 4, 0), KonusmaBolutu(4.2, 6, 1), KonusmaBolutu(8, 9, 1)])
    assert [(x.bas, x.bit, x.konusmaci) for x in b] == [(0, 4, 0), (4.2, 6, 1), (8, 9, 1)]


def test_rolleri_bul():
    s = [{"konusmaci_no": 1, "metin": "alo internetim yok", "bas": 0.5},
         {"konusmaci_no": 0, "metin": "kaydınızı aldım efendim başka bir isteğiniz var mı", "bas": 3}]
    assert rolleri_bul(s) == {0: "TEMSILCI", 1: "MUSTERI"}          # kalıp kanıtı ilk konuşandan önemli
    s2 = [{"konusmaci_no": 1, "metin": "merhaba", "bas": 0}, {"konusmaci_no": 0, "metin": "merhaba", "bas": 1}]
    assert rolleri_bul(s2) == {1: "TEMSILCI", 0: "MUSTERI"}         # kanıt yok: ilk konuşan temsilci
    assert rolleri_bul([{"konusmaci_no": 0, "metin": "x", "bas": 0}]) == {0: "BILINMIYOR"}


def test_mono_kayit_ayrilir(tmp_path):
    from test_api import SahteFlag, SahteStt, bekle, ses_uret  # noqa: F401
    from fastapi.testclient import TestClient

    from flagapi.api import uygulama_kur
    from flagapi.ayarlar import Ayarlar
    from flagapi.kuyruk import ThreadKuyruk

    class SahteAyirici:  # 1 sn'de temsilci (0), 3 sn'de müşteri (1)
        def ayir(self, ornekler):
            return [KonusmaBolutu(0.5, 2.5, 0), KonusmaBolutu(3.0, 4.0, 1)]

    class RolStt(SahteStt):
        def yaz(self, ornekler):
            from flagapi.stt import Kelime
            metin = "nasıl yardımcı olabilirim iptal talebinizi" if len(ornekler) > 16000 * 1.5 else \
                "aboneliğimi iptal edin artık"
            return [Kelime(k, i * 0.2, i * 0.2 + 0.1) for i, k in enumerate(metin.split())]

    a = Ayarlar()
    a.db_url, a.depo, a.redis_url = f"sqlite:///{tmp_path / 'vt.db'}", tmp_path / "s", None
    a.api_anahtari = a.okur_anahtari = None
    app = uygulama_kur(a, stt=RolStt(), flag=SahteFlag(), kuyruk=ThreadKuyruk(1, max_deneme=1))
    app.state.isleyici.ayirici = SahteAyirici()
    with TestClient(app) as c:
        wav = ses_uret([(0, 1.0, 1.0)], sure=5, kanal=1)
        r = c.post("/api/calls", files={"dosya": ("m.wav", wav)}).json()
        d = bekle(c, r["is_id"])
        tr = c.get(f"/api/calls/{r['cagri_id']}/transcript").json()
    assert d["sureler"]["konusmaci_ayirma"] is True, d
    assert [s["konusmaci"] for s in tr["siralar"]] == ["TEMSILCI", "MUSTERI"]
