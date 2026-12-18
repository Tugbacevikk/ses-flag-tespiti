"""İki aşamalı analiz (ses → metin, sonra flag), arka plan görevleri ve Redis'te ayrı akışlar."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1]))
from test_api import SahteFlag, SahteStt, bekle, istemci, ses_uret  # noqa: E402,F401

from flagapi.ayarlar import Ayarlar  # noqa: E402
from flagapi.db import Gorev, Is  # noqa: E402

WAV = ses_uret([(1, 0.5, 2.0), (0, 3.5, 1.0), (1, 5.5, 2.0), (0, 8.5, 3.0)])


def test_iki_asama_ve_sureler(istemci):
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("a.wav", WAV)}).json()
        d = bekle(c, r["is_id"])
        assert d["durum"] == "bitti"
        s = d["sureler"]
        assert s["stt_sn"] >= 0 and "flag_sn" in s and s["toplam_sn"] >= s["stt_sn"]
        assert "flag_model_sn" in s and "anlam_sn" in s
        assert c.get(f"/api/calls/{r['cagri_id']}").json()["stt_motoru"] == "sahte"
        assert {f["tur"] for f in c.get(f"/api/calls/{r['cagri_id']}/flags").json()} == {"IPTAL", "SIKAYET"}


def test_yeniden_flagle_gorev_olarak_ve_gorev_ucu(istemci):
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("a.wav", WAV)}).json()
        bekle(c, r["is_id"])
        y = c.post(f"/api/calls/{r['cagri_id']}/flagle").json()  # kısa iş: sonuç aynı istekte gelir
        assert y["cagri_id"] == r["cagri_id"] and y["flag"] == 2
        liste = c.get("/api/gorevler", params={"tur": "yeniden_flagle"}).json()
        assert len(liste) == 1 and liste[0]["durum"] == "bitti"
        g = c.get(f"/api/gorevler/{liste[0]['id']}").json()
        assert g["sonuc"]["flag"] == 2 and g["bitis"]
        assert c.get("/api/gorevler/yok").status_code == 404
        h = c.post("/api/flagle", params={"hepsi": True}).json()
        assert h["cagri"] == 1 and h["toplam"] == 1


def test_uzun_gorev_202_doner_ve_izlenir(istemci, monkeypatch):
    from flagapi import rotalar

    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("a.wav", WAV)}).json()
        bekle(c, r["is_id"])
        gercek = rotalar.gorev_bekle
        monkeypatch.setattr(rotalar, "gorev_bekle", lambda O, gid, sn: gercek(O, gid, 0))  # beklemeden dön
        yanit = c.post("/api/flagle", params={"hepsi": True})
        assert yanit.status_code in (200, 202)
        if yanit.status_code == 202:
            gid = yanit.json()["gorev_id"]
            son = time.time() + 10
            while c.get(f"/api/gorevler/{gid}").json()["durum"] != "bitti" and time.time() < son:
                time.sleep(0.05)
            assert c.get(f"/api/gorevler/{gid}").json()["sonuc"]["cagri"] == 1


def test_liste_uygulama_gorevde_ilerleme_veritabaninda(istemci):
    with istemci() as c:
        r = c.post("/api/calls", files={"dosya": ("a.wav", WAV)}).json()
        bekle(c, r["is_id"])
        assert c.get("/api/listeler/uygula").json() == {"durum": "hic"}
        d = c.post("/api/listeler/uygula").json()
        assert d["toplam"] == 1 and d["gorev_id"]
        son = time.time() + 10
        while c.get("/api/listeler/uygula").json()["durum"] == "calisiyor" and time.time() < son:
            time.sleep(0.05)
        d = c.get("/api/listeler/uygula").json()
        assert d["durum"] == "bitti" and d["yapilan"] == 1 and d["bitis"]
        with c.app.state.oturum() as s:
            g = s.get(Gorev, d["gorev_id"])
            assert g.ilerleme["yapilan"] == 1  # ilerleme bellekte değil, veritabanında


def test_yarim_kalan_gorev_acilista_yeniden_kuyruga(tmp_path):
    """Süreç görev sırasında kapandıysa: açılışta 'sirada/calisiyor' görevler yeniden kuyruğa alınır."""
    from flagapi.api import uygulama_kur
    from flagapi.db import baglan
    from flagapi.kuyruk import ThreadKuyruk

    a = Ayarlar()
    a.db_url, a.depo, a.redis_url, a.anlam_modeli = f"sqlite:///{tmp_path / 'vt.db'}", tmp_path / "s", None, None
    a.rol_model_dir = a.konusmaci_metin_dir = str(tmp_path / "yok")
    _, Oturum = baglan(a.db_url)
    with Oturum() as s:
        s.add(Gorev(id="g1", tur="hepsini_flagle", durum="calisiyor", parametre={"hepsi": True}))
        s.commit()
    with TestClient(uygulama_kur(a, stt=SahteStt(), flag=SahteFlag(), kuyruk=ThreadKuyruk(1))) as c:
        son = time.time() + 10
        while c.get("/api/gorevler/g1").json()["durum"] != "bitti" and time.time() < son:
            time.sleep(0.05)
        assert c.get("/api/gorevler/g1").json()["sonuc"]["cagri"] == 0


# ---------------------------------------------------------------- Redis: ayrı akışlar, ayrı işçiler

fakeredis = pytest.importorskip("fakeredis")


def test_kimlige_gore_akis():
    from flagapi.kuyruk import AKIS, AKIS_HAFIF, AKIS_YUKSEK, RedisKuyruk

    r = fakeredis.FakeRedis()
    k = RedisKuyruk(r)
    k.ekle("is1")
    k.ekle("is2", "yuksek")
    k.ekle("f:is1")
    k.ekle("g:gorev1")
    assert (r.xlen(AKIS), r.xlen(AKIS_YUKSEK), r.xlen(AKIS_HAFIF)) == (1, 1, 2)
    assert k.durum()["hafif_bekleyen"] == 2


def test_redis_modunda_api_model_yuklemez_isciler_asamalara_ayrilir(tmp_path):
    """API (Redis modu) yalnız kayıt açar; ses işçisi metni yazar ve flag işini hafif akışa koyar; hafif işçi
    flag'ler ve görevleri yürütür. Ses işçisi hafif işi, hafif işçi ses işini almaz."""
    from flagapi.api import uygulama_kur
    from flagapi.gorevler import Gorevci
    from flagapi.isleme import Isleyici
    from flagapi.kuyruk import ASAMA_AKISLARI, RedisKuyruk, RedisTuketici
    from flagapi.stt import SessizStt
    from flagapi.flag import BosFlagMotoru

    r = fakeredis.FakeRedis()
    a = Ayarlar()
    a.db_url, a.depo, a.anlam_modeli = f"sqlite:///{tmp_path / 'vt.db'}", tmp_path / "s", None
    a.rol_model_dir = a.konusmaci_metin_dir = str(tmp_path / "yok")
    a.ses_sakla = True
    app = uygulama_kur(a, kuyruk=RedisKuyruk(r))
    assert app.state.isleyici is None  # API'de model yok
    Oturum = app.state.oturum

    def isci(asama, stt, flag):
        g = Gorevci(Isleyici(a, Oturum, stt, flag), RedisKuyruk(r))
        t = RedisTuketici(r, g.isle, g.birak, block_ms=10, tuketici=asama, akislar=ASAMA_AKISLARI[asama])
        t.grubu_kur()
        return t

    ses_iscisi = isci("stt", SahteStt(), BosFlagMotoru())
    hafif_isci = isci("hafif", SessizStt(), SahteFlag())
    with TestClient(app) as c:
        yuk = c.post("/api/calls", files={"dosya": ("a.wav", WAV)}).json()
        assert hafif_isci.bir_tur() == 0  # ses işi hafif işçiye gitmez
        assert ses_iscisi.bir_tur() == 1
        with Oturum() as s:
            assert s.get(Is, yuk["is_id"]).durum == "flag_sirada"
        assert ses_iscisi.bir_tur() == 0  # flag işi ses işçisine gitmez
        assert hafif_isci.bir_tur() == 1
        cagri = c.get(f"/api/calls/{yuk['cagri_id']}").json()
        assert cagri["durum"] == "bitti" and cagri["stt_motoru"] == "sahte" and cagri["model_surumu"] == "sahte:1"
        assert cagri["flag_sayilari"] == {"IPTAL": 1, "SIKAYET": 1}

        # görev: API kuyruğa koyar, hafif işçi yürütür (API beklerken işçiyi ayrı iş parçacığında döndür)
        import threading

        dur = threading.Event()

        def dongu():
            while not dur.is_set():
                hafif_isci.bir_tur()

        th = threading.Thread(target=dongu, daemon=True)
        th.start()
        try:
            y = c.post(f"/api/calls/{yuk['cagri_id']}/flagle").json()
            assert y["flag"] == 2 and y["yeni_model"] == "sahte:1"
            assert c.post("/api/anlam/onizle", json={"tanim": "başka firmaya geçme"}).status_code == 409  # kapalı
        finally:
            dur.set()
            th.join(2)


def test_flag_mesaji_kaybolursa_ses_yeniden_cevrilmez(tmp_path):
    """Ses aşaması bitti ama flag mesajı kayboldu (çökme): iş yeniden teslim edilince STT çalışmaz, flag'e geçer."""
    from flagapi.db import baglan
    from flagapi.gorevler import Gorevci
    from flagapi.isleme import Isleyici

    class SayanStt(SahteStt):
        cagri = 0

        def yaz(self, o):
            SayanStt.cagri += 1
            return super().yaz(o)

    a = Ayarlar()
    a.db_url, a.depo, a.anlam_modeli, a.ses_sakla = f"sqlite:///{tmp_path / 'vt.db'}", tmp_path / "s", None, True
    a.rol_model_dir = a.konusmaci_metin_dir = str(tmp_path / "yok")
    a.depo.mkdir(parents=True)
    _, Oturum = baglan(a.db_url)
    from flagapi.db import Cagri

    yol = a.depo / "a.wav"
    yol.write_bytes(WAV)
    with Oturum() as s:
        c = Cagri(dosya_adi="a.wav", sha256="x" * 64, yol=str(yol))
        s.add(c)
        s.flush()
        s.add(Is(id="is1", cagri_id=c.id))
        s.commit()
    kuyruga = []

    class Kuyruk:
        ekle = staticmethod(lambda k, o="normal": kuyruga.append(k))

    g = Gorevci(Isleyici(a, Oturum, SayanStt(), SahteFlag()), Kuyruk())
    g.isle("is1")
    n = SayanStt.cagri
    assert kuyruga == ["f:is1"] and n > 0
    g.isle("is1")  # aynı ses işi yeniden teslim edildi (flag mesajı kayboldu sanılıyor)
    assert SayanStt.cagri == n and kuyruga == ["f:is1", "f:is1"]
    g.isle("f:is1")
    g.isle("f:is1")  # iki kez gelse de sorun yok
    with Oturum() as s:
        assert s.get(Is, "is1").durum == "bitti"


def test_olumsuzluk_filtresi_analizde(tmp_path):
    """OLUMSUZLUK_FILTRESI açıkken "iptal etmek istemiyorum" flag'i kalkar, kaldırılan etiket kelimede iz bırakır;
    kapalıyken model çıktısı aynen kalır."""
    from flagapi.db import baglan
    from flagapi.isleme import Isleyici

    class HerIptal:
        surum = "sahte"

        def etiketle(self, cumleler, baglamlar=None):
            return [["B-IPTAL", "L-IPTAL"] + ["O"] * (len(c) - 2) for c in cumleler]

    ham = [{"konusmaci": "MUSTERI", "kanal": 0, "kelimeler": [{"metin": m, "bas": i, "bit": i + 1}
                                                              for i, m in enumerate("iptal etmek istemiyorum".split())]},
           {"konusmaci": "MUSTERI", "kanal": 0, "kelimeler": [{"metin": m, "bas": i, "bit": i + 1}
                                                              for i, m in enumerate("iptal edin lütfen".split())]}]
    for acik, beklenen in ((False, 2), (True, 1)):
        a = Ayarlar()
        a.anlam_modeli, a.olumsuzluk_filtresi = None, acik
        a.rol_model_dir = a.konusmaci_metin_dir = str(tmp_path / "yok")
        _, Oturum = baglan(f"sqlite:///{tmp_path / f'vt{acik}.db'}")
        siralar, flagler = Isleyici(a, Oturum, SahteStt(), HerIptal()).flag_asamasi(ham)
        assert len(flagler) == beklenen
        if acik:
            assert siralar[0]["kelimeler"][0].get("olumsuz_filtre") == "B-IPTAL"
            assert siralar[0]["kelimeler"][0]["etiket"] == "O"


def test_takilmis_uygulama_gorevi_yenisini_engellemez(istemci):
    from datetime import UTC, datetime, timedelta

    with istemci() as c:
        with c.app.state.oturum() as s:
            s.add(Gorev(id="eski", tur="liste_uygula", durum="calisiyor",
                        olusturma=datetime.now(UTC) - timedelta(hours=7)))
            s.commit()
        d = c.post("/api/listeler/uygula")
        assert d.status_code == 202 and d.json()["gorev_id"] != "eski"
        assert c.get("/api/gorevler/eski").json()["durum"] == "hata"
        with c.app.state.oturum() as s:  # taze bir görev sürerken ikinci istek 409
            s.add(Gorev(id="taze", tur="liste_uygula", durum="calisiyor", olusturma=datetime.now(UTC)))
            s.commit()
        assert c.post("/api/listeler/uygula").status_code == 409
