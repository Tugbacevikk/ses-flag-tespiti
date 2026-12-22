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


def test_temsilci_kanali_atla(istemci):
    """Açıkken stereo kayıtta temsilci kanalı yazıya çevrilmez (kapasite); kapalıyken iki kanal da çevrilir."""
    from test_api import bekle, ses_uret

    wav = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0), (0, 5.5, 3.0)])  # kanal 0 müşteri, kanal 1 temsilci
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("a.wav", wav)}).json()
        assert bekle(c, r["is_id"])["durum"] == "bitti"
        kisiler = {s["konusmaci"] for s in c.get(f"/api/calls/{r['cagri_id']}/transcript").json()["siralar"]}
        assert kisiler == {"MUSTERI", "TEMSILCI"}
        assert c.put("/api/sistem-ayarlari", json={"temsilci_kanali_atla": True}).status_code == 200
        wav2 = ses_uret([(0, 0.5, 1.0), (1, 2.5, 2.0), (0, 5.5, 3.0)], sure=12.5)  # farklı dosya (özet)
        r2 = c.post("/api/calls", files={"dosya": ("b.wav", wav2)}).json()
        is2 = bekle(c, r2["is_id"])
        assert is2["durum"] == "bitti" and is2["sureler"]["atlanan_kanal"] == [1]
        kisiler2 = {s["konusmaci"] for s in c.get(f"/api/calls/{r2['cagri_id']}/transcript").json()["siralar"]}
        assert kisiler2 == {"MUSTERI"}


def test_sayi_ayarlari_kaydedilir_ve_dogrulanir(istemci):
    with istemci() as c:
        canli = {x["anahtar"]: x for x in c.get("/api/sistem-ayarlari").json()["canli"]}
        assert canli["max_sure_dk"]["tur"] == "sayi" and canli["max_sure_dk"]["birim"] == "dakika"
        r = c.put("/api/sistem-ayarlari", json={"max_sure_dk": 45, "ses_saklama_gun": 14})
        assert r.status_code == 200
        canli = {x["anahtar"]: x for x in r.json()["canli"]}
        assert canli["max_sure_dk"]["deger"] == 45 and canli["ses_saklama_gun"]["deger"] == 14
        r = c.put("/api/sistem-ayarlari", json={"metin_saklama_gun": 2})
        assert r.status_code == 422 and "7 ile 3650 gün" in r.json()["detail"]
        assert c.put("/api/sistem-ayarlari", json={"max_sure_dk": "uzun"}).status_code == 422
        salt = [x["baslik"] for x in c.get("/api/sistem-ayarlari").json()["salt_okunur"]]
        assert "Ses saklama süresi" not in salt  # artık arayüzden değişiyor


def test_en_uzun_cagri_ayari_yuklemede_gecerli(istemci):
    import io

    import numpy as np
    import soundfile as sf
    t = io.BytesIO()
    sf.write(t, np.zeros((16000 * 6 * 60, 1), "float32"), 16000, format="WAV")  # 6 dakika
    with istemci() as c:
        assert c.put("/api/sistem-ayarlari", json={"max_sure_dk": 5}).status_code == 200
        r = c.post("/api/calls", files={"dosya": ("uzun.wav", t.getvalue())})
        assert r.status_code == 413 and "en fazla 5 dakika" in r.json()["detail"]


def test_varsayilana_esit_deger_kayit_tutmaz(istemci):
    """22.12: anahtar açılıp yeniden kapatılınca "varsayılan değil" etiketi kalıyordu (değer = varsayılan)."""
    with istemci() as c:
        def bul():
            d = c.get("/api/sistem-ayarlari").json()
            return next(x for x in d["canli"] if x["anahtar"] == "temsilci_kanali_atla")
        varsayilan = bul()["varsayilan"]
        c.put("/api/sistem-ayarlari", json={"temsilci_kanali_atla": not varsayilan})
        assert bul()["degisti"] is True and bul()["zaman"]
        c.put("/api/sistem-ayarlari", json={"temsilci_kanali_atla": varsayilan})
        x = bul()
        assert x["degisti"] is False and x["zaman"] is None and x["deger"] == varsayilan
