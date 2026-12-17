"""Arayüzden değişen canlı ayarlar (flagapi/canli_ayar.py): kaydet, doğrula, varsayılana dön, yetki."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
sys.path.insert(0, str(Path(__file__).parent))
from test_api import istemci  # noqa: E402,F401  (pytest fikstürü)


def test_canli_ayar_kaydet_dogrula_geri_al(istemci):
    with istemci() as c:
        d = c.get("/api/sistem-ayarlari").json()
        canli = {x["anahtar"]: x for x in d["canli"]}
        assert set(canli) >= {"dusuk_guven", "olumsuzluk_filtresi", "anlam_esik", "ses_sakla"}
        assert canli["dusuk_guven"]["degisti"] is False and canli["dusuk_guven"]["tur"] == "oran"
        assert any(x["baslik"] == "Kişisel veri maskeleme" for x in d["salt_okunur"])
        varsayilan = canli["dusuk_guven"]["deger"]

        r = c.put("/api/sistem-ayarlari", json={"dusuk_guven": 0.8, "olumsuzluk_filtresi": False}).json()
        yeni = {x["anahtar"]: x for x in r["canli"]}
        assert sorted(r["degisen"]) == ["dusuk_guven", "olumsuzluk_filtresi"]
        assert yeni["dusuk_guven"]["deger"] == 0.8 and yeni["dusuk_guven"]["degisti"]
        assert yeni["olumsuzluk_filtresi"]["deger"] is False
        assert c.get("/api/saglik").json()["esikler"]["dusuk_guven"] == 0.8  # arayüz hemen yeni eşiği görür

        # biri hatalıysa hiçbiri kaydedilmez
        h = c.put("/api/sistem-ayarlari", json={"dusuk_guven": 0.5, "anlam_esik": 1.5})
        assert h.status_code == 422 and "arasında" in h.json()["detail"]
        assert c.put("/api/sistem-ayarlari", json={"ses_sakla": "evet"}).status_code == 422
        assert c.put("/api/sistem-ayarlari", json={"maskeleme": False}).status_code == 422  # canlı değişmez
        assert {x["anahtar"]: x for x in c.get("/api/sistem-ayarlari").json()["canli"]}["dusuk_guven"]["deger"] == 0.8

        # varsayılana dön
        r = c.put("/api/sistem-ayarlari", json={"dusuk_guven": None}).json()
        geri = {x["anahtar"]: x for x in r["canli"]}["dusuk_guven"]
        assert geri["deger"] == varsayilan and geri["degisti"] is False


def test_canli_ayar_yalniz_yonetici_degistirir(istemci):
    with istemci(anahtar="yonetici-anahtar", okur="okur-anahtar") as c:
        okur = {"X-API-Key": "okur-anahtar"}
        assert c.get("/api/sistem-ayarlari", headers=okur).status_code == 200
        assert c.put("/api/sistem-ayarlari", json={"dusuk_guven": 0.8}, headers=okur).status_code == 403
        assert c.put("/api/sistem-ayarlari", json={"dusuk_guven": 0.8},
                     headers={"X-API-Key": "yonetici-anahtar"}).status_code == 200
