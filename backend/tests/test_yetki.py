import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1]))
from test_api import ses_uret  # noqa: E402

from flagapi.yetki import IstekSiniri, Kullanici, izinli, kullanicilari_oku  # noqa: E402


def ozet(x):
    return "sha256:" + hashlib.sha256(x.encode()).hexdigest()


def test_kullanici_okuma_ve_ozet():
    k = kullanicilari_oku(f"ayse:{ozet('gizli1')}:kalite; # yorum\nmehmet:duz-anahtar:rapor")
    assert [(x.ad, x.rol) for x in k] == [("ayse", "kalite"), ("mehmet", "rapor")]
    assert k[0].eslesir("gizli1") and not k[0].eslesir("gizli2") and k[1].eslesir("duz-anahtar")
    with pytest.raises(ValueError):
        kullanicilari_oku("ali:x:patron")


def test_izinler():
    assert izinli("rapor", "GET", "/api/calls") and not izinli("rapor", "POST", "/api/reviews")
    assert izinli("kalite", "POST", "/api/calls") and izinli("kalite", "POST", "/api/calls/ab12/duzelt")
    assert not izinli("kalite", "DELETE", "/api/calls/ab12") and not izinli("kalite", "POST", "/api/flagle")
    assert not izinli("kalite", "GET", "/api/islem-gecmisi") and izinli("yonetici", "GET", "/api/islem-gecmisi")
    assert izinli("yonetici", "PUT", "/api/veri/x.jsonl")


def test_istek_siniri():
    s = IstekSiniri(3, 1)
    assert [s.bekle("a", False, t) for t in (0, 1, 2)] == [0, 0, 0]
    assert s.bekle("a", False, 3) > 0 and s.bekle("b", False, 3) == 0  # kişi başına
    assert s.bekle("a", False, 61) == 0  # pencere kaydı
    assert s.bekle("c", True, 0) == 0 and s.bekle("c", True, 1) > 0  # yükleme ayrı sınır


@pytest.fixture
def yetkili(tmp_path):
    from fastapi.testclient import TestClient
    from test_api import SahteFlag, SahteStt

    from flagapi.api import uygulama_kur
    from flagapi.ayarlar import Ayarlar
    from flagapi.kuyruk import ThreadKuyruk

    def kur(istek_siniri=600):
        a = Ayarlar()
        a.db_url, a.depo, a.redis_url = f"sqlite:///{tmp_path / 'vt.db'}", tmp_path / "sesler", None
        a.api_anahtari = a.okur_anahtari = None
        a.kullanicilar = [Kullanici("admin", "yonetici", ozet("A")), Kullanici("ayse", "kalite", ozet("K")),
                          Kullanici("rapor", "rapor", "R")]
        a.istek_siniri, a.yukleme_siniri = istek_siniri, 100
        a.rol_model_dir = a.konusmaci_metin_dir = str(tmp_path / "model-yok")
        return TestClient(uygulama_kur(a, stt=SahteStt(), flag=SahteFlag(), kuyruk=ThreadKuyruk(1, max_deneme=1)))
    return kur


def h(anahtar):
    return {"Authorization": f"Bearer {anahtar}"}


def test_roller_islem_gecmisi_ve_v1(yetkili):
    wav = ses_uret([(0, 3.5, 1.0)], sure=6, kanal=1)
    with yetkili() as c:
        assert c.get("/api/calls").status_code == 401
        assert c.get("/api/saglik").json()["kimlik"] == "anahtar"
        assert c.post("/api/calls", files={"dosya": ("r.wav", wav)}, headers=h("R")).status_code == 403
        r = c.post("/api/v1/calls", files={"dosya": ("k.wav", wav)}, headers=h("K"))  # kalite yükleyebilir, v1 öneki
        assert r.status_code == 202 and r.headers["API-Version"] == "1"
        cid = r.json()["cagri_id"]
        import time
        for _ in range(200):
            if c.get(f"/api/jobs/{r.json()['is_id']}", headers=h("R")).json()["durum"] in ("bitti", "hata"):
                break
            time.sleep(0.05)
        f = c.get(f"/api/v1/calls/{cid}/flags", headers=h("R")).json()[0]
        assert c.post("/api/reviews", json={"cagri_id": cid, "flag_id": f["id"], "karar": "dogru"},
                      headers=h("K")).status_code == 201
        assert c.delete(f"/api/calls/{cid}", headers=h("K")).status_code == 403
        assert c.get("/api/islem-gecmisi", headers=h("K")).status_code == 403
        g = c.get("/api/islem-gecmisi", headers=h("A")).json()["kayitlar"]
        ozetler = [(x["kullanici"], x["yontem"], x["yol"], x["durum_kodu"]) for x in g]
        assert ("ayse", "POST", "/api/calls", 202) in ozetler and ("ayse", "DELETE", f"/api/calls/{cid}", 403) in ozetler
        assert ("rapor", "POST", "/api/calls", 403) in ozetler and (None, "GET", "/api/calls", 401) in ozetler
        assert all(x["yontem"] != "GET" or x["durum_kodu"] in (401, 403) for x in g)  # başarılı okuma yazılmaz
        from flagapi.db import Inceleme
        with c.app.state.oturum() as s:
            assert [i.inceleyen for i in s.query(Inceleme).all()] == ["ayse"]  # inceleyen: giriş yapan kullanıcı
        assert c.delete(f"/api/calls/{cid}", headers=h("A")).status_code == 200


def test_istek_siniri_429(yetkili):
    with yetkili(istek_siniri=3) as c:
        kodlar = [c.get("/api/calls", headers=h("R")).status_code for _ in range(4)]
        assert kodlar == [200, 200, 200, 429]
        r = c.get("/api/calls", headers=h("R"))
        assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
        assert c.get("/api/calls", headers=h("A")).status_code == 200  # başka kullanıcı etkilenmez
        assert c.get("/api/saglik").status_code == 200  # sağlık sınırsız
