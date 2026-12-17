"""Sistem kontrolü (flagapi/kontrol.py)."""
import pytest

from flagapi import kontrol
from flagapi.ayarlar import Ayarlar


def ayar(tmp_path, **ek):
    a = Ayarlar()
    a.db_url, a.depo, a.redis_url, a.stt, a.anlam_modeli = f"sqlite:///{tmp_path / 'v.db'}", tmp_path / "s", None, "yok", None
    a.rol_model_dir = a.konusmaci_metin_dir = "-"
    a.diarizasyon_segment = a.diarizasyon_gomme = None
    for k, v in ek.items():
        setattr(a, k, v)
    return a


def bul(sonuclar, baslik):
    return next(s for s in sonuclar if s.baslik == baslik)


def test_gizle():
    assert kontrol.gizle("postgresql+psycopg://flag:cok@gizli@db:5432/flag") == "postgresql+psycopg://flag:***@db:5432/flag"
    assert kontrol.gizle("sqlite:///v.db") == "sqlite:///v.db"


def test_eksik_model_hata_tam_model_tamam(tmp_path):
    a = ayar(tmp_path, flag_model_dir=str(tmp_path / "yok"))
    s = kontrol.hepsi(a)
    assert bul(s, "Flag modeli").durum == kontrol.HATA and "modelleri_indir" in bul(s, "Flag modeli").cozum
    for ad in ("v7", "v4f"):
        (tmp_path / ad).mkdir()
        (tmp_path / ad / "config.json").write_text("{}")
        (tmp_path / ad / "model-int8.onnx").write_bytes(b"x")
    a.flag_model_dir = f"{tmp_path / 'v7'}+{tmp_path / 'v4f'}"
    s = kontrol.hepsi(a)
    assert bul(s, "Flag modeli").durum == kontrol.TAMAM and bul(s, "Flag modeli").ayrinti.startswith("v7 + v4f")


def test_veritabani_surumu(tmp_path):
    from flagapi.db import baglan

    a = ayar(tmp_path)
    assert bul(kontrol.veritabani(a), "Veritabanı sürümü").durum == kontrol.UYARI  # boş
    baglan(a.db_url)
    assert bul(kontrol.veritabani(a), "Veritabanı sürümü").durum == kontrol.TAMAM
    a.db_url = "postgresql+psycopg://flag:sifre@127.0.0.1:1/flag"
    v = kontrol.veritabani(a)
    assert v[0].durum == kontrol.HATA and "sifre" not in v[0].ayrinti


def test_guvenlik_ve_depo(tmp_path):
    a = ayar(tmp_path)
    assert bul(kontrol.guvenlik(a), "Kimlik").durum == kontrol.UYARI
    a.api_anahtari = "x" * 20
    assert bul(kontrol.guvenlik(a), "Kimlik").durum == kontrol.TAMAM
    assert kontrol.depolama(a)[0].durum in (kontrol.TAMAM, kontrol.UYARI)


def test_redis_isciler(tmp_path, monkeypatch):
    fakeredis = pytest.importorskip("fakeredis")
    import redis

    from flagapi.kuyruk import ASAMA_AKISLARI, RedisTuketici

    r = fakeredis.FakeRedis()
    monkeypatch.setattr(redis.Redis, "from_url", classmethod(lambda cls, *x, **k: r))
    a = ayar(tmp_path, redis_url="redis://localhost:6379/0")
    s = kontrol.kuyruk(a)
    assert s[0].durum == kontrol.TAMAM and bul(s, "İşçiler").durum == kontrol.UYARI
    for asama in ("stt", "hafif"):
        t = RedisTuketici(r, lambda k: None, lambda k, n: None, block_ms=1, tuketici=asama, akislar=ASAMA_AKISLARI[asama])
        t.grubu_kur()
        t.bir_tur()
    assert bul(kontrol.kuyruk(a), "İşçiler").durum == kontrol.TAMAM


def test_api_kontrol_yalniz_yonetici(tmp_path):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).parent))
    from fastapi.testclient import TestClient
    from test_api import SahteFlag, SahteStt

    from flagapi.api import uygulama_kur
    from flagapi.kuyruk import ThreadKuyruk

    a = ayar(tmp_path)
    a.api_anahtari, a.okur_anahtari = "y" * 24, "r" * 24
    with TestClient(uygulama_kur(a, stt=SahteStt(), flag=SahteFlag(), kuyruk=ThreadKuyruk(1))) as c:
        assert c.get("/api/kontrol", headers={"X-API-Key": "r" * 24}).status_code == 403
        d = c.get("/api/kontrol", headers={"X-API-Key": "y" * 24}).json()
        assert {"hata", "uyari", "sonuclar"} <= set(d) and d["sonuclar"][0]["baslik"] == "Python"
