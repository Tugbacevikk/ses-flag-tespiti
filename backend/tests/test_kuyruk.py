"""Redis Streams kuyruğu (fakeredis ile; gerçek Redis gerekmez)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

fakeredis = pytest.importorskip("fakeredis")
sys.path.insert(0, str(Path(__file__).parents[1]))
from flagapi.kuyruk import AKIS, DLQ, GRUP, RedisKuyruk, RedisTuketici  # noqa: E402


def kur(isle, max_deneme=3):
    r = fakeredis.FakeRedis()
    birakilan = []
    t = RedisTuketici(r, isle, lambda i, n: birakilan.append((i, n)), max_deneme=max_deneme, block_ms=10,
                      heartbeat_sn=60, tuketici="test")
    t.grubu_kur()
    return r, t, birakilan


def test_is_islenir_ve_onaylanir():
    islenen = []
    r, t, _ = kur(islenen.append)
    RedisKuyruk(r).ekle("is-1")
    assert t.bir_tur() == 1 and islenen == ["is-1"]
    assert r.xpending(AKIS, GRUP)["pending"] == 0
    assert RedisKuyruk(r).durum()["bekleyen"] == 0


def test_hata_yeniden_denenir_sonra_dlq():
    denemeler = []

    def patla(i):
        denemeler.append(i)
        raise RuntimeError("bozuk ses")

    r, t, birakilan = kur(patla, max_deneme=2)
    RedisKuyruk(r).ekle("is-2")
    while t.bir_tur():
        pass
    assert denemeler == ["is-2", "is-2"]
    assert birakilan and birakilan[0][0] == "is-2" and "bozuk ses" in birakilan[0][1]
    assert r.xlen(DLQ) == 1 and r.xpending(AKIS, GRUP)["pending"] == 0


def test_coken_iscinin_isi_devralinir():
    r, t1, _ = kur(lambda i: None)
    RedisKuyruk(r).ekle("is-3")
    t1._yeniler()  # mesajı aldı ama işlemeden "çöktü" (onaylamadı)
    islenen = []
    t2 = RedisTuketici(r, islenen.append, lambda *_: None, claim_idle_ms=0, block_ms=10, tuketici="yedek")
    assert t2.bir_tur() == 1 and islenen == ["is-3"]


def test_redis_modunda_saglik_ayar_ve_son_analiz(tmp_path):
    import fakeredis
    from fastapi.testclient import TestClient

    from flagapi.api import uygulama_kur
    from flagapi.ayarlar import Ayarlar
    from flagapi.kuyruk import RedisKuyruk

    a = Ayarlar()
    a.db_url, a.depo = f"sqlite:///{tmp_path / 'vt.db'}", tmp_path / "sesler"
    a.flag_model_dir = "/modeller/a+/modeller/b"
    d = TestClient(uygulama_kur(a, kuyruk=RedisKuyruk(fakeredis.FakeRedis()))).get("/api/saglik").json()
    assert d["durum"] == "ok" and d["ayar"]["flag_modeli"] == "a+b" and "son_analiz" not in d


def test_thread_kuyruk_oncelik():
    import threading

    from flagapi.kuyruk import ThreadKuyruk

    kapi, sira = threading.Event(), []

    def isle(i):
        if i == "ilk":
            kapi.wait(5)  # tek işçi meşgulken sıra birikir
        sira.append(i)

    k = ThreadKuyruk(1)
    k.bagla(isle, lambda *a: None)
    k.ekle("ilk")
    for i in ("n1", "n2"):
        k.ekle(i)
    k.ekle("acil", "yuksek")
    kapi.set()
    k.kapat()
    assert sira == ["ilk", "acil", "n1", "n2"]


def test_redis_oncelik():
    from flagapi.kuyruk import AKIS_YUKSEK

    r = fakeredis.FakeRedis()
    islenen = []
    t = RedisTuketici(r, islenen.append, lambda *a: None, block_ms=10)
    t.grubu_kur()
    RedisKuyruk(r).ekle("n1")
    RedisKuyruk(r).ekle("acil", "yuksek")
    while t.bir_tur():
        pass
    assert islenen == ["acil", "n1"]
    assert r.xpending(AKIS_YUKSEK, GRUP)["pending"] == 0 and r.xpending(AKIS, GRUP)["pending"] == 0
    assert RedisKuyruk(r).durum()["bekleyen"] == 0


def test_yeniden_bekleme_artar_ve_sinirli():
    from flagapi.kuyruk import EN_COK_BEKLEME_SN, yeniden_bekleme
    assert [yeniden_bekleme(d, 5) for d in (1, 2, 3)] == [5, 10, 20]
    assert yeniden_bekleme(10, 5) == EN_COK_BEKLEME_SN and yeniden_bekleme(3, 0) == 0


def test_thread_kuyruk_denemeler_arasinda_bekler():
    import threading
    import time

    from flagapi.kuyruk import ThreadKuyruk
    zamanlar, bitti = [], threading.Event()

    def patla(i):
        zamanlar.append(time.monotonic())
        raise RuntimeError("geçici")

    k = ThreadKuyruk(1, max_deneme=3, bekleme_sn=0.1)
    k.bagla(patla, lambda i, n: bitti.set())
    k.ekle("is-b")
    assert bitti.wait(5)
    k.kapat()
    araliklar = [b - a for a, b in zip(zamanlar, zamanlar[1:])]
    assert len(zamanlar) == 3 and araliklar[0] >= 0.08 and araliklar[1] >= 0.17  # 0,1 sn sonra 0,2 sn (Windows saati ~15 ms adımlı)


def test_redis_denemeler_arasinda_bekler():
    import time
    zamanlar = []

    def patla(i):
        zamanlar.append(time.monotonic())
        raise RuntimeError("geçici")

    r, t, birakilan = kur(patla, max_deneme=2)
    t.bekleme_sn = 0.15
    RedisKuyruk(r).ekle("is-r")
    while t.bir_tur():
        pass
    assert len(zamanlar) == 2 and zamanlar[1] - zamanlar[0] >= 0.14 and birakilan
